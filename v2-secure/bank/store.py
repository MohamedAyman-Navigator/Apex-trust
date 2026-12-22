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


def client_ip():
    # This loopback deployment does not sit behind a trusted forwarding proxy.
    return request.remote_addr or "unknown"


def audit(event, detail, user_id=None):
    get_db().execute(
        "INSERT INTO audit_logs(user_id,event,detail,ip,created_at) VALUES(?,?,?,?,?)",
        (user_id, event, detail, client_ip(), int(time.time())),
    )
