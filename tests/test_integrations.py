#!/usr/bin/env python3
"""Tests for API keys, the v1 API, and signed webhooks.

    python tests/test_integrations.py
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_TMP = tempfile.mkdtemp(prefix="guidance-integration-test-")
os.environ["GUIDANCE_DB"] = os.path.join(_TMP, "test.db")
os.environ.setdefault("FLASK_SECRET_KEY", "integration-secret")
os.environ["GUIDANCE_SIGNUP_LIMIT"] = "1000"

import app as app_module  # noqa: E402
import database as db  # noqa: E402
import integrations  # noqa: E402


def _tag() -> str:
    return uuid.uuid4().hex[:8]


class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_module.app.config.update(TESTING=True)
        cls.admin = db.create_user(
            full_name="Integration Admin",
            email="integration.admin@test.local",
            password="pass1234",
            role="admin",
        )
        cls.counselor = db.create_user(
            full_name="Integration Counselor",
            email="integration.counselor@test.local",
            password="pass1234",
            role="counselor",
        )
        cls.student = db.create_user(
            full_name="Integration Student",
            email="integration.student@test.local",
            password="pass1234",
            role="student",
            student_id="2026-7001",
        )

    def client(self, email: str) -> "app_module.app.test_client":
        client = app_module.app.test_client()
        payload = {"email": email, "password": "pass1234"}
        if "counselor" in email or "admin" in email:
            payload["access_code"] = app_module.STAFF_ACCESS_CODE
        response = client.post("/auth/login", json=payload)
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        return client

    def make_key(self, scopes):
        admin = self.client("integration.admin@test.local")
        response = admin.post(
            "/api/admin/api-keys", json={"name": "Test " + _tag(), "scopes": scopes}
        )
        self.assertEqual(response.status_code, 201, response.get_data(as_text=True))
        return response.get_json()["key"]

    def submit(self) -> dict:
        student = self.client("integration.student@test.local")
        response = student.post(
            "/api/requests",
            json={
                "service_type": "Good Moral Certificate",
                "concern": "Integration test " + _tag(),
                "days_to_deadline": 7,
            },
        )
        self.assertEqual(response.status_code, 201, response.get_data(as_text=True))
        return response.get_json()["record"]

    # -- keys and v1 API --------------------------------------------------

    def test_key_is_shown_once_and_listed_by_prefix(self):
        raw = self.make_key(["read:requests"])
        self.assertTrue(raw.startswith("gk_"))
        admin = self.client("integration.admin@test.local")
        listed = admin.get("/api/admin/api-keys").get_json()["items"]
        self.assertTrue(any(item["prefix"] == raw[:12] for item in listed))
        self.assertNotIn(raw, json.dumps(listed))

    def test_v1_read_requires_a_valid_key(self):
        anon = app_module.app.test_client()
        self.assertEqual(anon.get("/api/v1/requests").status_code, 401)
        raw = self.make_key(["read:requests"])
        ok = anon.get("/api/v1/requests", headers={"X-API-Key": raw})
        self.assertEqual(ok.status_code, 200, ok.get_data(as_text=True))
        self.assertIn("items", ok.get_json())

    def test_revoked_key_stops_working(self):
        admin = self.client("integration.admin@test.local")
        created = admin.post(
            "/api/admin/api-keys", json={"name": "Revoke " + _tag(), "scopes": ["read:requests"]}
        ).get_json()
        anon = app_module.app.test_client()
        self.assertEqual(anon.get("/api/v1/requests", headers={"X-API-Key": created["key"]}).status_code, 200)
        self.assertEqual(admin.post(f"/api/admin/api-keys/{created['id']}/revoke").status_code, 200)
        self.assertEqual(anon.get("/api/v1/requests", headers={"X-API-Key": created["key"]}).status_code, 401)

    def test_scope_is_enforced(self):
        record = self.submit()
        raw = self.make_key(["read:requests"])
        anon = app_module.app.test_client()
        denied = anon.post(
            f"/api/v1/requests/{record['reference']}/status",
            json={"status": "In Review"},
            headers={"X-API-Key": raw},
        )
        self.assertEqual(denied.status_code, 403)
        self.assertIn("write:status", denied.get_json()["error"])

    def test_write_scope_changes_status(self):
        record = self.submit()
        raw = self.make_key(["write:status", "read:requests"])
        anon = app_module.app.test_client()
        changed = anon.post(
            f"/api/v1/requests/{record['reference']}/status",
            json={"status": "In Review"},
            headers={"X-API-Key": raw},
        )
        self.assertEqual(changed.status_code, 200, changed.get_data(as_text=True))
        self.assertEqual(changed.get_json()["record"]["status"], "In Review")
        self.assertEqual(db.get_request(record["reference"])["status"], "In Review")

    def test_missing_reference_and_bad_status(self):
        raw = self.make_key(["write:status"])
        anon = app_module.app.test_client()
        self.assertEqual(
            anon.post(
                "/api/v1/requests/GR-0000-0000/status",
                json={"status": "In Review"},
                headers={"X-API-Key": raw},
            ).status_code,
            404,
        )
        record = self.submit()
        self.assertEqual(
            anon.post(
                f"/api/v1/requests/{record['reference']}/status",
                json={"status": "Teleported"},
                headers={"X-API-Key": raw},
            ).status_code,
            400,
        )

    def test_documents_scope(self):
        raw = self.make_key(["read:documents"])
        anon = app_module.app.test_client()
        response = anon.get("/api/v1/documents", headers={"X-API-Key": raw})
        self.assertEqual(response.status_code, 200)
        self.assertIn("items", response.get_json())
        self.assertEqual(
            anon.get("/api/v1/requests", headers={"X-API-Key": raw}).status_code, 403
        )

    def test_key_management_is_admin_only(self):
        counselor = self.client("integration.counselor@test.local")
        self.assertEqual(counselor.get("/api/admin/api-keys").status_code, 403)
        self.assertEqual(
            counselor.post("/api/admin/api-keys", json={"name": "nope", "scopes": ["read:requests"]}).status_code,
            403,
        )

    # -- webhooks ---------------------------------------------------------

    def test_webhook_receives_a_request_created_event(self):
        admin = self.client("integration.admin@test.local")
        hook = admin.post(
            "/api/admin/webhooks",
            json={"url": "https://example.invalid/hook", "events": ["request.created"]},
        )
        self.assertEqual(hook.status_code, 201, hook.get_data(as_text=True))
        self.assertIn("secret", hook.get_json())
        record = self.submit()

        with db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM webhook_deliveries WHERE reference = ?", (record["reference"],)
            ).fetchall()
        self.assertTrue(rows)
        self.assertEqual(rows[0]["event"], "request.created")
        self.assertEqual(rows[0]["status"], "queued")

    def test_webhook_delivery_dry_run_and_signature(self):
        admin = self.client("integration.admin@test.local")
        hook = admin.post(
            "/api/admin/webhooks",
            json={"url": "https://example.invalid/hook", "events": ["*"]},
        ).get_json()
        admin.post(f"/api/admin/webhooks/{hook['id']}/test")
        os.environ["GUIDANCE_WEBHOOK_DRY_RUN"] = "1"
        try:
            result = admin.post("/api/admin/webhook-deliveries/flush")
            self.assertEqual(result.status_code, 200)
            self.assertGreaterEqual(result.get_json()["sent"], 0)

            body = b'{"event":"test"}'
            signature = integrations.sign(hook["secret"], body)
            expected = "sha256=" + hmac.new(hook["secret"].encode(), body, hashlib.sha256).hexdigest()
            self.assertEqual(signature, expected)

            logged = admin.get("/api/admin/webhook-deliveries").get_json()["items"]
            self.assertTrue(logged)
        finally:
            os.environ.pop("GUIDANCE_WEBHOOK_DRY_RUN", None)

    def test_webhook_rejects_private_and_link_local_targets(self):
        admin = self.client("integration.admin@test.local")
        for url in (
            "http://127.0.0.1/hook",
            "http://localhost/hook",
            "http://169.254.169.254/latest/meta-data",
            "http://10.0.0.5/hook",
            "http://[::1]/hook",
        ):
            response = admin.post(
                "/api/admin/webhooks", json={"url": url, "events": ["request.created"]}
            )
            self.assertEqual(response.status_code, 400, url)
        public = admin.post(
            "/api/admin/webhooks",
            json={"url": "https://example.invalid/hook", "events": ["request.created"]},
        )
        self.assertEqual(public.status_code, 201, public.get_data(as_text=True))

    def test_webhook_test_endpoint_and_validation(self):
        admin = self.client("integration.admin@test.local")
        bad = admin.post(
            "/api/admin/webhooks", json={"url": "ftp://nope", "events": ["request.created"]}
        )
        self.assertEqual(bad.status_code, 400)
        hook = admin.post(
            "/api/admin/webhooks",
            json={"url": "https://example.invalid/hook", "events": ["request.status_changed"]},
        ).get_json()
        tested = admin.post(f"/api/admin/webhooks/{hook['id']}/test")
        self.assertEqual(tested.status_code, 201)
        self.assertEqual(
            admin.post("/api/admin/webhooks/9999/test").status_code, 404
        )

    def test_webhook_management_is_admin_only(self):
        counselor = self.client("integration.counselor@test.local")
        self.assertEqual(counselor.get("/api/admin/webhooks").status_code, 403)
        self.assertEqual(counselor.post("/api/admin/webhook-deliveries/flush").status_code, 403)


if __name__ == "__main__":
    unittest.main(verbosity=2)
