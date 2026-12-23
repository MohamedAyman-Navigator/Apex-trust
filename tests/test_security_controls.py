"""Defensive acceptance tests. Only Flask test clients and temporary local ledgers."""

import ast
import asyncio
import re
import secrets
import shutil
import sqlite3
import ssl
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier

import pyotp
import pytest
from cryptography.fernet import Fernet
from markupsafe import escape
from werkzeug.datastructures import MultiDict

ROOT = Path(__file__).resolve().parents[1]
SECURE = ROOT / "v2-secure"
sys.path.insert(0, str(SECURE))

from app import asgi_app, server_config
from bank import auth, create_app, portal, security, store
from bank.credentials import HASHER, strong_password, totp
from bank.validation import TEXT_FIELDS
from seed import PEOPLE, populate

ALICE = "alice@apextrust.local"
BOB = "bob@apextrust.local"
ADMIN = "admin@apextrust.local"
ALICE_NO, BOB_NO = "1000204820", "1000207316"
PASSWORDS = {handle + "@apextrust.local": password for _, handle, password, _ in PEOPLE}


class Clock:
    """Advance application policy time without sleeps or changes to the system clock."""

    now = 1_800_000_005

    def time(self):
        return self.now


@pytest.fixture(scope="session")
def template():
    # Hash the demo data once. Each test still gets a newly isolated, writable copy.
    scratch = ROOT / ".venv-temp"
    scratch.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=scratch) as directory:
        path = Path(directory) / "seed.sqlite3"
        app = create_app(
            {
                "TESTING": True,
                "DATABASE": path,
                "SECRET_KEY": secrets.token_hex(48),
                "OTP_ENCRYPTION_KEY": Fernet.generate_key(),
                "DEMO_OTP_CONSOLE": False,
            }
        )
        with app.app_context():
            db = store.get_db()
            store.initialize(db)
            populate(db)
        yield app, path


@pytest.fixture()
def clock(monkeypatch):
    clock = Clock()
    for module in (auth, portal, security, store):
        monkeypatch.setattr(module, "time", clock)
    return clock


@pytest.fixture()
def app(template, clock, monkeypatch):
    app, source = template
    with TemporaryDirectory(dir=source.parent) as test_dir:
        path = Path(test_dir) / "case.sqlite3"
        shutil.copyfile(source, path)
        monkeypatch.setitem(app.config, "DATABASE", path)
        yield app


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def db(app):
    with closing(store.connect(app.config["DATABASE"])) as connection:
        yield connection


def hidden(page, name="csrf_token"):
    match = re.search(r'name="' + name + r'" value="([^"]+)"', page.get_data(as_text=True))
    assert match, f"Missing {name} on {page.request.path} ({page.status_code})"
    return match.group(1)


def submit(client, route, fields, page=None, **options):
    if page is None:
        page = client.get(route)
    data = {"csrf_token": hidden(page), **fields}
    if route == "/transfer":
        data["payment_token"] = hidden(page, "payment_token")
    return client.post(route, data=data, **options)


def begin(client, email=ALICE, **options):
    response = submit(client, "/login", {"email": email, "password": PASSWORDS[email]}, **options)
    assert response.status_code == 302 and response.location == "/mfa"
    return response


def current_code(app, email=ALICE):
    with app.app_context():
        record = (
            store.get_db().execute("SELECT otp_encrypted FROM users WHERE email=?", (email,)).fetchone()
        )
        return totp(record).at(auth.time.time())


def login(client, app, email=ALICE):
    begin(client, email)
    response = submit(client, "/mfa", {"code": current_code(app, email)})
    assert response.status_code == 302
    assert response.location == ("/admin" if email == ADMIN else "/dashboard")
    return response


def balances(db):
    return [r[0] for r in db.execute("SELECT balance_cents FROM accounts ORDER BY id")]


def events(db):
    return [r[0] for r in db.execute("SELECT event FROM audit_logs ORDER BY id")]


def payment(**overrides):
    return {"recipient": BOB_NO, "amount": "42.05", "memo": "Team lunch", **overrides}


def assert_uncacheable(response):
    assert response.headers.getlist("Cache-Control") == ["no-store, max-age=0"]
    assert response.headers.getlist("Pragma") == ["no-cache"]


def test_bank_seed_reconciles_and_uses_argon2id(db):
    assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert not db.execute("PRAGMA foreign_key_check").fetchall()
    assert balances(db) == [1248050, 867525, 2340000]
    assert db.execute("SELECT count(*) FROM support_notes").fetchone()[0] == 3
    assert db.execute("SELECT count(*) FROM transactions").fetchone()[0] == 21
    for row in db.execute(
        "SELECT a.balance_cents,sum(t.amount_cents) FROM accounts a "
        "JOIN transactions t ON t.account_id=a.id GROUP BY a.id"
    ):
        assert row[0] == row[1]
    for row in db.execute("SELECT * FROM users"):
        pw = PASSWORDS[row["email"]]
        assert strong_password(pw) and row["password_hash"].startswith("$argon2id$")
        assert HASHER.verify(row["password_hash"], pw)
        assert pw not in row["password_hash"]
        assert isinstance(row["otp_encrypted"], bytes)
        assert set(row.keys()).isdisjoint({"password", "otp_secret"})


