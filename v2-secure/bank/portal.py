"""Customer-scoped reads and the bank's two privileged write workflows."""

import re
import secrets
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
    session,
    url_for,
)
from itsdangerous import BadData, URLSafeTimedSerializer

from .security import digest, recheck, require_role
from .store import atomic, audit, get_db
from .validation import TEXT_FIELDS

bp = Blueprint("portal", __name__)
customer = require_role("customer")
admin_only = require_role("admin")
MAX_ID = 2**63 - 1
MAX_BALANCE = 999_999_999_999


def my_account():
    account = get_db().execute("SELECT * FROM accounts WHERE user_id=?", (g.user["id"],)).fetchone()
    if not account:
        abort(403)
    return account


@bp.get("/")
def index():
    return render_template("index.html")


@bp.get("/dashboard")
@customer
def dashboard():
    account = my_account()
    items = (
        get_db()
        .execute(
            "SELECT * FROM transactions WHERE account_id=? ORDER BY created_at DESC,id DESC LIMIT ?",
            (account["id"], 5),
        )
        .fetchall()
    )
    return render_template("dashboard.html", account=account, items=items)


@bp.get("/account/<int:account_id>")
@customer
def account_detail(account_id):
    if account_id > MAX_ID:
        abort(403)
    db = get_db()
    account = db.execute(
        "SELECT a.*,u.name FROM accounts a JOIN users u ON u.id=a.user_id WHERE a.id=? AND a.user_id=?",
        (account_id, g.user["id"]),
    ).fetchone()
    if account is None:
        abort(403)
    items = db.execute(
        "SELECT * FROM transactions WHERE account_id=? ORDER BY created_at DESC,id DESC",
        (account_id,),
    ).fetchall()
    return render_template("account.html", account=account, items=items)


@bp.get("/receipt/<int:tx_id>")
@customer
def receipt(tx_id):
    if tx_id > MAX_ID:
        abort(403)
    item = (
        get_db()
        .execute(
            "SELECT t.*,a.number FROM transactions t JOIN accounts a ON a.id=t.account_id "
            "WHERE t.id=? AND a.user_id=?",
            (tx_id, g.user["id"]),
        )
        .fetchone()
    )
    if item is None:
        abort(403)
    return render_template("receipt.html", item=item)


@bp.get("/transactions/search")
@customer
def search():
    account = my_account()
    q = request.args.get("q", "")
    if len(request.args.getlist("q")) > 1:
        abort(400)
    if error := TEXT_FIELDS["q"].error(q):
        flash(error, "error")
        return render_template("search.html", account=account, items=None, q=""), 400
    # Literal substring search, including literal percent signs and underscores.
    items = (
        get_db()
        .execute(
            "SELECT * FROM transactions WHERE account_id=? AND instr(lower(description), lower(?))>0 "
            "ORDER BY created_at DESC,id DESC",
            (account["id"], q),
        )
        .fetchall()
    )
    return render_template("search.html", account=account, items=items, q=q)


def payment_signer():
    return URLSafeTimedSerializer(current_app.secret_key, salt="apextrust-payment-v1")


def transfer_form(account, message=None):
    # Different tabs receive independent references. The server binds each to this login.
    token = payment_signer().dumps([g.user["id"], digest(session["handle"]), secrets.token_hex(16)])
    if message:
        flash(message, "error")
    return render_template(
        "transfer.html", account=account, payment_token=token
    ), 400 if message else 200


def payment_reference():
    try:
        uid, bound_session, ref = payment_signer().loads(
            request.form.get("payment_token", ""), max_age=current_app.config["IDLE_TIMEOUT"]
        )
    except (BadData, ValueError, TypeError):
        abort(403)
    if (uid, bound_session) != (g.user["id"], digest(session["handle"])):
        abort(403)
    return ref


def parse_cents(value):
    # No binary floats, signs, scientific notation, rounding or fractional cents.
    if not re.fullmatch(r"(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1,2})?", value):
        return None
    dollars, _, fraction = value.partition(".")
    cents = int(dollars) * 100 + int(fraction.ljust(2, "0"))
    return cents if cents > 0 else None


