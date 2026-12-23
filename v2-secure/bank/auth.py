"""Two-step sign-in with independent account and address limits."""

import hmac
import re
import secrets
import sqlite3
import time

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    url_for,
)
from werkzeug.exceptions import TooManyRequests

from .credentials import (
    HASHER,
    make_otp,
    strong_password,
    totp,
    valid_email,
    verify_password,
)
from .security import end_session, recheck, rotate_session
from .store import atomic, audit, client_ip, get_db
from .validation import TEXT_FIELDS

bp = Blueprint("auth", __name__)


def overview(user):
    return redirect(url_for("portal.admin" if user["role"] == "admin" else "portal.dashboard"))


def invalid(page, message, status=400, **context):
    flash(message, "error")
    return render_template(page, **context), status


@bp.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return overview(g.user)
    if request.method != "POST":
        return render_template("register.html")
    name = request.form.get("name", "")
    if error := TEXT_FIELDS["name"].error(name):
        return invalid("register.html", error)
    name = name.strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    if not valid_email(email):
        return invalid("register.html", "Enter a valid email address.")
    if not strong_password(password):
        return invalid("register.html", "Your password must meet all the requirements below.")

    secret, encrypted = make_otp()
    encoded = HASHER.hash(password)
    db = get_db()
    try:
        with atomic(db):
            # Registration has no client-controlled privilege field.
            uid = db.execute(
                "INSERT INTO users(name,email,password_hash,otp_encrypted,role) VALUES(?,?,?,?,?)",
                (name, email, encoded, encrypted, "customer"),
            ).lastrowid
            number = str(1_000_000_000 + secrets.randbelow(9_000_000_000))
            db.execute("INSERT INTO accounts(user_id,number) VALUES(?,?)", (uid, number))
            audit("registered", "Customer account created", uid)
            end_session()
    except sqlite3.IntegrityError:
        return invalid("register.html", "We could not create an account with those details.", 409)
    # The only display of the setup key. Never put it in a URL, cookie or audit record.
    return render_template("enroll.html", email=email, setup_key=secret), 201


def account_tag(email):
    return hmac.digest(
        current_app.secret_key.encode("utf-8"), b"attempts/" + email.encode("utf-8"), "sha256"
    ).hex()


def limits(db, tag, now):
    """Compute both rolling failure counts and fixed lock expiry times."""
    cutoff = now - current_app.config["LOCK_SECONDS"]
    account = db.execute(
        "SELECT COUNT(*),COALESCE(MAX(account_until),0) FROM login_attempts "
        "WHERE account_tag=? AND cleared=0 AND created_at>?",
        (tag, cutoff),
    ).fetchone()
    address = db.execute(
        "SELECT COUNT(*),COALESCE(MAX(ip_until),0) FROM login_attempts WHERE ip=? AND created_at>?",
        (client_ip(), cutoff),
    ).fetchone()
    wait = max(account[1], address[1]) - now
    if wait > 0:
        raise TooManyRequests(retry_after=wait)
    return account[0], address[0]


def failure(db, uid, tag, kind, now, counts):
    """Commit the fifth failure before returning 429. Blocked requests do not extend it."""
    config = current_app.config
    until = now + config["LOCK_SECONDS"]
    account_lock = counts[0] + 1 >= config["ACCOUNT_FAILURE_LIMIT"]
    ip_lock = counts[1] + 1 >= config["IP_FAILURE_LIMIT"]
    db.execute(
        "INSERT INTO login_attempts(user_id,account_tag,ip,kind,created_at,account_until,ip_until) "
        "VALUES(?,?,?,?,?,?,?)",
        (uid, tag, client_ip(), kind, now, until if account_lock else 0, until if ip_lock else 0),
    )
    audit("login_failed", kind, uid)
    if account_lock:
        audit("account_locked", "15 minutes", uid)
        if uid is not None:
            db.execute("DELETE FROM auth_sessions WHERE user_id=? AND stage=?", (uid, "mfa"))
    if ip_lock:
        audit("ip_limited", "15 minutes", uid)
    if account_lock or ip_lock:
        end_session()
        return True
    return False


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return overview(g.user)
    if request.method != "POST":
        return render_template("login.html")
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    if not (valid_email(email) and 1 <= len(password) <= 128):
        return invalid("login.html", "Check your email and password.")
    tag = account_tag(email)
    db = get_db()
    with atomic(db):
        now = int(time.time())
        counts = limits(db, tag, now)
        user = db.execute("SELECT id,password_hash FROM users WHERE email=?", (email,)).fetchone()
        encoded = user["password_hash"] if user else current_app.extensions["dummy_hash"]
        if verify_password(encoded, password) and user:
            if HASHER.check_needs_rehash(encoded):
                db.execute(
                    "UPDATE users SET password_hash=? WHERE id=?", (HASHER.hash(password), user["id"])
                )
            rotate_session(user["id"], "mfa", now)
            audit("mfa_required", "Password verified", user["id"])
            return redirect(url_for("auth.mfa"))
        blocked = failure(db, user["id"] if user else None, tag, "password", now, counts)
    if blocked:
        raise TooManyRequests(retry_after=current_app.config["LOCK_SECONDS"])
    return invalid(
        "login.html",
        "We could not verify your email and password. Check for extra spaces and try again.",
        401,
    )


@bp.route("/mfa", methods=["GET", "POST"])
def mfa():
    if g.user:
        return overview(g.user)
    if not g.pending:
        abort(403)
    db = get_db()
    demo = current_app.config["DEMO_OTP_CONSOLE"]
    with atomic(db):
        user = recheck("mfa")
        now = int(time.time())
        tag = account_tag(user["email"])
        counts = limits(db, tag, now)
        record = db.execute(
            "SELECT otp_encrypted,last_totp_step FROM users WHERE id=?", (user["id"],)
        ).fetchone()
        factor = totp(record)
        step = now // factor.interval
        if request.method != "POST":
            if demo and request.method == "GET":
                if step > record["last_totp_step"]:
                    remaining = factor.interval - now % factor.interval
                    print(
                        f"[Classroom only] Current verification code: {factor.at(now)} "
                        f"({remaining}s left). If it expires, select Refresh code.",
                        flush=True,
                    )
                else:
                    print(
                        "[Classroom only] Code already used. Wait for the next interval and refresh.",
                        flush=True,
                    )
            return render_template("mfa.html", demo_otp=demo)
        code = request.form.get("code", "")
        if (
            re.fullmatch(r"[0-9]{6}", code)
            and step > record["last_totp_step"]
            and factor.verify(code, for_time=now, valid_window=0)
        ):
            db.execute("UPDATE users SET last_totp_step=? WHERE id=?", (step, user["id"]))
            db.execute("UPDATE login_attempts SET cleared=1 WHERE account_tag=?", (tag,))
            rotate_session(user["id"], "active", now)
            db.execute(
                "DELETE FROM auth_sessions WHERE issued_at<?",
                (now - current_app.config["MAX_SESSION_AGE"],),
            )
            db.execute("DELETE FROM login_attempts WHERE created_at<?", (now - 86400,))
            audit("login", "Both factors verified", user["id"])
            return overview(user)
        blocked = failure(db, user["id"], tag, "otp", now, counts)
    if blocked:
        raise TooManyRequests(retry_after=current_app.config["LOCK_SECONDS"])
    return invalid("mfa.html", "Enter a current, unused six-digit code.", 401, demo_otp=demo)


@bp.post("/logout")
def logout():
    with atomic(get_db()):
        actor = recheck("active")
        audit("logout", "Session closed", actor["id"])
        end_session()
    return redirect(url_for("portal.index"))