def test_previous_v2_ledger_upgrades_without_reseeding_or_losing_history(app):
    old_path = app.config["DATABASE"].with_name("previous.sqlite3")
    schema = (SECURE / "bank" / "schema.sql").read_text(encoding="utf-8")
    original = schema.replace(
        "length(description) BETWEEN 1 AND 140", "length(description) BETWEEN 1 AND 120"
    )
    original = original.replace("length(body) BETWEEN 1 AND 500", "length(body) BETWEEN 1 AND 1000")
    with app.app_context(), closing(store.connect(old_path)) as db:
        db.executescript(original)
        populate(db)
        db.execute("UPDATE transactions SET transfer_ref=? WHERE id=?", ("saved-reference", 7))
        db.execute("UPDATE support_notes SET body=? WHERE id=?", ("N" * 900, 1))
        transactions = db.execute("SELECT * FROM transactions ORDER BY id").fetchall()
        notes = db.execute("SELECT * FROM support_notes ORDER BY id").fetchall()
        original_balances = balances(db)

        # A customized legacy table must survive a refused upgrade intact.
        db.execute("CREATE INDEX extra_index ON transactions(transfer_ref)")
        with pytest.raises(RuntimeError, match="customized transactions"):
            store.upgrade_text_limits(db)
        assert not db.execute("PRAGMA table_info(transactions_new)").fetchall()
        assert db.execute("SELECT * FROM transactions ORDER BY id").fetchall() == transactions
        db.execute("DROP INDEX extra_index")

    upgraded = create_app(app.config | {"DATABASE": old_path})
    with upgraded.app_context():
        db = store.get_db()
        store.upgrade_text_limits(db)  # Repeat startup without applying the upgrade twice.
        assert db.execute("SELECT * FROM transactions ORDER BY id").fetchall() == transactions
        assert db.execute("SELECT * FROM support_notes ORDER BY id").fetchall() == notes
        assert balances(db) == original_balances
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert "activity" in {row["name"] for row in db.execute("PRAGMA index_list(transactions)")}
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE transactions SET transfer_ref=? WHERE id=?", ("saved-reference", 1))
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE transactions SET description=? WHERE id=?", ("A" * 141, 1))
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE support_notes SET body=? WHERE id=?", ("B" * 501, 1))
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(
                "INSERT INTO support_notes(user_id,body,created_at) VALUES(?,?,?)", (2, "C" * 501, 1)
            )
    visitor = upgraded.test_client()
    login(visitor, upgraded)
    assert submit(visitor, "/transfer", payment(memo="A" * 140)).status_code == 302
    assert submit(visitor, "/support", {"body": "B" * 500}).status_code == 302
    assert "N" * 900 in visitor.get("/support").text


def test_registration_is_customer_only_and_enrolls_real_totp(client, db, clock, app):
    email, password = "jamie@apextrust.local", "Lake!River5Station"
    result = submit(
        client,
        "/register",
        {"name": "Jamie Dale", "email": email.upper(), "password": password, "role": "admin"},
    )
    assert result.status_code == 201
    assert_uncacheable(result)
    key = re.search(r'class="setup-key">([A-Z2-7]+)<', result.text).group(1)
    row = db.execute(
        "SELECT u.*,a.balance_cents,a.number FROM users u JOIN accounts a "
        "ON a.user_id=u.id WHERE u.email=?",
        (email,),
    ).fetchone()
    assert row["role"] == "customer" and row["balance_cents"] == 0
    assert re.fullmatch("[0-9]{10}", row["number"])
    assert HASHER.verify(row["password_hash"], password)
    assert key.encode() not in row["otp_encrypted"]
    assert key not in str(result.headers) and password not in result.text
    assert client.get("/dashboard").status_code == 403
    assert submit(client, "/login", {"email": email, "password": password}).location == "/mfa"
    assert submit(client, "/mfa", {"code": pyotp.TOTP(key).at(clock.now)}).location == "/dashboard"
    assert client.get("/admin").status_code == 403
    assert key not in client.get("/dashboard").text


@pytest.mark.parametrize(
    "bad",
    [
        "Short2!",
        "nouppercase1!",
        "NOLOWERCASE1!",
        "WithoutDigits!",
        "WithoutSymbols9",
        "Spaces alone 2",
        "A1!" + "x" * 126,
    ],
)
def test_password_policy(client, db, bad):
    result = submit(
        client, "/register", {"name": "Robin", "email": "r@apextrust.local", "password": bad}
    )
    assert result.status_code == 400
    assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 4


@pytest.mark.parametrize(
    ("name", "email", "status"),
    [
        ("", "new@apextrust.local", 400),
        ("a" * 81, "new@apextrust.local", 400),
        ("Valid Name", "invalid", 400),
        ("Valid Name", "a..b@apextrust.local", 400),
        ("Valid Name", ALICE.upper(), 409),
    ],
)
def test_invalid_or_duplicate_registration_is_atomic(client, db, name, email, status):
    result = submit(client, "/register", {"name": name, "email": email, "password": PASSWORDS[ALICE]})
    assert result.status_code == status
    assert len(balances(db)) == 3


