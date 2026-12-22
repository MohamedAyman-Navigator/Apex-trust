"""Initialize the hardened classroom ledger once. The listed demo passwords are public."""

import time
from pathlib import Path

from bank import create_app
from bank.credentials import HASHER, make_otp, strong_password, totp
from bank.store import atomic, get_db, initialize

PEOPLE = (
    ("Morgan Ellis", "admin", "Cedar!Vault73North", "admin"),
    ("Alice Carter", "alice", "River!Cobalt27Sky", "customer"),
    ("Bob Walker", "bob", "Meadow#Transit84Pine", "customer"),
    ("Charlie Reed", "charlie", "Harbor%Summit96Blue", "customer"),
)
ACCOUNTS = (
    (2, "1000204820", 1248050, "Can I receive a monthly account statement?"),
    (3, "1000207316", 867525, "Please confirm my transfer notification settings."),
    (4, "1000209624", 2340000, "How can I update my billing address?"),
)
ACTIVITY = (
    (15, "Monthly Salary", "Northstar Design", 485000),
    (10, "Rent Payment", "Parkside Homes", -147500),
    (7, "Grocery Market", "Green Market", -9640),
    (5, "Freelance Invoice", "Linden Studio", 85000),
    (2, "Transit Pass", "City Transit", -7200),
    (1, "Coffee & Bakery", "Willow Café", -1250),
)


def populate(db):
    now = int(time.time())
    with atomic(db):
        for name, handle, password, role in PEOPLE:
            if not strong_password(password):
                raise ValueError("A demo password violates the registration policy.")
            _, encrypted = make_otp()
            db.execute(
                "INSERT INTO users(name,email,password_hash,otp_encrypted,role) VALUES(?,?,?,?,?)",
                (name, handle + "@apextrust.local", HASHER.hash(password), encrypted, role),
            )
        for user_id, number, balance, note in ACCOUNTS:
            account_id = db.execute(
                "INSERT INTO accounts(user_id,number,balance_cents) VALUES(?,?,?)",
                (user_id, number, balance),
            ).lastrowid
            entries = list(ACTIVITY)
            opening = balance - sum(entry[3] for entry in entries)
            entries.insert(0, (30, "Opening balance", "ApexTrust Bank", opening))
            db.executemany(
                "INSERT INTO transactions(account_id,amount_cents,description,counterparty,created_at) "
                "VALUES(?,?,?,?,?)",
                [
                    (account_id, cents, title, party, now - days * 86400)
                    for days, title, party, cents in entries
                ],
            )
            db.execute(
                "INSERT INTO support_notes(user_id,body,created_at) VALUES(?,?,?)",
                (user_id, note, now - 3 * 86400),
            )
        db.execute(
            "INSERT INTO audit_logs(user_id,event,detail,ip,created_at) VALUES(?,?,?,?,?)",
            (1, "seed", "Demo accounts created", "local", now),
        )


def seed():
    app = create_app()
    with app.app_context():
        path = Path(app.config["DATABASE"])
        exists = path.exists()
        db = get_db()
        if exists:
            sample = db.execute("SELECT otp_encrypted FROM users LIMIT 1").fetchone()
            if not sample:
                raise SystemExit("Empty database. Restore a valid demo database or archive it first.")
            totp(sample)  # Verify that .env still matches this database without exposing a code.
            print("Keeping existing hardened database.")
            return
        initialize(db)
        populate(db)
        print("Created hardened database with 4 users and 3 accounts.")


if __name__ == "__main__":
    seed()
