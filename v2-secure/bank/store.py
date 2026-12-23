"""Request-scoped SQLite connections, transaction boundaries and audit records."""

import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from flask import current_app, g, request


def connect(path):
    connection = sqlite3.connect(path, isolation_level=None, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA trusted_schema = OFF")
    return connection


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(_error):
    if (connection := g.pop("db", None)) is not None:
        connection.close()


def initialize(db):
    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    db.executescript(schema)


@contextmanager
def atomic(db):
    """Acquire the write lock before reading mutable balances, limits or account flags."""
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def upgrade_text_limits(db):
    """Upgrade only the original v2 ledger, without reseeding or truncating old notes."""
    with atomic(db):
        table = db.execute(
            "SELECT sql FROM sqlite_schema WHERE type=? AND name=?", ("table", "transactions")
        ).fetchone()
        if not table or "length(description) BETWEEN 1 AND 120" not in table["sql"]:
            return

        # SQLite requires a table rebuild to widen the description CHECK constraint.
        db.execute(
            """CREATE TABLE transactions_new (
                id INTEGER PRIMARY KEY,
                account_id INTEGER NOT NULL REFERENCES accounts(id),
                amount_cents INTEGER NOT NULL CHECK(amount_cents <> 0),
                description TEXT NOT NULL CHECK(length(description) BETWEEN 1 AND 140),
                counterparty TEXT NOT NULL,
                transfer_ref TEXT,
                created_at INTEGER NOT NULL,
                UNIQUE (account_id, transfer_ref)
            ) STRICT"""
        )
        # Refuse to discard extra columns, triggers or indexes on a customized ledger.
        extra = db.execute(
            "SELECT 1 FROM sqlite_schema WHERE tbl_name=? AND type IN (?,?) "
            "AND name<>? AND sql IS NOT NULL",
            ("transactions", "index", "trigger", "activity"),
        ).fetchone()
        old_columns = db.execute("PRAGMA table_xinfo(transactions)").fetchall()
        new_columns = db.execute("PRAGMA table_xinfo(transactions_new)").fetchall()
        if extra or old_columns != new_columns:
            raise RuntimeError("This customized transactions table requires a manual migration.")
        db.execute(
            "INSERT INTO transactions_new(id,account_id,amount_cents,description,"
            "counterparty,transfer_ref,created_at) "
            "SELECT id,account_id,amount_cents,description,counterparty,transfer_ref,created_at "
            "FROM transactions"
        )
        db.execute("DROP TABLE transactions")
        db.execute("ALTER TABLE transactions_new RENAME TO transactions")
        db.execute("CREATE INDEX activity ON transactions(account_id, created_at DESC, id DESC)")

        # Older notes could contain up to 1,000 characters. Limit only new or edited text.
        db.execute(
            """CREATE TRIGGER note_insert_limit BEFORE INSERT ON support_notes
               WHEN length(NEW.body) > 500
               BEGIN SELECT RAISE(ABORT, 'Support note exceeds 500 characters'); END"""
        )
        db.execute(
            """CREATE TRIGGER note_update_limit BEFORE UPDATE OF body ON support_notes
               WHEN length(NEW.body) > 500
               BEGIN SELECT RAISE(ABORT, 'Support note exceeds 500 characters'); END"""
        )


def client_ip():
    # This loopback deployment does not sit behind a trusted forwarding proxy.
    return request.remote_addr or "unknown"


def audit(event, detail, user_id=None):
    get_db().execute(
        "INSERT INTO audit_logs(user_id,event,detail,ip,created_at) VALUES(?,?,?,?,?)",
        (user_id, event, detail, client_ip(), int(time.time())),
    )