def test_mfa_required_before_session_and_password_alone_cannot_use_portal(client, app, db):
    page = client.get("/login")
    original_token = hidden(page)
    begin(client)
    pending = client.get("/mfa")
    assert pending.status_code == 200 and hidden(pending) != original_token
    assert client.get("/dashboard").status_code == 403
    assert "login" not in events(db)
    good = current_code(app)
    invalid = "000000" if good != "000000" else "111111"
    assert submit(client, "/mfa", {"code": invalid}).status_code == 401
    assert "login_failed" in events(db)
    assert client.get("/account/1").status_code == 403
    with client.session_transaction() as state:
        pending_handle = state["handle"]
        assert good not in str(dict(state)) and "role" not in state
    assert submit(client, "/mfa", {"code": good}).location == "/dashboard"
    assert hidden(client.get("/dashboard")) != hidden(pending)
    with client.session_transaction() as state:
        assert state["handle"] != pending_handle and "role" not in state
    assert db.execute("SELECT COUNT(*) FROM auth_sessions WHERE stage='mfa'").fetchone()[0] == 0
    assert "login" in events(db)


def test_mfa_expiry_and_replay_prevention(client, clock, app, db):
    begin(client)
    clock.now += 300
    assert client.get("/mfa").status_code == 403
    login(client, app)
    code = current_code(app)
    other = app.test_client()
    begin(other)
    assert submit(other, "/mfa", {"code": code}).status_code == 401
    clock.now += 30
    assert submit(other, "/mfa", {"code": current_code(app)}).status_code == 302
    assert events(db).count("login") == 2


def test_console_otp_is_opt_in_and_never_rendered(client, app, capsys, monkeypatch):
    begin(client)
    code = current_code(app)
    normal = client.get("/mfa")
    assert "from your authenticator" in normal.text
    assert "Console codes are off" in normal.text
    assert code not in normal.text and code not in capsys.readouterr().out
    monkeypatch.setitem(app.config, "DEMO_OTP_CONSOLE", True)
    demo = client.get("/mfa")
    assert "PowerShell window" in demo.text and "from your authenticator" not in demo.text
    assert code not in demo.text and code in capsys.readouterr().out


def test_classroom_sign_in_requires_correct_password_before_showing_a_code(
    client, app, db, clock, capsys, monkeypatch
):
    monkeypatch.setitem(app.config, "DEMO_OTP_CONSOLE", True)
    form = client.get("/login")
    assert "v2 password" in form.text and PASSWORDS[ALICE] not in form.text
    failure = submit(client, "/login", {"email": ALICE, "password": "incorrect"}, form)
    assert failure.status_code == 401 and "extra spaces" in failure.text
    assert client.get("/mfa").status_code == 403
    assert "verification code" not in capsys.readouterr().out
    assert "mfa_required" not in events(db)

    begin(client)
    challenge = client.get("/mfa")
    output = capsys.readouterr().out
    match = re.search(r"Current verification code: ([0-9]{6})", output)
    assert match and f"{30 - clock.now % 30}s left" in output
    code = match.group(1)
    assert code not in challenge.text and PASSWORDS[ALICE] not in output
    assert submit(client, "/mfa", {"code": code}, challenge).location == "/dashboard"
    assert client.get("/dashboard").status_code == 200
    assert events(db)[-2:] == ["mfa_required", "login"]
    assert all(code not in row["detail"] for row in db.execute("SELECT detail FROM audit_logs"))


def test_account_lockout_fifth_failure_blocks_across_ips_for_full_15_minutes(client, clock, db):
    for count in range(1, 6):
        response = submit(client, "/login", {"email": ALICE.upper(), "password": "incorrect"})
        assert response.status_code == (429 if count == 5 else 401)
        clock.now += 1
    assert response.headers["Retry-After"] == "900"
    retry_at = datetime.fromtimestamp(clock.now - 1 + 900).strftime("%H:%M:%S")
    assert f"Try again at {retry_at} local time" in response.text
    assert 'href="/login">Return to sign in' in response.text
    assert ALICE not in response.text
    assert_uncacheable(response)
    assert events(db).count("login_failed") == 5
    assert events(db).count("account_locked") == 1
    clock.now += 898
    blocked = submit(
        client,
        "/login",
        {"email": ALICE, "password": PASSWORDS[ALICE]},
        environ_overrides={"REMOTE_ADDR": "127.0.0.2"},
    )
    assert blocked.status_code == 429 and blocked.headers["Retry-After"] == "1"
    assert f"Try again at {retry_at} local time" in blocked.text
    clock.now += 1
    begin(client)


def test_mfa_failures_share_the_account_limit(client, db, app):
    begin(client)
    for attempt in range(5):
        response = submit(client, "/mfa", {"code": "invalid"})
        assert response.status_code == (429 if attempt == 4 else 401)
    assert "account_locked" in events(db)
    assert client.get("/mfa").status_code == 403
    assert submit(client, "/login", {"email": ALICE, "password": PASSWORDS[ALICE]}).status_code == 429


def test_ip_limit_is_independent_and_ignores_untrusted_forwarded_headers(client, db, clock):
    db.executemany(
        "INSERT INTO login_attempts(account_tag,ip,kind,created_at) VALUES(?,?,?,?)",
        [(str(n), "127.0.0.1", "password", clock.now) for n in range(14)],
    )
    result = submit(client, "/login", {"email": ALICE, "password": "incorrect"})
    assert result.status_code == 429 and "ip_limited" in events(db)
    response = submit(
        client,
        "/login",
        {"email": BOB, "password": PASSWORDS[BOB]},
        headers={"X-Forwarded-For": "127.0.0.2"},
    )
    assert response.status_code == 429
    begin(client, BOB, environ_overrides={"REMOTE_ADDR": "127.0.0.2"})


