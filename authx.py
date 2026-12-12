"""Authentication hardening: reset, verification, 2FA, lockout, CSRF, idle.

Everything here is server-enforced and testable without an email server:

* one-time password-reset tokens, hashed at rest, 30-minute expiry;
* email-verification tokens issued at sign-up;
* TOTP two-factor for staff accounts (RFC 6238, 30-second step, ±1 window);
* login lockout after repeated failures, keyed by email + address;
* CSRF double-submit protection for browser-originated state changes;
* an idle-session timeout;
* change-password for a signed-in account.

Tokens are never stored in clear text. An administrator can mint a reset link
for a locked-out user, which is the demo stand-in for an email delivery job.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import struct
import time
from datetime import date, datetime, timedelta
from typing import Any, Callable, Dict, Optional

from flask import jsonify, render_template, request, session

import database as db

SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS auth_tokens (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        kind TEXT NOT NULL,
        token_hash TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        used_at TEXT DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS login_failures (
        email TEXT NOT NULL,
        ip TEXT NOT NULL,
        failures INTEGER NOT NULL DEFAULT 0,
        locked_until TEXT DEFAULT '',
        updated_at TEXT NOT NULL,
        PRIMARY KEY (email, ip)
    )
    """,
]

USER_COLUMNS = {
    "email_verified": "INTEGER DEFAULT 1",
    "totp_secret": "TEXT DEFAULT ''",
    "totp_enabled": "INTEGER DEFAULT 0",
    "session_epoch": "INTEGER DEFAULT 0",
}

CSRF_EXEMPT = {
    "/auth/login",
    "/auth/signup",
    "/auth/forgot",
    "/auth/reset",
    "/auth/verify-email",
    "/auth/sso",
    "/api/kiosk/ticket",
}


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def init_schema(db_path: str = db.DB_PATH) -> None:
    with db.connection(db_path) as conn:
        for statement in SCHEMA:
            conn.execute(statement)
        existing = {row[1] for row in conn.execute("PRAGMA table_info(users)")}
        added = "email_verified" not in existing
        for name, spec in USER_COLUMNS.items():
            if name not in existing:
                conn.execute(f"ALTER TABLE users ADD COLUMN {name} {spec}")
        if added:
            # Accounts that predate verification are treated as already verified.
            conn.execute("UPDATE users SET email_verified = 1")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tokens_hash ON auth_tokens (token_hash)")


# ---------------------------------------------------------------------------
# Tokens
# ---------------------------------------------------------------------------


