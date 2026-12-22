"""First draft for a local code review. Fictional data only, no network deployment."""

import secrets
import sqlite3
import time
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from functools import wraps
from pathlib import Path

from flask import (
    Flask,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

ROOT = Path(__file__).resolve().parent
app = Flask(__name__, root_path=str(ROOT))
app.config.update(SECRET_KEY=secrets.token_bytes(32), DATABASE=ROOT / "baseline.sqlite3")


def money(cents):
    units, fraction = divmod(abs(cents), 100)
    return f"{'-' if cents < 0 else ''}${units:,}.{fraction:02d}"


def date_label(timestamp, full=False):
    stamp = datetime.fromtimestamp(timestamp, UTC)
    return stamp.strftime("%d %b %Y, %H:%M UTC" if full else "%d %b %Y")


app.jinja_env.filters.update(money=money, date_label=date_label)


def db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
    return g.db


def one(query):
    return db().execute(query).fetchone()


def rows(query):
    return db().execute(query).fetchall()


@app.teardown_appcontext
def close_db(_error):
    if (connection := g.pop("db", None)) is not None:
        connection.close()


@app.before_request
def load_user():
    g.user = None
    if "uid" in session:
        g.user = one(f"SELECT * FROM users WHERE id={session['uid']}")


@app.context_processor
def context():
    return {"viewer": g.user, "is_admin": request.cookies.get("role") == "admin"}


def signed_in(view):
    @wraps(view)
    def check(*args, **kwargs):
        if not g.user:
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return check


def my_account():
    account = one(f"SELECT * FROM accounts WHERE user_id={g.user['id']}")
    if not account:
        abort(403)
    return account


def log(event, detail):
    db().execute(
        "INSERT INTO audit_logs VALUES(NULL,?,?,?,?)", (g.user["id"], event, detail, int(time.time()))
    )


@app.get("/")
def index():
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        role = request.form.get("role", "customer")
        try:
            with db():
                uid = (
                    db()
                    .execute(
                        f"INSERT INTO users(name,email,password,role) VALUES('{name}','{email}','{password}','{role}')"
                    )
                    .lastrowid
                )
                if role == "customer":
                    number = 1000000000 + secrets.randbelow(9000000000)
                    db().execute(
                        f"INSERT INTO accounts(user_id,number,balance_cents) VALUES({uid},'{number}',0)"
                    )
        except sqlite3.Error:
            flash("Check your registration details and try again.", "error")
            return render_template("register.html"), 400
        flash("Account created. Sign in to get started.", "success")
        return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        user = one(f"SELECT * FROM users WHERE email='{email}' AND password='{password}'")
        if not user:
            flash("Check your email and password.", "error")
            return render_template("login.html"), 401
        session["uid"] = user["id"]
        response = redirect(url_for("admin" if user["role"] == "admin" else "dashboard"))
        response.set_cookie("role", user["role"])
        return response
    return render_template("login.html")


@app.route("/logout", methods=["GET", "POST"])
def logout():
    session.clear()
    response = redirect(url_for("index"))
    response.delete_cookie("role")
    return response


@app.get("/dashboard")
@signed_in
def dashboard():
    account = my_account()
    items = rows(
        f"SELECT * FROM transactions WHERE account_id={account['id']} "
        "ORDER BY created_at DESC, id DESC LIMIT 5"
    )
    return render_template("dashboard.html", account=account, items=items)


@app.get("/account/<int:account_id>")
@signed_in
def account_detail(account_id):
    account = one(
        f"SELECT a.*,u.name FROM accounts a JOIN users u ON u.id=a.user_id WHERE a.id={account_id}"
    )
    if not account:
        abort(404)
    items = rows(
        f"SELECT * FROM transactions WHERE account_id={account_id} ORDER BY created_at DESC,id DESC"
    )
    return render_template("account.html", account=account, items=items)


@app.get("/receipt/<int:tx_id>")
@signed_in
def receipt(tx_id):
    item = one(
        "SELECT t.*,a.number FROM transactions t JOIN accounts a ON a.id=t.account_id "
        f"WHERE t.id={tx_id}"
    )
    if not item:
        abort(404)
    return render_template("receipt.html", item=item)


@app.get("/transactions/search")
@signed_in
def search():
    account = my_account()
    q = request.args.get("q", "")
    items = rows(
        f"SELECT * FROM transactions WHERE account_id={account['id']} "
        f"AND description LIKE '%{q}%' ORDER BY created_at DESC,id DESC"
    )
    return render_template("search.html", account=account, q=q, items=items)


@app.route("/transfer", methods=["GET", "POST"])
@signed_in
def transfer():
    account = my_account()
    if request.method == "POST":
        source = int(request.form.get("source_account_id", account["id"]))
        number = request.form["recipient"]
        memo = request.form.get("memo") or "Bank transfer"
        recipient = one(f"SELECT * FROM accounts WHERE number='{number}'")
        try:
            cents = int(Decimal(request.form["amount"]) * 100)
        except (ValueError, InvalidOperation, OverflowError):
            cents = None
        if not recipient or cents is None:
            flash("Check the account number and amount.", "error")
            return render_template("transfer.html", account=account), 400
        now = int(time.time())
        with db():
            db().execute(f"UPDATE accounts SET balance_cents=balance_cents-({cents}) WHERE id={source}")
            db().execute(
                f"UPDATE accounts SET balance_cents=balance_cents+({cents}) WHERE id={recipient['id']}"
            )
            tx = (
                db()
                .execute(
                    "INSERT INTO transactions VALUES(NULL,?,?,?,?,?)",
                    (source, -cents, memo, number, now),
                )
                .lastrowid
            )
            db().execute(
                "INSERT INTO transactions VALUES(NULL,?,?,?,?,?)",
                (recipient["id"], cents, memo, account["number"], now),
            )
            log("transfer", f"Receipt {tx}")
        flash("Transfer complete.", "success")
        return redirect(url_for("receipt", tx_id=tx))
    return render_template("transfer.html", account=account)


@app.route("/support", methods=["GET", "POST"])
@signed_in
def support():
    uid = g.user["id"]
    if request.method == "POST":
        body = request.form["body"]
        with db():
            db().execute(f"INSERT INTO support_notes VALUES(NULL,{uid},'{body}',{int(time.time())})")
        flash("Your note was submitted.", "success")
        return redirect(url_for("support"))
    notes = rows(f"SELECT * FROM support_notes WHERE user_id={uid} ORDER BY created_at DESC,id DESC")
    return render_template("support.html", notes=notes)


@app.route("/admin", methods=["GET", "POST"])
@signed_in
def admin():
    if request.method == "POST":
        account_id = int(request.form["account_id"])
        with db():
            db().execute(f"UPDATE accounts SET frozen=1-frozen WHERE id={account_id}")
            log("status_change", f"Account {account_id}")
        flash("Account status updated.", "success")
        return redirect(url_for("admin"))
    customers = rows(
        "SELECT u.name,u.email,u.role,a.* FROM users u LEFT JOIN accounts a "
        "ON u.id=a.user_id ORDER BY u.id"
    )
    logs = rows(
        "SELECT l.*,u.email FROM audit_logs l LEFT JOIN users u ON u.id=l.user_id "
        "ORDER BY l.id DESC LIMIT 100"
    )
    total = one("SELECT COALESCE(SUM(balance_cents),0) FROM accounts")[0]
    return render_template("admin.html", customers=customers, logs=logs, total=total)


@app.errorhandler(403)
@app.errorhandler(404)
def error(exc):
    return render_template("error.html", code=exc.code, message=exc.description), exc.code


if __name__ == "__main__":
    if not app.config["DATABASE"].is_file():
        raise SystemExit("Run seed.py before starting the prototype.")
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False, load_dotenv=False)