def test_success_resets_account_failures_only_after_both_factors(client, db, app):
    submit(client, "/login", {"email": ALICE, "password": "incorrect"})
    begin(client)
    assert db.execute("SELECT cleared FROM login_attempts").fetchone()[0] == 0
    submit(client, "/mfa", {"code": current_code(app)})
    assert db.execute("SELECT cleared FROM login_attempts").fetchone()[0] == 1


@pytest.mark.parametrize(
    "path",
    [
        "/dashboard",
        "/transfer",
        "/transactions/search",
        "/account/1",
        "/receipt/1",
        "/support",
        "/admin",
        "/mfa",
    ],
)
def test_protected_routes_require_authority(client, db, path):
    assert client.get(path).status_code == 403
    assert events(db)[-1] == "forbidden"


def test_ownership_and_staff_access_use_db_not_client_claims(client, app, db):
    login(client, app)
    client.set_cookie("role", "admin", domain="127.0.0.1")
    dashboard = client.get("/dashboard")
    assert ALICE_NO in dashboard.text and "$12,480.50" in dashboard.text
    assert BOB_NO not in dashboard.text
    assert ALICE_NO in client.get("/account/1").text
    assert ALICE_NO in client.get("/receipt/1").text
    for path in ("/admin", "/account/2", "/receipt/8", "/receipt/99999999999999999999"):
        response = client.get(path)
        assert response.status_code == 403 and BOB_NO not in response.text
    assert submit(client, "/admin", {"account_id": 1, "action": "freeze"}, dashboard).status_code == 403
    assert db.execute("SELECT frozen FROM accounts WHERE id=1").fetchone()[0] == 0
    assert events(db).count("forbidden") == 5
    assert db.execute("SELECT user_id FROM audit_logs WHERE event='forbidden'").fetchone()[0] == 2


def test_admin_dashboard_and_live_role_revocation(client, app, db):
    login(client, app, ADMIN)
    page = client.get("/admin")
    assert "$44,555.75" in page.text and BOB in page.text and "Audit log" in page.text
    for path in (
        "/dashboard",
        "/account/1",
        "/receipt/1",
        "/transfer",
        "/support",
        "/transactions/search",
    ):
        assert client.get(path).status_code == 403
    for bad_id, status in (("0", 400), ("invalid", 400), ("999", 404)):
        assert (
            submit(client, "/admin", {"account_id": bad_id, "action": "freeze"}, page).status_code
            == status
        )
    db.execute("UPDATE users SET role=? WHERE email=?", ("customer", ADMIN))
    assert client.get("/admin").status_code == 403


def test_search_matches_literal_text_only_and_is_scoped(client, app, db):
    login(client, app)
    db.executemany(
        "INSERT INTO transactions(account_id,amount_cents,description,counterparty,created_at) "
        "VALUES(?,?,?,?,?)",
        [
            (1, 100, "Sam's 10% bonus_A", "Test desk", 1),
            (2, 100, "Private bonus_A", "Staff", 1),
        ],
    )
    for term in ("bonus_a", "10%", "Sam's", "%", "_"):
        page = client.get("/transactions/search", query_string={"q": term})
        assert page.status_code == 200
        assert "10% bonus_A" in page.text and "Private bonus_A" not in page.text
        assert "<strong>Monthly Salary</strong>" not in page.text
    assert "<strong>Monthly Salary</strong>" in client.get("/transactions/search?q=saLary").text
    assert client.get("/transactions/search", query_string={"q": "a" * 101}).status_code == 400
    assert client.get("/transactions/search?q=one&q=two").status_code == 400


def test_bound_sql_by_construction():
    for source in [*sorted((SECURE / "bank").glob("*.py")), SECURE / "seed.py"]:
        tree = ast.parse(source.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in {"execute", "executemany"}
            ):
                sql = node.args[0]
                assert isinstance(sql, ast.Constant), (source.name, node.lineno)
                assert ("?" in sql.value) == (len(node.args) == 2), (source.name, node.lineno)


def test_escaping_is_enabled_and_rendering_avoids_unsafe_sinks(app):
    assert app.jinja_env.autoescape is True
    unsafe = re.compile(
        r"\|\s*safe\b|autoescape\s+(?:false|0)\b|\bMarkup\s*\("
        r"|\b(?:innerHTML|outerHTML)\b|\bdocument\s*\.\s*write(?:ln)?\b",
        re.IGNORECASE,
    )
    extensions = {".py", ".html", ".htm", ".jinja", ".jinja2", ".j2", ".js", ".mjs", ".cjs", ".svg"}
    for source in SECURE.rglob("*"):
        if source.suffix.lower() in extensions and source.is_file():
            match = unsafe.search(source.read_text(encoding="utf-8"))
            assert match is None, (source, match.group())
    for template in (SECURE / "templates").rglob("*.html"):
        content = template.read_text(encoding="utf-8")
        for form in re.findall(r"<form\b.*?</form>", content, flags=re.DOTALL):
            if 'method="post"' in form:
                assert 'name="csrf_token"' in form


def test_support_escapes_metacharacters_and_keeps_notes_private(client, db, app):
    login(client, app)
    message = "Balance & O'Neil"
    response = submit(client, "/support", {"body": message}, follow_redirects=True)
    assert response.status_code == 200 and "Balance &amp; O&#39;Neil" in response.text
    assert message not in response.text
    assert db.execute("SELECT body FROM support_notes ORDER BY id DESC").fetchone()[0] == message
    other = app.test_client()
    login(other, app, BOB)
    assert "O&#39;Neil" not in other.get("/support").text
    for invalid in ("   ", "a" * 501, "ab\x00cd"):
        assert submit(client, "/support", {"body": invalid}).status_code == 400