def _digest(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def issue_token(user_id: int, kind: str, minutes: int = 30) -> str:
    raw = secrets.token_urlsafe(32)
    expires = (datetime.now() + timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S")
    with db.connection() as conn:
        conn.execute(
            "INSERT INTO auth_tokens (user_id, kind, token_hash, expires_at, created_at) "
            "VALUES (?,?,?,?,?)",
            (user_id, kind, _digest(raw), expires, now()),
        )
    return raw


def consume_token(raw: str, kind: str) -> Optional[int]:
    if not raw:
        return None
    digest = _digest(raw.strip())
    with db.connection() as conn:
        row = conn.execute(
            "SELECT * FROM auth_tokens WHERE token_hash = ? AND kind = ?",
            (digest, kind),
        ).fetchone()
        if row is None or row["used_at"]:
            return None
        if row["expires_at"] < now():
            return None
        conn.execute("UPDATE auth_tokens SET used_at = ? WHERE id = ?", (now(), row["id"]))
    return int(row["user_id"])


def token_user(raw: str, kind: str) -> Optional[Dict[str, Any]]:
    """Peek at a token without consuming it (used by the reset page)."""
    if not raw:
        return None
    with db.connection() as conn:
        row = conn.execute(
            "SELECT * FROM auth_tokens WHERE token_hash = ? AND kind = ? AND used_at = ''",
            (_digest(raw.strip()), kind),
        ).fetchone()
    if row is None or row["expires_at"] < now():
        return None
    return db.get_user_by_id(int(row["user_id"]))


# ---------------------------------------------------------------------------
# Lockout
# ---------------------------------------------------------------------------


def _limits() -> tuple[int, int]:
    try:
        maximum = int(os.environ.get("GUIDANCE_LOGIN_MAX", "5"))
    except ValueError:
        maximum = 5
    try:
        minutes = int(os.environ.get("GUIDANCE_LOCK_MINUTES", "15"))
    except ValueError:
        minutes = 15
    return max(1, maximum), max(0, minutes)


def lockout_remaining(email: str, ip: str) -> int:
    with db.connection() as conn:
        row = conn.execute(
            "SELECT * FROM login_failures WHERE email = ? AND ip = ?", (email.lower(), ip)
        ).fetchone()
    if row is None or not row["locked_until"]:
        return 0
    try:
        until = datetime.strptime(row["locked_until"], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return 0
    remaining = int((until - datetime.now()).total_seconds())
    return max(0, remaining)


def record_failure(email: str, ip: str) -> int:
    maximum, minutes = _limits()
    with db.connection() as conn:
        row = conn.execute(
            "SELECT * FROM login_failures WHERE email = ? AND ip = ?", (email.lower(), ip)
        ).fetchone()
        failures = (row["failures"] if row else 0) + 1
        locked_until = ""
        if failures >= maximum and minutes > 0:
            locked_until = (datetime.now() + timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            "INSERT INTO login_failures (email, ip, failures, locked_until, updated_at) VALUES (?,?,?,?,?) "
            "ON CONFLICT(email, ip) DO UPDATE SET failures = ?, locked_until = ?, updated_at = ?",
            (email.lower(), ip, failures, locked_until, now(), failures, locked_until, now()),
        )
    return lockout_remaining(email, ip)


def clear_failures(email: str, ip: str) -> None:
    with db.connection() as conn:
        conn.execute("DELETE FROM login_failures WHERE email = ? AND ip = ?", (email.lower(), ip))


# ---------------------------------------------------------------------------
# TOTP (RFC 6238)
# ---------------------------------------------------------------------------


def new_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def totp_code(secret: str, at: Optional[float] = None, step: int = 30, digits: int = 6) -> str:
    if not secret:
        return ""
    padded = secret + "=" * ((8 - len(secret) % 8) % 8)
    key = base64.b32decode(padded)
    counter = int((at if at is not None else time.time()) // step)
    message = struct.pack(">Q", counter)
    digest = hmac.new(key, message, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{value % (10 ** digits):0{digits}d}"


def verify_totp(secret: str, code: str, window: int = 1) -> bool:
    code = (code or "").strip()
    if not secret or not code.isdigit():
        return False
    stamp = time.time()
    for offset in range(-window, window + 1):
        if hmac.compare_digest(totp_code(secret, at=stamp + offset * 30), code):
            return True
    return False


def totp_required(user: Dict[str, Any]) -> bool:
    return bool(user.get("totp_enabled")) and bool(user.get("totp_secret"))


# ---------------------------------------------------------------------------
# Session helpers
# ---------------------------------------------------------------------------


def touch_session(sess) -> bool:
    """Return False (and clear the session) when the idle limit has passed."""
    try:
        minutes = int(os.environ.get("GUIDANCE_IDLE_MINUTES", "60"))
    except ValueError:
        minutes = 60
    last = sess.get("last_seen")
    now_dt = datetime.now()
    if last:
        try:
            elapsed = (now_dt - datetime.fromisoformat(last)).total_seconds()
        except ValueError:
            elapsed = 0
        if minutes > 0 and elapsed > minutes * 60:
            sess.clear()
            return False
    sess["last_seen"] = now_dt.isoformat(timespec="seconds")
    return True


def ensure_csrf(sess) -> str:
    token = sess.get("csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        sess["csrf"] = token
    return token


def register(app, ctx: Dict[str, Callable]) -> None:
    current_user = ctx["current_user"]
    login_required = ctx["login_required"]
    staff_required = ctx["staff_required"]

    @app.before_request
    def csrf_guard():
        if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
            return None
        if request.path in CSRF_EXEMPT or not request.headers.get("Origin"):
            return None
        if not session.get("user"):
            return None
        expected = session.get("csrf") or ""
        token = request.headers.get("X-CSRF-Token") or ""
        if not token:
            payload = request.get_json(silent=True) or {}
            token = str(payload.get("csrf_token", ""))
        if not expected or not hmac.compare_digest(token, expected):
            return (
                jsonify(
                    {
                        "error": (
                            "Your page token expired. Reload the page and retry — "
                            "the action was not applied."
                        )
                    }
                ),
                403,
            )
        return None

    # -- pages ------------------------------------------------------------

    @app.route("/forgot")
    def forgot_page():
        return render_template("forgot.html", title="Forgot password")

    @app.route("/reset")
    def reset_page():
        token = request.args.get("token", "")
        user = token_user(token, "password-reset")
        return render_template(
            "reset.html", title="Choose a new password", token=token, valid_user=user
        )

    @app.route("/verify-email")
    def verify_email_page():
        return render_template(
            "verify_email.html", title="Verify your email", token=request.args.get("token", "")
        )

    @app.route("/api/csrf")
    @login_required
    def api_csrf():
        return jsonify({"ok": True, "csrf_token": ensure_csrf(session)})

    # -- password reset ---------------------------------------------------

    @app.route("/auth/forgot", methods=["POST"])
    def auth_forgot():
        payload = request.get_json(silent=True) or request.form
        email = str(payload.get("email", "")).strip().lower()
        user = db.get_user_by_email(email) if email else None
        demo_token = ""
        if user is not None:
            demo_token = issue_token(user["id"], "password-reset", minutes=30)
            db.append_audit(
                actor=email, action="PASSWORD_RESET_REQUESTED", reference=email, detail="token issued"
            )
        body = {
            "ok": True,
            "message": "If that address has an account, a reset link has been prepared.",
        }
        # The demo has no mail server. The token is returned only when the
        # operator opts in, so a real deployment never leaks it.
        if demo_token and os.environ.get("GUIDANCE_DEMO_TOKENS") == "1":
            body["demo_token"] = demo_token
            body["reset_url"] = f"/reset?token={demo_token}"
        return jsonify(body), 202

    @app.route("/auth/reset", methods=["POST"])
    def auth_reset():
        payload = request.get_json(silent=True) or request.form
        token = str(payload.get("token", "")).strip()
        password = str(payload.get("password", ""))
        confirm = str(payload.get("confirm_password", password))
        if password != confirm:
            return jsonify({"error": "The two passwords do not match."}), 400
        problem = _password_problem(password)
        if problem:
            return jsonify({"error": problem}), 400
        user_id = consume_token(token, "password-reset")
        if user_id is None:
            return jsonify({"error": "That reset link is invalid or has expired. Request a new one."}), 400
        user = db.get_user_by_id(user_id)
        if user is None:
            return jsonify({"error": "That account no longer exists."}), 404
        with db.connection() as conn:
            conn.execute(
                "UPDATE users SET password_hash = ?, session_epoch = COALESCE(session_epoch, 0) + 1 "
                "WHERE id = ?",
                (db.hash_password(password), user_id),
            )
        db.append_audit(actor=user["email"], action="PASSWORD_RESET", reference=user["email"], detail="completed")
        clear_failures(user["email"], request.remote_addr or "")
        return jsonify({"ok": True, "message": "Password changed. You can sign in now.", "redirect": "/login"})

    @app.route("/auth/change-password", methods=["POST"])
    @login_required
    def auth_change_password():
        user = current_user()
        assert user is not None
        payload = request.get_json(silent=True) or {}
        current = str(payload.get("current_password", ""))
        new = str(payload.get("new_password", ""))
        fresh = db.get_user_by_id(user["id"])
        if fresh is None or not db.verify_password(current, fresh["password_hash"]):
            return jsonify({"error": "The current password is wrong."}), 401
        problem = _password_problem(new)
        if problem:
            return jsonify({"error": problem}), 400
        if db.verify_password(new, fresh["password_hash"]):
            return jsonify({"error": "Choose a password different from the current one."}), 400
        with db.connection() as conn:
            conn.execute(
                "UPDATE users SET password_hash = ?, session_epoch = COALESCE(session_epoch, 0) + 1 "
                "WHERE id = ?",
                (db.hash_password(new), user["id"]),
            )
        db.append_audit(actor=user["email"], action="PASSWORD_CHANGED", reference=user["email"], detail="self-service")
        return jsonify({"ok": True, "message": "Password updated."})

    # -- email verification ----------------------------------------------

    @app.route("/auth/verify-email", methods=["POST"])
    def auth_verify_email():
        payload = request.get_json(silent=True) or request.form
        user_id = consume_token(str(payload.get("token", "")).strip(), "email-verify")
        if user_id is None:
            return jsonify({"error": "That verification link is invalid or has expired."}), 400
        with db.connection() as conn:
            conn.execute("UPDATE users SET email_verified = 1 WHERE id = ?", (user_id,))
        user = db.get_user_by_id(user_id)
        db.append_audit(
            actor=(user or {}).get("email", ""), action="EMAIL_VERIFIED", reference="", detail="completed"
        )
        return jsonify({"ok": True, "message": "Email verified. Thank you."})

    @app.route("/auth/resend-verification", methods=["POST"])
    @login_required
    def auth_resend_verification():
        user = current_user()
        assert user is not None
        fresh = db.get_user_by_id(user["id"])
        if fresh is None:
            return jsonify({"error": "Account not found."}), 404
        if fresh.get("email_verified"):
            return jsonify({"ok": True, "message": "That email is already verified."})
        token = issue_token(user["id"], "email-verify", minutes=60 * 24)
        body = {"ok": True, "message": "A verification link has been prepared."}
        if os.environ.get("GUIDANCE_DEMO_TOKENS") == "1":
            body["demo_token"] = token
            body["verify_url"] = f"/verify-email?token={token}"
        return jsonify(body), 202

    # -- two-factor -------------------------------------------------------

    @app.route("/api/auth/status")
    @login_required
    def api_auth_status():
        user = current_user()
        assert user is not None
        fresh = db.get_user_by_id(user["id"]) or {}
        return jsonify(
            {
                "ok": True,
                "email_verified": bool(fresh.get("email_verified")),
                "totp_enabled": bool(fresh.get("totp_enabled")),
                "idle_minutes": int(os.environ.get("GUIDANCE_IDLE_MINUTES", "60")),
            }
        )

    @app.route("/api/2fa/setup", methods=["POST"])
    @login_required
    def api_2fa_setup():
        user = current_user()
        assert user is not None
        fresh = db.get_user_by_id(user["id"]) or {}
        if fresh.get("totp_enabled"):
            return jsonify({
                "error": (
                    "Two-factor is already on. Disable it with a current code before setting it up again."
                )
            }), 409
        payload = request.get_json(silent=True) or {}
        password = str(payload.get("current_password", ""))
        if not password or not db.verify_password(password, fresh.get("password_hash", "")):
            return jsonify({
                "error": "Confirm your current password before setting up two-factor."
            }), 401
        secret = new_totp_secret()
        with db.connection() as conn:
            conn.execute(
                "UPDATE users SET totp_secret = ?, totp_enabled = 0 WHERE id = ?", (secret, user["id"])
            )
        return jsonify(
            {
                "ok": True,
                "secret": secret,
                "otpauth": f"otpauth://totp/Guidance:{user['email']}?secret={secret}&issuer=Guidance",
                "message": "Add the secret to an authenticator, then confirm a code to enable it.",
            }
        )

    @app.route("/api/2fa/enable", methods=["POST"])
    @login_required
    def api_2fa_enable():
        user = current_user()
        assert user is not None
        payload = request.get_json(silent=True) or {}
        fresh = db.get_user_by_id(user["id"]) or {}
        if not verify_totp(fresh.get("totp_secret", ""), str(payload.get("code", ""))):
            return jsonify({"error": "That authenticator code is not valid. Try the next one."}), 400
        with db.connection() as conn:
            conn.execute("UPDATE users SET totp_enabled = 1 WHERE id = ?", (user["id"],))
        db.append_audit(actor=user["email"], action="2FA_ENABLED", reference=user["email"], detail="totp")
        return jsonify({"ok": True, "totp_enabled": True})

    @app.route("/api/2fa/disable", methods=["POST"])
    @login_required
    def api_2fa_disable():
        user = current_user()
        assert user is not None
        payload = request.get_json(silent=True) or {}
        fresh = db.get_user_by_id(user["id"]) or {}
        if not verify_totp(fresh.get("totp_secret", ""), str(payload.get("code", ""))):
            return jsonify({"error": "Confirm with a current authenticator code."}), 400
        with db.connection() as conn:
            conn.execute(
                "UPDATE users SET totp_enabled = 0, totp_secret = '' WHERE id = ?", (user["id"],)
            )
        db.append_audit(actor=user["email"], action="2FA_DISABLED", reference=user["email"], detail="totp")
        return jsonify({"ok": True, "totp_enabled": False})

    # -- admin reset link -------------------------------------------------

    @app.route("/api/admin/users/<int:user_id>/reset-link", methods=["POST"])
    @staff_required
    def api_admin_reset_link(user_id: int):
        actor = current_user()
        assert actor is not None
        if actor["role"] != "admin":
            return jsonify({"error": "Only an administrator can mint a reset link."}), 403
        target = db.get_user_by_id(user_id)
        if target is None:
            return jsonify({"error": "Account not found."}), 404
        token = issue_token(user_id, "password-reset", minutes=30)
        db.append_audit(
            actor=actor["email"], action="PASSWORD_RESET_LINK", reference=target["email"], detail="admin issued"
        )
        return jsonify(
            {
                "ok": True,
                "token": token,
                "reset_url": f"/reset?token={token}",
                "expires_in_minutes": 30,
            }
        )


def _password_problem(password: str) -> str:
    if len(password) < 8:
        return "Use at least 8 characters."
    if not any(ch.isalpha() for ch in password):
        return "Add at least one letter."
    if not any(ch.isdigit() for ch in password):
        return "Add at least one number."
    return ""
