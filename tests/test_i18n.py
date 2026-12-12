#!/usr/bin/env python3
"""Tests for the bilingual labels and office settings.

    python tests/test_i18n.py
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_TMP = tempfile.mkdtemp(prefix="guidance-i18n-test-")
os.environ["GUIDANCE_DB"] = os.path.join(_TMP, "test.db")
os.environ.setdefault("FLASK_SECRET_KEY", "i18n-secret")
os.environ["GUIDANCE_SIGNUP_LIMIT"] = "1000"

import app as app_module  # noqa: E402
import database as db  # noqa: E402


def _tag() -> str:
    return uuid.uuid4().hex[:8]


class I18nTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_module.app.config.update(TESTING=True)
        cls.student = db.create_user(
            full_name="Wika Student",
            email="wika.student@test.local",
            password="pass1234",
            role="student",
            student_id="2026-8001",
        )
        cls.counselor = db.create_user(
            full_name="Wika Counselor",
            email="wika.counselor@test.local",
            password="pass1234",
            role="counselor",
        )
        cls.admin = db.create_user(
            full_name="Wika Admin",
            email="wika.admin@test.local",
            password="pass1234",
            role="admin",
        )

    def client(self, email: str) -> "app_module.app.test_client":
        client = app_module.app.test_client()
        payload = {"email": email, "password": "pass1234"}
        if "counselor" in email or "admin" in email:
            payload["access_code"] = app_module.STAFF_ACCESS_CODE
        response = client.post("/auth/login", json=payload)
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        return client

    def test_default_language_is_english(self):
        student = self.client("wika.student@test.local")
        payload = student.get("/api/i18n").get_json()
        self.assertEqual(payload["language"], "en")
        self.assertEqual(payload["strings"]["overview"], "Overview")
        self.assertIn("fil", payload["languages"])

    def test_language_switch_changes_the_dictionary(self):
        student = self.client("wika.student@test.local")
        changed = student.post("/api/profile/language", json={"language": "fil"})
        self.assertEqual(changed.status_code, 200, changed.get_data(as_text=True))
        payload = student.get("/api/i18n").get_json()
        self.assertEqual(payload["language"], "fil")
        self.assertEqual(payload["strings"]["overview"], "Pangkalahatan")
        self.assertEqual(payload["strings"]["queue"], "Pila")
        student.post("/api/profile/language", json={"language": "en"})

    def test_invalid_language_is_refused(self):
        student = self.client("wika.student@test.local")
        self.assertEqual(
            student.post("/api/profile/language", json={"language": "klingon"}).status_code, 400
        )

    def test_public_settings_reads_branding(self):
        anon = app_module.app.test_client()
        payload = anon.get("/api/settings/public").get_json()
        self.assertIn("brand_name", payload)
        self.assertIn("office_hours", payload)

    def test_admin_can_change_branding_and_fees(self):
        admin = self.client("wika.admin@test.local")
        current = admin.get("/api/admin/settings").get_json()
        self.assertIn("brand_name", current)

        changed = admin.put(
            "/api/admin/settings",
            json={
                "brand_name": "CMDI Guidance",
                "office_hours": "Monday to Saturday, 7:00 AM to 6:00 PM",
                "support_email": "help@cmdi.edu",
                "sla_hours": 24,
                "fees": {"Good Moral Certificate": 75},
            },
        )
        self.assertEqual(changed.status_code, 200, changed.get_data(as_text=True))
        after = admin.get("/api/admin/settings").get_json()
        self.assertEqual(after["brand_name"], "CMDI Guidance")
        self.assertEqual(after["sla_hours"], "24")

        fees = admin.get("/api/fees").get_json()["items"]
        good_moral = next(item for item in fees if item["service_type"] == "Good Moral Certificate")
        self.assertEqual(good_moral["amount"], 75)

        page = admin.get("/").get_data(as_text=True)
        self.assertIn("CMDI Guidance", page)

    def test_settings_validation(self):
        admin = self.client("wika.admin@test.local")
        bad_email = admin.put("/api/admin/settings", json={"support_email": "not-an-email"})
        self.assertEqual(bad_email.status_code, 400)
        self.assertIn("support_email", bad_email.get_json()["fields"])
        bad_sla = admin.put("/api/admin/settings", json={"sla_hours": 999})
        self.assertEqual(bad_sla.status_code, 400)
        bad_fee = admin.put(
            "/api/admin/settings",
            json={"fees": {"Good Moral Certificate": -5}},
        )
        self.assertEqual(bad_fee.status_code, 400)

    def test_blank_fees_do_not_block_other_settings(self):
        admin = self.client("wika.admin@test.local")
        saved = admin.put(
            "/api/admin/settings",
            json={
                "brand_name": "Blank Fee School",
                "office_hours": "Monday to Friday, 8:00 AM to 5:00 PM",
                "support_email": "help@blank.edu",
                "sla_hours": 48,
                "fees": {
                    "Good Moral Certificate": "",
                    "Certificate of Enrollment": "",
                    "Certificate of Grades": "",
                },
            },
        )
        self.assertEqual(saved.status_code, 200, saved.get_data(as_text=True))
        fees = admin.get("/api/fees").get_json()["items"]
        good_moral = next(item for item in fees if item["service_type"] == "Good Moral Certificate")
        self.assertEqual(good_moral["amount"], 50)

    def test_settings_are_admin_only(self):
        counselor = self.client("wika.counselor@test.local")
        self.assertEqual(counselor.get("/api/admin/settings").status_code, 403)
        self.assertEqual(
            counselor.put("/api/admin/settings", json={"brand_name": "Nope"}).status_code, 403
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