@pytest.mark.parametrize(
    "invalid",
    [
        pytest.param("<script>alert(1)</script>", id="script-markup"),
        pytest.param("<img src=x onerror=alert(1)>", id="image-markup"),
        pytest.param("x<y", id="open-angle"),
        pytest.param("x>y", id="close-angle"),
        pytest.param("\tLeading tab", id="leading-tab"),
        pytest.param("Trailing newline\n", id="trailing-newline"),
        pytest.param("Two\r\nlines", id="line-break"),
        pytest.param("Embedded\x00null", id="null"),
        pytest.param("Embedded\x7fdel", id="delete"),
    ],
)
def test_invalid_free_text_is_rejected_without_saving(client, app, db, invalid):
    login(client, app)

    def records():
        return (
            db.execute("SELECT id,name,email FROM users ORDER BY id").fetchall(),
            db.execute("SELECT * FROM accounts ORDER BY id").fetchall(),
            db.execute("SELECT * FROM transactions ORDER BY id").fetchall(),
            db.execute("SELECT * FROM support_notes ORDER BY id").fetchall(),
            db.execute("SELECT * FROM audit_logs ORDER BY id").fetchall(),
        )

    before = records()
    signup = {"name": invalid, "email": "new@apextrust.local", "password": PASSWORDS[ALICE]}
    for field, response in (
        ("Full name", submit(app.test_client(), "/register", signup)),
        ("Memo", submit(client, "/transfer", payment(memo=invalid))),
        ("Support note", submit(client, "/support", {"body": invalid})),
        ("Search query", client.get("/transactions/search", query_string={"q": invalid})),
    ):
        assert response.status_code == 400
        assert f"{field} contains unsupported characters" in response.text
        assert invalid not in response.text
        assert_uncacheable(response)
    assert records() == before


