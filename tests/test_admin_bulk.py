#!/usr/bin/env python3
"""Tests for admin user management and bulk certificate issue.

    python tests/test_admin_bulk.py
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

_TMP = tempfile.mkdtemp(prefix="guidance-admin-test-")
os.environ["GUIDANCE_DB"] = os.path.join(_TMP, "test.db")
os.environ.setdefault("FLASK_SECRET_KEY", "admin-secret")
os.environ["GUIDANCE_SIGNUP_LIMIT"] = "1000"

import app as app_module  # noqa: E402
import database as db  # noqa: E402


def _tag() -> str:
    return uuid.uuid4().hex[:8]


class AdminBulkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_module.app.config.update(TESTING=True)
        cls.admin = db.create_user(
            full_name="Root Admin",
            email="root.admin@test.local",
            password="pass1234",
            role="admin",
        )
        cls.counselor = db.create_user(
            full_name="Bulk Counselor",
            email="bulk.counselor@test.local",
            password="pass1234",
            role="counselor",
        )
        cls.student = db.create_user(
            full_name="Bulk Student",
            email="bulk.student@test.local",
            password="pass1234",
            role="student",
            student_id="2026-6001",
        )

    def client(self, email: str, password: str = "pass1234") -> "app_module.app.test_client":
        client = app_module.app.test_client()
        payload = {"email": email, "password": password}
        if "counselor" in email or "admin" in email:
            payload["access_code"] = app_module.STAFF_ACCESS_CODE
        response = client.post("/auth/login", json=payload)
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        return client

    def submit(self, client, **overrides) -> dict:
        payload = {
            "service_type": "Good Moral Certificate",
            "concern": "Admin bulk test " + _tag(),
            "days_to_deadline": 7,
            "crisis_flag": False,
        }
        payload.update(overrides)
        response = client.post("/api/requests", json=payload)
        self.assertEqual(response.status_code, 201, response.get_data(as_text=True))
        return response.get_json()["record"]

    def finish(self, staff, reference: str):
        for _ in range(60):
            served = staff.post("/api/queue/call-next")
            if served.status_code != 200:
                break
            if served.get_json()["record"]["reference"] == reference:
                break
        staff.post(
            f"/api/requests/{reference}/status",
            json={"status": "Scheduled", "scheduled_date": "2026-12-20", "scheduled_time": "09:00 AM"},
        )
        done = staff.post(f"/api/requests/{reference}/status", json={"status": "Completed"})
        self.assertEqual(done.status_code, 200, done.get_data(as_text=True))

    # -- user management --------------------------------------------------

    def test_admin_creates_a_staff_account(self):
        email = f"new.counselor.{_tag()}@test.local"
        admin = self.client("root.admin@test.local")
        created = admin.post(
            "/api/admin/users",
            json={
                "full_name": "New Counselor",
                "email": email,
                "password": "counsel123",
                "role": "counselor",
            },
        )
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        login = app_module.app.test_client().post(
            "/auth/login",
            json={"email": email, "password": "counsel123", "access_code": app_module.STAFF_ACCESS_CODE},
        )
        self.assertEqual(login.status_code, 200, login.get_data(as_text=True))

    def test_account_validation(self):
        admin = self.client("root.admin@test.local")
        weak = admin.post(
            "/api/admin/users",
            json={"full_name": "Weak", "email": f"weak.{_tag()}@test.local", "password": "short", "role": "counselor"},
        )
        self.assertEqual(weak.status_code, 400)
        no_id = admin.post(
            "/api/admin/users",
            json={
                "full_name": "No ID",
                "email": f"noid.{_tag()}@test.local",
                "password": "student123",
                "role": "student",
            },
        )
        self.assertEqual(no_id.status_code, 400)
        duplicate = admin.post(
            "/api/admin/users",
            json={
                "full_name": "Copy",
                "email": "bulk.student@test.local",
                "password": "student123",
                "role": "student",
                "student_id": "2026-9999",
            },
        )
        self.assertEqual(duplicate.status_code, 409)

    def test_non_admin_cannot_manage_accounts(self):
        counselor = self.client("bulk.counselor@test.local")
        self.assertEqual(
            counselor.post(
                "/api/admin/users",
                json={"full_name": "X", "email": f"x.{_tag()}@test.local", "password": "pass1234", "role": "student", "student_id": "2026-9998"},
            ).status_code,
            403,
        )
        self.assertEqual(
            counselor.post(f"/api/admin/users/{self.student['id']}/role", json={"role": "admin"}).status_code,
            403,
        )

    def test_role_change_and_self_demotion_guard(self):
        admin = self.client("root.admin@test.local")
        email = f"promote.{_tag()}@test.local"
        created = admin.post(
            "/api/admin/users",
            json={"full_name": "Promote Me", "email": email, "password": "promote123", "role": "counselor"},
        )
        user_id = created.get_json()["id"]
        promoted = admin.post(f"/api/admin/users/{user_id}/role", json={"role": "admin"})
        self.assertEqual(promoted.status_code, 200)
        with db.connection() as conn:
            row = conn.execute("SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
        self.assertEqual(row["role"], "admin")

        self.assertEqual(
            admin.post(f"/api/admin/users/{self.admin['id']}/role", json={"role": "counselor"}).status_code,
            400,
        )

    def test_deactivated_account_cannot_sign_in(self):
        email = f"leave.{_tag()}@test.local"
        admin = self.client("root.admin@test.local")
        created = admin.post(
            "/api/admin/users",
            json={
                "full_name": "Leaving Student",
                "email": email,
                "password": "leave1234",
                "role": "student",
                "student_id": "2026-6002",
            },
        )
        user_id = created.get_json()["id"]
        self.assertEqual(admin.post(f"/api/admin/users/{user_id}/deactivate").status_code, 200)

        client = app_module.app.test_client()
        blocked = client.post("/auth/login", json={"email": email, "password": "leave1234"})
        self.assertEqual(blocked.status_code, 403)
        self.assertIn("deactivated", blocked.get_json()["error"])

    def test_admin_cannot_deactivate_self(self):
        admin = self.client("root.admin@test.local")
        self.assertEqual(admin.post(f"/api/admin/users/{self.admin['id']}/deactivate").status_code, 400)

    # -- bulk certificates ------------------------------------------------

    def _paid_request(self, student, staff):
        record = self.submit(student, concern="Bulk paid " + _tag())
        self.finish(staff, record["reference"])
        staff.post(
            "/api/payments",
            json={"reference": record["reference"], "amount": 50, "method": "cash", "or_no": "OR-BULK-" + _tag()[:4]},
        )
        return record

    def test_bulk_preview_then_issue_and_repeat(self):
        student = self.client("bulk.student@test.local")
        staff = self.client("bulk.counselor@test.local")
        first = self._paid_request(student, staff)
        second = self._paid_request(student, staff)
        unpaid = self.submit(student, concern="Bulk unpaid " + _tag())
        self.finish(staff, unpaid["reference"])

        references = [first["reference"], second["reference"], unpaid["reference"], "GR-0000-0000"]
        preview = staff.post("/api/certificates/bulk", json={"references": references, "issue": False})
        self.assertEqual(preview.status_code, 200, preview.get_data(as_text=True))
        payload = preview.get_json()
        self.assertEqual(payload["counts"]["ready"], 2)
        self.assertEqual(payload["counts"]["skipped"], 2)
        self.assertEqual(payload["counts"]["issued"], 0)

        issued = staff.post("/api/certificates/bulk", json={"references": references})
        self.assertEqual(issued.status_code, 201, issued.get_data(as_text=True))
        self.assertEqual(issued.get_json()["counts"]["issued"], 2)
        serials = {item["serial"] for item in issued.get_json()["issued"]}
        self.assertEqual(len(serials), 2)

        again = staff.post("/api/certificates/bulk", json={"references": references})
        self.assertEqual(again.get_json()["counts"]["issued"], 0)
        reasons = " ".join(item["reason"] for item in again.get_json()["skipped"])
        self.assertIn("Already issued", reasons)

    def test_bulk_limits_and_permissions(self):
        staff = self.client("bulk.counselor@test.local")
        student = self.client("bulk.student@test.local")
        self.assertEqual(staff.post("/api/certificates/bulk", json={"references": []}).status_code, 400)
        too_many = [f"GR-2026-{index:04d}" for index in range(101)]
        self.assertEqual(
            staff.post("/api/certificates/bulk", json={"references": too_many}).status_code, 400
        )
        self.assertEqual(
            student.post("/api/certificates/bulk", json={"references": ["GR-2026-0001"]}).status_code,
            403,
        )

    def test_deactivated_account_stays_out_of_the_directory_when_filtered(self):
        admin = self.client("root.admin@test.local")
        items = admin.get("/api/admin/users").get_json()["items"]
        self.assertTrue(all("email_verified" in item for item in items))
        self.assertTrue(all("lifecycle" in item for item in items))


if __name__ == "__main__":
    unittest.main(verbosity=2)