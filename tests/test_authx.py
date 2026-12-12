#!/usr/bin/env python3
"""Tests for reset, verification, 2FA, lockout, CSRF, and idle sessions.

    python tests/test_authx.py
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
import uuid
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_TMP = tempfile.mkdtemp(prefix="guidance-auth-test-")
os.environ["GUIDANCE_DB"] = os.path.join(_TMP, "test.db")
os.environ.setdefault("FLASK_SECRET_KEY", "auth-secret")
os.environ["GUIDANCE_SIGNUP_LIMIT"] = "1000"

import app as app_module  # noqa: E402
import authx  # noqa: E402
import database as db  # noqa: E402


def _tag() -> str:
    return uuid.uuid4().hex[:8]


class AuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_module.app.config.update(TESTING=True)
        cls.student = db.create_user(
            full_name="Auth Student",
            email="auth.student@test.local",
            password="pass1234",
            role="student",
            student_id="2026-3001",
        )
        cls.counselor = db.create_user(
            full_name="Auth Counselor",
            email="auth.counselor@test.local",
            password="pass1234",
            role="counselor",
        )
        cls.admin = db.create_user(
            full_name="Auth Admin",
            email="auth.admin@test.local",
            password="pass1234",
            role="admin",
        )

    def login(self, email, password="pass1234", code="", totp="", client=None):
        client = client or app_module.app.test_client()
        payload = {"email": email, "password": password}
        if code or "counselor" in email or "admin" in email:
            payload["access_code"] = code or app_module.STAFF_ACCESS_CODE
        if totp:
            payload["totp_code"] = totp
        return client, client.post("/auth/login", json=payload)

    def fresh_user(self, role="student") -> dict:
        email = f"auth.{role}.{_tag()}@test.local"
        return db.create_user(
            full_name="Temp " + role,
            email=email,
            password="pass1234",
            role=role,
        )

    # -- password reset ---------------------------------------------------

    def test_forgot_is_generic_for_unknown_and_known(self):
        anon = app_module.app.test_client()
        unknown = anon.post("/auth/forgot", json={"email": "nobody@test.local"})
        self.assertEqual(unknown.status_code, 202)
        self.assertNotIn("demo_token", unknown.get_json())

        os.environ["GUIDANCE_DEMO_TOKENS"] = "1"
        try:
            known = anon.post("/auth/forgot", json={"email": "auth.student@test.local"})
            self.assertEqual(known.status_code, 202)
            self.assertIn("demo_token", known.get_json())
        finally:
            os.environ.pop("GUIDANCE_DEMO_TOKENS", None)

    def test_reset_token_is_one_time_and_stored_hashed(self):
        user = self.fresh_user()
        token = authx.issue_token(user["id"], "password-reset", minutes=30)
        with db.connection() as conn:
            row = conn.execute("SELECT token_hash FROM auth_tokens ORDER BY id DESC LIMIT 1").fetchone()
        self.assertNotEqual(row["token_hash"], token)

        anon = app_module.app.test_client()
        changed = anon.post(
            "/auth/reset",
            json={"token": token, "password": "newpass123", "confirm_password": "newpass123"},
        )
        self.assertEqual(changed.status_code, 200, changed.get_data(as_text=True))

        reused = anon.post(
            "/auth/reset",
            json={"token": token, "password": "another123", "confirm_password": "another123"},
        )
        self.assertEqual(reused.status_code, 400)

        old = anon.post("/auth/login", json={"email": user["email"], "password": "pass1234"})
        self.assertEqual(old.status_code, 401)
        new = anon.post("/auth/login", json={"email": user["email"], "password": "newpass123"})
        self.assertEqual(new.status_code, 200, new.get_data(as_text=True))

    def test_reset_ends_existing_sessions(self):
        user = self.fresh_user()
        client, _ = self.login(user["email"])
        self.assertEqual(client.get("/api/state").status_code, 200)
        token = authx.issue_token(user["id"], "password-reset", minutes=30)
        anon = app_module.app.test_client()
        self.assertEqual(
            anon.post(
                "/auth/reset",
                json={"token": token, "password": "newpass123", "confirm_password": "newpass123"},
            ).status_code,
            200,
        )
        self.assertEqual(client.get("/api/state").status_code, 401)
        fresh, login = self.login(user["email"], "newpass123")
        self.assertEqual(login.status_code, 200)

    def test_reset_rejects_weak_and_mismatched_passwords(self):
        user = self.fresh_user()
        token = authx.issue_token(user["id"], "password-reset", minutes=30)
        anon = app_module.app.test_client()
        self.assertEqual(
            anon.post("/auth/reset", json={"token": token, "password": "short", "confirm_password": "short"}).status_code,
            400,
        )
        self.assertEqual(
            anon.post(
                "/auth/reset",
                json={"token": token, "password": "newpass123", "confirm_password": "different123"},
            ).status_code,
            400,
        )

    def test_expired_reset_token_is_refused(self):
        user = self.fresh_user()
        token = authx.issue_token(user["id"], "password-reset", minutes=30)
        past = (datetime.now() - timedelta(minutes=2)).strftime("%Y-%m-%d %H:%M:%S")
        with db.connection() as conn:
            conn.execute("UPDATE auth_tokens SET expires_at = ? WHERE kind = 'password-reset'", (past,))
        anon = app_module.app.test_client()
        response = anon.post(
            "/auth/reset", json={"token": token, "password": "newpass123", "confirm_password": "newpass123"}
        )
        self.assertEqual(response.status_code, 400)

    def test_admin_can_mint_a_reset_link(self):
        user = self.fresh_user()
        _, denied = self.login(user["email"])  # student cannot mint
        self.assertEqual(
            denied.status_code, 200
        )  # login works, but the endpoint below must still refuse
        student_client, _ = self.login(user["email"])
        self.assertEqual(student_client.post(f"/api/admin/users/{user['id']}/reset-link").status_code, 403)

        admin_client, response = self.login("auth.admin@test.local")
        self.assertEqual(response.status_code, 200)
        minted = admin_client.post(f"/api/admin/users/{user['id']}/reset-link")
        self.assertEqual(minted.status_code, 200, minted.get_data(as_text=True))
        token = minted.get_json()["token"]

        anon = app_module.app.test_client()
        reset = anon.post(
            "/auth/reset", json={"token": token, "password": "minted123", "confirm_password": "minted123"}
        )
        self.assertEqual(reset.status_code, 200, reset.get_data(as_text=True))

    # -- email verification ----------------------------------------------

    def test_signup_issues_a_verification_token(self):
        payload = {
            "full_name": "Verify Me",
            "email": f"verify.{_tag()}@test.local",
            "student_id": "2026-4" + str(uuid.uuid4().int)[:3].zfill(3),
            "program": "BSIS",
            "year_level": "1st Year",
            "password": "pass1234",
            "confirm_password": "pass1234",
        }
        anon = app_module.app.test_client()
        response = anon.post("/auth/signup", json=payload)
        self.assertEqual(response.status_code, 201, response.get_data(as_text=True))
        token = response.get_json()["verify_token"]

        status = anon.get("/api/auth/status").get_json()
        self.assertFalse(status["email_verified"])

        verified = anon.post("/auth/verify-email", json={"token": token})
        self.assertEqual(verified.status_code, 200, verified.get_data(as_text=True))
        self.assertTrue(anon.get("/api/auth/status").get_json()["email_verified"])
        self.assertEqual(anon.post("/auth/verify-email", json={"token": token}).status_code, 400)

    def test_resend_verification_refuses_verified_accounts(self):
        client, _ = self.login("auth.student@test.local")
        response = client.post("/auth/resend-verification")
        self.assertEqual(response.status_code, 200)
        self.assertIn("already verified", response.get_json()["message"])

    # -- password change --------------------------------------------------

    def test_change_password_requires_the_current_one(self):
        user = self.fresh_user()
        client, _ = self.login(user["email"])
        wrong = client.post(
            "/auth/change-password", json={"current_password": "nope1234", "new_password": "changed123"}
        )
        self.assertEqual(wrong.status_code, 401)
        weak = client.post(
            "/auth/change-password", json={"current_password": "pass1234", "new_password": "short"}
        )
        self.assertEqual(weak.status_code, 400)
        ok = client.post(
            "/auth/change-password", json={"current_password": "pass1234", "new_password": "changed123"}
        )
        self.assertEqual(ok.status_code, 200, ok.get_data(as_text=True))

    # -- two-factor -------------------------------------------------------

    def test_totp_setup_enable_login_and_disable(self):
        user = self.fresh_user("counselor")
        client, _ = self.login(user["email"])
        no_password = client.post("/api/2fa/setup")
        self.assertEqual(no_password.status_code, 401)
        setup = client.post("/api/2fa/setup", json={"current_password": "pass1234"})
        self.assertEqual(setup.status_code, 200, setup.get_data(as_text=True))
        secret = setup.get_json()["secret"]

        wrong = client.post("/api/2fa/enable", json={"code": "000000"})
        self.assertEqual(wrong.status_code, 400)
        enabled = client.post("/api/2fa/enable", json={"code": authx.totp_code(secret)})
        self.assertEqual(enabled.status_code, 200, enabled.get_data(as_text=True))
        again = client.post("/api/2fa/setup", json={"current_password": "pass1234"})
        self.assertEqual(again.status_code, 409)

        anon = app_module.app.test_client()
        no_code = anon.post(
            "/auth/login",
            json={
                "email": user["email"],
                "password": "pass1234",
                "access_code": app_module.STAFF_ACCESS_CODE,
            },
        )
        self.assertEqual(no_code.status_code, 401)
        self.assertTrue(no_code.get_json()["requires_totp"])

        with_code = anon.post(
            "/auth/login",
            json={
                "email": user["email"],
                "password": "pass1234",
                "access_code": app_module.STAFF_ACCESS_CODE,
                "totp_code": authx.totp_code(secret),
            },
        )
        self.assertEqual(with_code.status_code, 200, with_code.get_data(as_text=True))

        disabled = anon.post("/api/2fa/disable", json={"code": authx.totp_code(secret)})
        self.assertEqual(disabled.status_code, 200, disabled.get_data(as_text=True))
        plain = app_module.app.test_client().post(
            "/auth/login",
            json={
                "email": user["email"],
                "password": "pass1234",
                "access_code": app_module.STAFF_ACCESS_CODE,
            },
        )
        self.assertEqual(plain.status_code, 200)

    # -- lockout ----------------------------------------------------------

    def test_login_locks_after_repeated_failures(self):
        user = self.fresh_user()
        os.environ["GUIDANCE_LOGIN_MAX"] = "3"
        os.environ["GUIDANCE_LOCK_MINUTES"] = "15"
        try:
            anon = app_module.app.test_client()
            for _ in range(3):
                attempt = anon.post(
                    "/auth/login", json={"email": user["email"], "password": "wrong123"}
                )
                self.assertIn(attempt.status_code, (401, 423))
            locked = anon.post(
                "/auth/login", json={"email": user["email"], "password": "pass1234"}
            )
            self.assertEqual(locked.status_code, 423)
            self.assertIn("retry_after", locked.get_json())

            with db.connection() as conn:
                conn.execute(
                    "DELETE FROM login_failures WHERE email = ?", (user["email"].lower(),)
                )
            cleared = anon.post(
                "/auth/login", json={"email": user["email"], "password": "pass1234"}
            )
            self.assertEqual(cleared.status_code, 200, cleared.get_data(as_text=True))
        finally:
            os.environ.pop("GUIDANCE_LOGIN_MAX", None)
            os.environ.pop("GUIDANCE_LOCK_MINUTES", None)

    # -- CSRF and idle ----------------------------------------------------

    def test_csrf_blocks_browser_posts_without_the_token(self):
        client, _ = self.login("auth.student@test.local")
        token = client.get("/api/csrf").get_json()["csrf_token"]

        payload = {"service_type": "Good Moral Certificate", "concern": "CSRF check " + _tag()}
        blocked = client.post("/api/requests", json=payload, headers={"Origin": "http://localhost"})
        self.assertEqual(blocked.status_code, 403)
        self.assertIn("Reload", blocked.get_json()["error"])

        allowed = client.post(
            "/api/requests",
            json=payload,
            headers={"Origin": "http://localhost", "X-CSRF-Token": token},
        )
        self.assertEqual(allowed.status_code, 201, allowed.get_data(as_text=True))

    def test_idle_session_is_cleared(self):
        client, _ = self.login("auth.student@test.local")
        old = (datetime.now() - timedelta(hours=3)).isoformat(timespec="seconds")
        with client.session_transaction() as sess:
            sess["last_seen"] = old
        self.assertEqual(client.get("/api/state").status_code, 401)

    def test_2fa_endpoints_need_a_session(self):
        anon = app_module.app.test_client()
        self.assertEqual(anon.post("/api/2fa/setup").status_code, 401)
        self.assertEqual(anon.get("/api/auth/status").status_code, 401)


if __name__ == "__main__":
    unittest.main(verbosity=2)