@pytest.mark.parametrize("key", ["memo", "body", "name", "q"])
def test_every_ascii_control_character_is_rejected_before_trimming(key):
    field = TEXT_FIELDS[key]
    for code in (*range(32), 127):
        control = chr(code)
        for value in (control + "Text", "A" + control + "B", "Text" + control):
            assert field.error(value), (key, code)
    # The browser counts both halves of a supplementary character toward maxlength.
    assert field.error("𐐀" * (field.limit // 2)) is None
    assert field.error("𐐀" * (field.limit // 2) + "a")


@pytest.mark.parametrize(
    "memo",
    ["Shared travel costs - Dec 2026", "Café 42 .,-_'/()&#!?:", "m" * 140, ""],
    ids=["travel", "allowed-punctuation", "exact-limit", "default"],
)
def test_legitimate_memos_reach_both_ledger_entries_and_receipt(client, app, db, memo):
    login(client, app)
    result = submit(client, "/transfer", payment(memo=memo))
    assert result.status_code == 302 and result.location.startswith("/receipt/")
    assert_uncacheable(result)
    expected = memo or "Bank transfer"
    entries = db.execute(
        "SELECT account_id,description FROM transactions WHERE transfer_ref IS NOT NULL ORDER BY id"
    ).fetchall()
    assert [tuple(row) for row in entries] == [(1, expected), (2, expected)]
    receipt = client.get(result.location)
    assert receipt.status_code == 200 and str(escape(expected)) in receipt.text


def test_text_field_boundaries_are_inclusive(client, app, db):
    signup = {"name": "N" * 80, "email": "new@apextrust.local", "password": PASSWORDS[ALICE]}
    assert submit(client, "/register", signup).status_code == 201
    row = db.execute("SELECT name FROM users WHERE email=?", (signup["email"],)).fetchone()
    assert row["name"] == signup["name"]
    login(client, app)
    note = "A" * 500
    assert submit(client, "/support", {"body": note}).status_code == 302
    assert db.execute("SELECT body FROM support_notes ORDER BY id DESC").fetchone()[0] == note
    assert submit(client, "/support", {"body": note + " "}).status_code == 400
    assert client.get("/transactions/search", query_string={"q": "Q" * 100}).status_code == 200
    assert client.get("/transactions/search", query_string={"q": "Q" * 100 + " "}).status_code == 400


def test_forms_expose_the_server_text_rules(client, app):
    class Inputs(HTMLParser):
        def __init__(self):
            super().__init__()
            self.fields = {}

        def handle_starttag(self, tag, attrs):
            if tag == "input":
                attributes = dict(attrs)
                self.fields[attributes.get("name")] = attributes

    parser = Inputs()
    parser.feed(client.get("/register").text)
    login(client, app)
    for route in ("/transfer", "/support", "/transactions/search"):
        parser.feed(client.get(route).text)
    parser.close()
    for name, limit in (("name", 80), ("memo", 140), ("q", 100), ("body", 500)):
        field = parser.fields[name]
        assert field["type"] in {"text", "search"}
        assert field["maxlength"] == str(limit)
        assert field["pattern"] == TEXT_FIELDS[name].pattern and field["pattern"]
        assert field["title"] == TEXT_FIELDS[name].hint
        assert ("required" in field) == (name in {"name", "body"})


def test_preexisting_text_is_escaped_in_views_and_quoted_attributes(client, app, db):
    # Historic rows must remain safe to display even if current forms reject the text.
    value = """<draft> & "Team" O'Neil"""
    db.execute("UPDATE users SET name=? WHERE email=?", (value, ALICE))
    db.execute("UPDATE transactions SET description=? WHERE id=?", (value, 7))
    db.execute("UPDATE support_notes SET body=? WHERE user_id=?", (value, 2))
    db.execute("UPDATE audit_logs SET detail=? WHERE event=?", (value, "seed"))
    login(client, app)
    escaped = str(escape(value))
    for route in ("/dashboard", "/account/1", "/receipt/7", "/transactions/search", "/support"):
        page = client.get(route)
        assert page.status_code == 200 and escaped in page.text and value not in page.text, route
    query = """Quarter "A" & O'Neil"""
    page = client.get("/transactions/search", query_string={"q": query})
    assert f'value="{escape(query)}"' in page.text and query not in page.text
    staff = app.test_client()
    login(staff, app, ADMIN)
    overview = staff.get("/admin")
    assert overview.status_code == 200 and value not in overview.text
    assert f'aria-label="Freeze {escaped}"' in overview.text
    assert f'<td data-label="Detail">{escaped}</td>' in overview.text


def test_atomic_transfer_and_duplicate_submission(client, app, db):
    login(client, app)
    form = client.get("/transfer")
    before = balances(db)
    response = submit(client, "/transfer", payment(), form)
    assert response.status_code == 302 and response.location.startswith("/receipt/")
    receipt = client.get(response.location)
    assert "Team lunch" in receipt.text and "-$42.05" in receipt.text
    after = balances(db)
    assert after == [before[0] - 4205, before[1] + 4205, before[2]]
    assert sum(after) == sum(before)
    entries = db.execute(
        "SELECT * FROM transactions WHERE transfer_ref IS NOT NULL ORDER BY id"
    ).fetchall()
    assert len(entries) == 2 and entries[0]["transfer_ref"] == entries[1]["transfer_ref"]
    assert [r["amount_cents"] for r in entries] == [-4205, 4205]
    assert [r["counterparty"] for r in entries] == [BOB_NO, ALICE_NO]
    assert submit(client, "/transfer", payment(), form).status_code == 409
    assert balances(db) == after and events(db).count("transfer") == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"amount": "-1.00"},
        {"amount": "0"},
        {"amount": "0.00"},
        {"amount": "0.001"},
        {"amount": "12e2"},
        {"amount": "NaN"},
        {"amount": "12480.51"},
        {"amount": "1" * 40},
        {"recipient": "123"},
        {"recipient": ALICE_NO},
        {"recipient": "9999999999"},
        {"memo": "m" * 141},
        {"memo": "m" * 140 + " "},
        {"memo": "Not in list @"},
        {"memo": "Not in list $"},
        {"memo": "Not in list ;"},
    ],
)
def test_invalid_transfers_have_no_side_effects(client, app, db, changes):
    login(client, app)
    before = balances(db)
    assert submit(client, "/transfer", payment(**changes)).status_code == 400
    assert before == balances(db) and "transfer" not in events(db)


def test_no_client_selected_payer_or_cross_session_reference(client, app, db):
    login(client, app)
    before = balances(db)
    for field in ("source_account_id", "from_account", "user_id"):
        assert submit(client, "/transfer", payment(**{field: "2"})).status_code == 403
    other = app.test_client()
    login(other, app, BOB)
    token = hidden(other.get("/transfer"), "payment_token")
    data = payment(csrf_token=hidden(client.get("/transfer")), payment_token=token)
    assert client.post("/transfer", data=data).status_code == 403
    assert before == balances(db) and "transfer" not in events(db)


def test_freeze_and_unfreeze_apply_to_both_sides(client, app, db):
    login(client, app)
    admin = app.test_client()
    login(admin, app, ADMIN)
    for account_id in (1, 2):
        before = balances(db)
        response = submit(
            admin, "/admin", {"account_id": account_id, "action": "freeze"}, follow_redirects=True
        )
        assert "Frozen" in response.text
        assert submit(client, "/transfer", payment()).status_code == 403
        assert balances(db) == before
        assert (
            submit(admin, "/admin", {"account_id": account_id, "action": "unfreeze"}).status_code == 302
        )
        assert submit(client, "/transfer", payment()).status_code == 302
    assert events(db).count("freeze") == events(db).count("unfreeze") == 2


def test_rollback_if_audit_cannot_be_written(client, app, db, monkeypatch):
    login(client, app)
    before = balances(db)

    def unavailable(*_args):
        raise sqlite3.OperationalError("Simulated unavailable event store")

    monkeypatch.setattr(portal, "audit", unavailable)
    with pytest.raises(sqlite3.OperationalError):
        submit(client, "/transfer", payment())
    assert balances(db) == before
    assert db.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 21


def test_two_simultaneous_orders_cannot_overdraw_one_balance(client, app, clock, db):
    login(client, app)
    clock.now += 30
    second = app.test_client()
    login(second, app)
    barrier = Barrier(2)
    orders = [(c, c.get("/transfer")) for c in (client, second)]

    def send(order):
        agent, page = order
        barrier.wait(timeout=10)
        return submit(agent, "/transfer", payment(amount="8000.00"), page).status_code

    with ThreadPoolExecutor(max_workers=2) as workers:
        assert sorted(workers.map(send, orders)) == [302, 400]
    assert balances(db) == [448050, 1667525, 2340000]
    assert events(db).count("transfer") == 1


@pytest.mark.parametrize(
    "path", ["/register", "/login", "/mfa", "/logout", "/support", "/transfer", "/admin"]
)
def test_csrf_required_on_every_post(path, client, app, db):
    if path == "/mfa":
        begin(client)
    elif path not in ("/register", "/login"):
        login(client, app, ADMIN if path == "/admin" else ALICE)
    page = client.get("/dashboard" if path == "/logout" else path)
    token = hidden(page)
    assert client.post(path).status_code == 403
    assert client.post(path, data={"csrf_token": "invalid"}).status_code == 403
    assert client.post(path, data={"csrf_token": "é"}).status_code == 403
    assert app.test_client().post(path, data={"csrf_token": token}).status_code == 403
    assert events(db).count("forbidden") >= 4


def test_duplicate_fields_and_oversized_requests_are_rejected(client):
    token = hidden(client.get("/register"))
    fields = MultiDict([("csrf_token", token), ("name", "One"), ("name", "Two")])
    assert client.post("/register", data=fields).status_code == 400
    assert client.post("/login", data={"email": "a" * 20000}).status_code == 413


def test_signed_cookie_flags_rotation_and_logout_revocation(client, app, db):
    login_response = login(client, app)
    header = login_response.headers["Set-Cookie"]
    assert header.startswith("__Host-apextrust=")
    assert all(value in header for value in ("Secure", "HttpOnly", "SameSite=Lax", "Path=/"))
    assert "Domain=" not in header and "role=" not in header
    cookie = client.get_cookie("__Host-apextrust", domain="127.0.0.1")
    assert cookie is not None
    assert client.get("/logout").status_code == 405
    assert submit(client, "/logout", {}, client.get("/dashboard")).status_code == 302
    assert db.execute("SELECT COUNT(*) FROM auth_sessions").fetchone()[0] == 0
    client.set_cookie(cookie.key, cookie.value, domain="127.0.0.1", secure=True)
    assert client.get("/dashboard").status_code == 403
    assert "logout" in events(db)


def test_idle_timeout_slides_but_static_asset_does_not_extend_it(client, app, db, clock):
    login(client, app)
    clock.now += 899
    assert client.get("/dashboard").status_code == 200
    clock.now += 899
    with client.get("/static/mark.svg") as asset:
        assert asset.status_code == 200
    clock.now += 1
    assert client.get("/dashboard").status_code == 403
    assert "session_expired" in events(db)


def test_absolute_expiry_even_with_recent_activity(client, app, db, clock):
    login(client, app)
    clock.now += app.config["MAX_SESSION_AGE"]
    db.execute("UPDATE auth_sessions SET last_seen=?", (clock.now - 1,))
    assert client.get("/dashboard").status_code == 403


def test_audit_avoids_credentials_codes_and_private_text(client, app, db):
    login(client, app)
    code = current_code(app)
    assert submit(client, "/transfer", payment()).status_code == 302
    assert client.get("/admin").status_code == 403
    rows = db.execute("SELECT event,detail,ip FROM audit_logs").fetchall()
    assert all(
        value not in str([tuple(r) for r in rows])
        for value in (code, PASSWORDS[ALICE], "Team lunch", BOB_NO, ALICE_NO)
    )
    assert {"login", "transfer", "forbidden"} <= set(events(db))


def test_sensitive_pages_never_allow_caching(client, app):
    def check_pages(visitor, *paths):
        for path in paths:
            for method in ("GET", "HEAD"):
                response = visitor.open(path, method=method)
                assert response.status_code == 200, (path, method)
                assert_uncacheable(response)

    check_pages(client, "/login", "/register")
    assert_uncacheable(begin(client))
    check_pages(client, "/mfa")
    assert_uncacheable(submit(client, "/mfa", {"code": current_code(app)}))
    check_pages(
        client,
        "/dashboard",
        "/transfer",
        "/transactions/search?q=Rent",
        "/account/1",
        "/receipt/7",
        "/support",
    )
    for denied in ("/account/2", "/receipt/8", "/admin"):
        response = client.get(denied)
        assert response.status_code == 403
        assert_uncacheable(response)
    staff = app.test_client()
    assert_uncacheable(login(staff, app, ADMIN))
    check_pages(staff, "/admin")


def test_headers_on_pages_assets_redirects_and_errors(client, app):
    responses = [
        client.get("/"),
        client.get("/login"),
        client.get("/register"),
        client.get("/static/bank.css"),
        client.get("/admin"),
        client.get("/missing"),
        client.get("/logout"),
        client.get("/", base_url="http://127.0.0.1:8443"),
        client.post("/login"),
        login(client, app),
        client.get("/dashboard"),
    ]
    assert [r.status_code for r in responses] == [200, 200, 200, 200, 403, 404, 405, 400, 403, 302, 200]
    for response in responses:
        headers = response.headers
        assert "Server" not in headers
        assert headers["Strict-Transport-Security"] == "max-age=31536000"
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert headers["X-Frame-Options"] == "DENY"
        assert headers["Referrer-Policy"] == "no-referrer"
        assert "camera=()" in headers["Permissions-Policy"]
        assert_uncacheable(response)
        for directive in (
            "default-src 'none'",
            "form-action 'self'",
            "frame-ancestors 'none'",
            "script-src 'none'",
            "object-src 'none'",
            "base-uri 'none'",
        ):
            assert directive in headers["Content-Security-Policy"]
        response.close()


def test_hardened_listener_and_fail_closed_settings(client):
    config = server_config()
    assert config.bind == ["127.0.0.1:8443"] and config.include_server_header is False
    assert config.create_ssl_context().minimum_version >= ssl.TLSVersion.TLSv1_2
    for method in ("GET", "POST"):
        response = client.open("/login", method=method, headers={"Host": "example.invalid"})
        assert response.status_code == 400 and "example.invalid" not in response.text
        assert response.headers["X-Frame-Options"] == "DENY"
    with pytest.raises(RuntimeError):
        create_app({"SECRET_KEY": ""})


def test_transfer_can_spend_exact_balance_but_never_one_cent_more(client, app, db):
    login(client, app)
    total = sum(balances(db))
    assert submit(client, "/transfer", payment(amount="12480.50")).status_code == 302
    assert balances(db)[0] == 0
    assert submit(client, "/transfer", payment(amount="0.01")).status_code == 400
    assert sum(balances(db)) == total
    assert events(db).count("transfer") == 1


def test_new_login_cannot_reuse_old_payment_form(client, clock, app, db):
    login(client, app)
    reference = hidden(client.get("/transfer"), "payment_token")
    submit(client, "/logout", {}, client.get("/dashboard"))
    clock.now += 30
    login(client, app)
    fields = payment(csrf_token=hidden(client.get("/transfer")), payment_token=reference)
    assert client.post("/transfer", data=fields).status_code == 403
    assert "transfer" not in events(db)


def test_account_lock_revokes_an_earlier_pending_challenge(client, app, db, clock):
    begin(client)
    with app.app_context():
        tag = auth.account_tag(ALICE)
    db.executemany(
        "INSERT INTO login_attempts(account_tag,ip,kind,created_at) VALUES(?,?,?,?)",
        [(tag, "127.0.0.2", "password", clock.now)] * 4,
    )
    other = app.test_client()
    assert submit(other, "/login", {"email": ALICE, "password": "incorrect"}).status_code == 429
    assert client.get("/mfa").status_code == 403
    assert db.execute("SELECT count(*) FROM auth_sessions").fetchone()[0] == 0


def test_old_verification_code_expires_before_challenge(client, app, clock):
    begin(client)
    previous = current_code(app)
    clock.now += 30
    if current_code(app) == previous:
        clock.now += 30
    assert submit(client, "/mfa", {"code": previous}).status_code == 401
    assert submit(client, "/mfa", {"code": current_code(app)}).status_code == 302


def test_unknown_email_has_same_failure_screen_and_no_identifying_record(client, db):
    unknown = "unregistered@apextrust.local"
    response = submit(client, "/login", {"email": unknown, "password": "incorrect"})
    known = submit(client, "/login", {"email": ALICE, "password": "incorrect"})
    assert response.status_code == known.status_code == 401
    assert response.text == known.text
    row = db.execute("SELECT * FROM login_attempts WHERE user_id IS NULL").fetchone()
    assert unknown not in str(tuple(row)) and len(row["account_tag"]) == 64


def test_internal_error_is_generic_and_has_header_policy(app, client, monkeypatch):
    def unavailable():
        raise RuntimeError("Internal operating details")

    monkeypatch.setitem(app.config, "PROPAGATE_EXCEPTIONS", False)
    monkeypatch.setitem(app.view_functions, "portal.index", unavailable)
    response = client.get("/")
    assert response.status_code == 500 and "Internal operating details" not in response.text
    assert_uncacheable(response)
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    assert "Server" not in response.headers


def test_https_adapter_preserves_headers_when_flask_returns_an_empty_body(app):
    """Exercise the same WSGI-to-ASGI boundary used by the live TLS listener."""

    async def request(method):
        messages = []
        scope = {
            "type": "http",
            "scheme": "https",
            "method": method,
            "path": "/login",
            "http_version": "1.1",
            "query_string": b"",
            "headers": [(b"host", b"127.0.0.1:8443")],
            "server": ("127.0.0.1", 8443),
            "client": ("127.0.0.1", 50001),
        }

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            messages.append(message)

        await asgi_app(app)(scope, receive, send)
        return messages

    for method in ("HEAD", "OPTIONS"):
        messages = asyncio.run(request(method))
        assert messages[0]["type"] == "http.response.start"
        assert messages[0]["status"] == 200
        headers = dict(messages[0]["headers"])
        assert headers[b"x-frame-options"] == b"DENY" and b"server" not in headers
        assert headers[b"cache-control"] == b"no-store, max-age=0"
        assert headers[b"pragma"] == b"no-cache"
        assert b"content-security-policy" in headers and b"strict-transport-security" in headers
        assert not any(message.get("body") for message in messages[1:])
        assert messages[-1]["more_body"] is False


def test_head_requests_never_submit_forms_or_consume_an_otp_attempt(client, app, db, capsys, monkeypatch):
    for path in ("/", "/login", "/register"):
        assert client.head(path).status_code == 200
    begin(client)
    monkeypatch.setitem(app.config, "DEMO_OTP_CONSOLE", True)
    assert client.head("/mfa").status_code == 200
    assert "verification code" not in capsys.readouterr().out
    assert db.execute("SELECT COUNT(*) FROM login_attempts").fetchone()[0] == 0
    assert submit(client, "/mfa", {"code": current_code(app)}).status_code == 302
    before = balances(db)
    for path in ("/dashboard", "/transfer", "/support", "/transactions/search", "/account/1", "/receipt/1"):
        result = client.head(path)
        assert result.status_code == 200 and not result.data
    assert balances(db) == before and "transfer" not in events(db)
