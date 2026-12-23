"""Application factory for the HTTPS portal. No default signing secret."""

import os
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography.fernet import Fernet
from dotenv import dotenv_values
from flask import Flask

from . import auth, portal, security
from .credentials import HASHER
from .store import close_db, get_db, upgrade_text_limits
from .validation import TEXT_FIELDS

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT.parent


def money(cents):
    units, fraction = divmod(abs(cents), 100)
    return f"{'-' if cents < 0 else ''}${units:,}.{fraction:02d}"


def date_label(timestamp, full=False):
    stamp = datetime.fromtimestamp(timestamp, UTC)
    return stamp.strftime("%d %b %Y, %H:%M UTC" if full else "%d %b %Y")


def create_app(config=None):
    env = dotenv_values(PROJECT / ".env", interpolate=False)
    app = Flask(__name__, root_path=str(ROOT))
    app.config.from_mapping(
        DATABASE=ROOT / "bank.sqlite3",
        SECRET_KEY=env.get("SECRET_KEY"),
        OTP_ENCRYPTION_KEY=env.get("OTP_ENCRYPTION_KEY"),
        DEMO_OTP_CONSOLE=os.environ.get("DEMO_OTP_CONSOLE", env.get("DEMO_OTP_CONSOLE")) == "1",
        SESSION_COOKIE_NAME="__Host-apextrust",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SECURE=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_PATH="/",
        SESSION_COOKIE_DOMAIN=None,
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
        SESSION_REFRESH_EACH_REQUEST=False,
        IDLE_TIMEOUT=900,
        MAX_SESSION_AGE=28800,
        MFA_LIFETIME=300,
        ACCOUNT_FAILURE_LIMIT=5,
        IP_FAILURE_LIMIT=15,
        LOCK_SECONDS=900,
        MAX_CONTENT_LENGTH=16 * 1024,
        MAX_FORM_MEMORY_SIZE=16 * 1024,
        MAX_FORM_PARTS=12,
        TRUSTED_HOSTS=["127.0.0.1"],
        SERVER_NAME="127.0.0.1:8443",
        PREFERRED_URL_SCHEME="https",
    )
    if config:
        app.config.update(config)
    if len(app.secret_key or "") < 64 or not app.config["OTP_ENCRYPTION_KEY"]:
        raise RuntimeError("Missing or invalid local keys. Run scripts/setup.ps1 first.")
    app.extensions["otp_cipher"] = Fernet(app.config["OTP_ENCRYPTION_KEY"])
    app.extensions["dummy_hash"] = HASHER.hash(secrets.token_urlsafe(32))
    app.teardown_appcontext(close_db)
    if Path(app.config["DATABASE"]).is_file():
        with app.app_context():
            upgrade_text_limits(get_db())
    app.jinja_env.filters.update(money=money, date_label=date_label)
    app.jinja_env.globals["text_fields"] = TEXT_FIELDS
    security.install(app)
    app.register_blueprint(auth.bp)
    app.register_blueprint(portal.bp)
    return app