@bp.route("/transfer", methods=["GET", "POST"])
@customer
def transfer():
    if request.method != "POST":
        return transfer_form(my_account())
    if set(request.form) - {"csrf_token", "payment_token", "recipient", "amount", "memo"}:
        abort(403)
    ref = payment_reference()
    number = request.form.get("recipient", "")
    amount = parse_cents(request.form.get("amount", ""))
    memo = request.form.get("memo", "")
    if not amount or not re.fullmatch(r"[0-9]{10}", number):
        return transfer_form(
            my_account(),
            "Use a ten-digit recipient number and a positive USD amount with at most two decimal places.",
        )
    if error := TEXT_FIELDS["memo"].error(memo):
        return transfer_form(my_account(), error)
    memo = memo.strip() or "Bank transfer"

    db = get_db()
    with atomic(db):
        user = recheck("active", "customer")
        source = my_account()
        destination = db.execute("SELECT * FROM accounts WHERE number=?", (number,)).fetchone()
        if not destination or source["id"] == destination["id"]:
            return transfer_form(source, "Choose another valid ApexTrust account.")
        if source["frozen"] or destination["frozen"]:
            abort(403)
        if db.execute(
            "SELECT 1 FROM transactions WHERE account_id=? AND transfer_ref=?", (source["id"], ref)
        ).fetchone():
            abort(409)
        if source["balance_cents"] < amount:
            return transfer_form(source, "Insufficient funds for this transfer.")
        if destination["balance_cents"] > MAX_BALANCE - amount:
            return transfer_form(source, "The recipient cannot accept this amount.")
        db.execute(
            "UPDATE accounts SET balance_cents=balance_cents-? WHERE id=?", (amount, source["id"])
        )
        db.execute(
            "UPDATE accounts SET balance_cents=balance_cents+? WHERE id=?", (amount, destination["id"])
        )
        now = int(time.time())
        debit = db.execute(
            "INSERT INTO transactions(account_id,amount_cents,description,counterparty,transfer_ref,created_at) "
            "VALUES(?,?,?,?,?,?)",
            (source["id"], -amount, memo, number, ref, now),
        ).lastrowid
        db.execute(
            "INSERT INTO transactions(account_id,amount_cents,description,counterparty,transfer_ref,created_at) "
            "VALUES(?,?,?,?,?,?)",
            (destination["id"], amount, memo, source["number"], ref, now),
        )
        audit("transfer", f"Receipt {debit} posted", user["id"])
    flash("Transfer complete.", "success")
    return redirect(url_for("portal.receipt", tx_id=debit))


def support_form(message=None):
    if message:
        flash(message, "error")
    notes = get_db().execute(
        "SELECT * FROM support_notes WHERE user_id=? ORDER BY created_at DESC,id DESC", (g.user["id"],)
    ).fetchall()
    return render_template("support.html", notes=notes), 400 if message else 200


@bp.route("/support", methods=["GET", "POST"])
@customer
def support():
    if request.method != "POST":
        return support_form()
    body = request.form.get("body", "")
    if error := TEXT_FIELDS["body"].error(body):
        return support_form(error)
    db = get_db()
    with atomic(db):
        user = recheck("active", "customer")
        db.execute(
            "INSERT INTO support_notes(user_id,body,created_at) VALUES(?,?,?)",
            (user["id"], body.strip(), int(time.time())),
        )
    flash("Your note was submitted.", "success")
    return redirect(url_for("portal.support"))


@bp.route("/admin", methods=["GET", "POST"])
@admin_only
def admin():
    db = get_db()
    if request.method == "POST":
        account_id = request.form.get("account_id", "")
        action = request.form.get("action")
        if not re.fullmatch(r"[1-9][0-9]{0,17}", account_id) or action not in {"freeze", "unfreeze"}:
            abort(400)
        with atomic(db):
            user = recheck("active", "admin")
            changed = db.execute(
                "UPDATE accounts SET frozen=? WHERE id=?", (int(action == "freeze"), int(account_id))
            ).rowcount
            if not changed:
                abort(404)
            audit(action, f"Account {account_id}", user["id"])
        flash("Account status updated.", "success")
        return redirect(url_for("portal.admin"))
    customers = db.execute(
        "SELECT u.name,u.email,u.role,a.* FROM users u LEFT JOIN accounts a ON a.user_id=u.id "
        "ORDER BY u.id"
    ).fetchall()
    logs = db.execute(
        "SELECT l.*,u.email FROM audit_logs l LEFT JOIN users u ON u.id=l.user_id "
        "ORDER BY l.id DESC LIMIT ?",
        (100,),
    ).fetchall()
    total = sum(user["balance_cents"] or 0 for user in customers)
    return render_template("admin.html", customers=customers, logs=logs, total=total)
