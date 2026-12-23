"""Policy applied to every Flask request, including denied requests and errors."""

import hashlib
import hmac
import secrets
import time
from datetime import datetime
from functools import wraps

from flask import abort, current_app, g, render_template, request, session
from werkzeug.exceptions import HTTPException, SecurityError

from .store import atomic, audit, get_db

HEADERS = {
    "Strict-Transport-Security": "max-age=31536000",
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'self'; img-src 'self'; font-src 'self'; "
        "script-src 'none'; object-src 'none'; base-uri 'none'; form-action 'self'; "
        "frame-ancestors 'none'; connect-src 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
    "Cache-Control": "no-store, max-age=0",
    "Pragma": "no-cache",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def digest(token):
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def end_session():
    if handle := session.get("handle"):
        get_db().execute("DELETE FROM auth_sessions WHERE token_hash=?", (digest(handle),))
    session.clear()
    g.user = g.pending = None


def rotate_session(uid, stage, now):
    end_session()
    handle = secrets.token_urlsafe(32)
    get_db().execute(
        "INSERT INTO auth_sessions(token_hash,user_id,stage,issued_at,last_seen) VALUES(?,?,?,?,?)",
        (digest(handle), uid, stage, now, now),
    )
    session["handle"] = handle
    session.permanent = True
    csrf_token()


def current_identity():
    if "handle" not in session:
        return None
    return (
        get_db()
        .execute(
            "SELECT u.id,u.name,u.email,u.role,s.stage,s.issued_at,s.last_seen "
            "FROM auth_sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=?",
            (digest(session["handle"]),),
        )
        .fetchone()
    )


def expired(row, now):
    settings = current_app.config
    if row["stage"] == "mfa":
        return now - row["issued_at"] >= settings["MFA_LIFETIME"]
    return (
        now - row["last_seen"] >= settings["IDLE_TIMEOUT"]
        or now - row["issued_at"] >= settings["MAX_SESSION_AGE"]
    )


def load_identity():
    g.user = g.pending = None
    if "handle" not in session or request.endpoint == "static":
        return
    db = get_db()
    with atomic(db):
        row = current_identity()
        now = int(time.time())
        if not row:
            session.clear()
        elif expired(row, now):
            end_session()
            audit("session_expired", row["stage"], row["id"])
        elif row["stage"] == "mfa":
            g.pending = row
        else:
            g.user = row
            db.execute(
                "UPDATE auth_sessions SET last_seen=? WHERE token_hash=?",
                (now, digest(session["handle"])),
            )


def require_role(role):
    def decorate(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None or g.user["role"] != role:
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorate


def recheck(stage, role=None):
    """Repeat the live session and authority check inside a write transaction."""
    row = current_identity()
    if (
        not row
        or row["stage"] != stage
        or expired(row, int(time.time()))
        or (role and row["role"] != role)
    ):
        abort(403)
    return row


def validate_request():
    if isinstance(request.routing_exception, SecurityError):
        raise request.routing_exception
    if not request.is_secure:
        abort(400)
    load_identity()
    if request.method == "POST":
        supplied = request.form.get("csrf_token", "")
        expected = session.get("csrf")
        if not expected or not supplied.isascii() or not hmac.compare_digest(expected, supplied):
            abort(403)
        if request.files or any(len(values) != 1 for _, values in request.form.lists()):
            abort(400)


def common_context():
    viewer = g.get("user")
    return {"viewer": viewer, "is_admin": bool(viewer and viewer["role"] == "admin")}


def harden(response):
    response.headers.update(HEADERS)
    response.headers.pop("Server", None)
    return response


def http_error(error):
    # Keep protocol headers such as Allow and Retry-After. Only use fixed public messages.
    response = error.get_response()
    if isinstance(error, SecurityError):
        # Untrusted hosts have no URL adapter. Do not render links based on that host.
        response.set_data("Invalid request host.")
        response.content_type = "text/plain; charset=utf-8"
        return response
    if error.code == 403:
        actor = g.get("user") or g.get("pending")
        audit("forbidden", request.endpoint or "unknown", actor["id"] if actor else None)
    public = {
        400: "Check the fields and try again.",
        403: "Sign in with the appropriate account or refresh the page and try again.",
        404: "We could not find that page.",
        405: "Use the action provided on the banking page.",
        409: "This request has already been processed. Review your account activity.",
        413: "The request exceeded the allowed size.",
        429: "Too many unsuccessful attempts. Try again after the waiting period.",
    }
    message = public.get(error.code, "We could not complete this request. Please try again later.")
    if error.code == 429 and isinstance(error.retry_after, int):
        # The demo and its browser run on the same Windows workstation.
        retry_at = datetime.fromtimestamp(int(time.time()) + error.retry_after)
        message = (
            "Too many unsuccessful sign-in attempts. "
            f"Try again at {retry_at:%H:%M:%S} local time."
        )
    response.set_data(render_template("error.html", code=error.code, message=message))
    response.content_type = "text/html; charset=utf-8"
    return response


def install(app):
    app.jinja_env.autoescape = True
    app.jinja_env.globals["csrf_token"] = csrf_token
    app.context_processor(common_context)
    app.before_request(validate_request)
    app.after_request(harden)
    app.register_error_handler(HTTPException, http_error)
