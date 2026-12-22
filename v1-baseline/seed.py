"""Create a disposable, fictional v1 data set. Never reset an existing database."""

import sqlite3
import time
from pathlib import Path

DATABASE = Path(__file__).resolve().with_name("baseline.sqlite3")

PEOPLE = (
    ("Morgan Ellis", "admin", "admin-demo", "admin"),
    ("Alice Carter", "alice", "alice-demo", "customer"),
    ("Bob Walker", "bob", "bob-demo", "customer"),
    ("Charlie Reed", "charlie", "charlie-demo", "customer"),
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


def seed(path=DATABASE):
    if Path(path).exists():
        print(f"Keeping existing {path.name}")
        return
    now = int(time.time())
    db = sqlite3.connect(path)
    try:
        db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))
        for name, handle, password, role in PEOPLE:
            db.execute(
                "INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)",
                (name, handle + "@apextrust.local", password, role),
            )
        for user_id, number, balance, note in ACCOUNTS:
            account_id = db.execute(
                "INSERT INTO accounts(user_id,number,balance_cents) VALUES(?,?,?)",
                (user_id, number, balance),
            ).lastrowid
            entries = list(ACTIVITY)
            entries.insert(
                0, (30, "Opening balance", "ApexTrust Bank", balance - sum(row[3] for row in ACTIVITY))
            )
            for days, title, merchant, cents in entries:
                db.execute(
                    "INSERT INTO transactions VALUES(NULL,?,?,?,?,?)",
                    (account_id, cents, title, merchant, now - days * 86400),
                )
            db.execute("INSERT INTO support_notes VALUES(NULL,?,?,?)", (user_id, note, now - 3 * 86400))
        db.execute("INSERT INTO audit_logs VALUES(NULL,1,'seed','Demo accounts created',?)", (now,))
        db.commit()
        print("Created prototype with 4 users and 3 accounts.")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
