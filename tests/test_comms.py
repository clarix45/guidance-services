#!/usr/bin/env python3
"""Tests for the delivery outbox, approvals, and the calendar.

    python tests/test_comms.py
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

_TMP = tempfile.mkdtemp(prefix="guidance-comms-test-")
os.environ["GUIDANCE_DB"] = os.path.join(_TMP, "test.db")
os.environ.setdefault("FLASK_SECRET_KEY", "comms-secret")
os.environ["GUIDANCE_SIGNUP_LIMIT"] = "1000"

import app as app_module  # noqa: E402
import comms  # noqa: E402
import database as db  # noqa: E402


def _tag() -> str:
    return uuid.uuid4().hex[:8]


class CommsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_module.app.config.update(TESTING=True)
        cls.student = db.create_user(
            full_name="Outbox Student",
            email="outbox.student@test.local",
            password="pass1234",
            role="student",
            student_id="2026-5001",
        )
        cls.student_b = db.create_user(
            full_name="SMS Student",
            email="outbox.sms@test.local",
            password="pass1234",
            role="student",
            student_id="2026-5002",
        )
        cls.counselor = db.create_user(
            full_name="Outbox Counselor",
            email="outbox.counselor@test.local",
            password="pass1234",
            role="counselor",
        )
        cls.admin = db.create_user(
            full_name="Outbox Admin",
            email="outbox.admin@test.local",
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

    def submit(self, client, **overrides) -> dict:
        payload = {
            "service_type": "Good Moral Certificate",
            "concern": "Comms test " + _tag(),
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

    # -- outbox -----------------------------------------------------------

    def test_request_creation_queues_an_email(self):
        student = self.client("outbox.student@test.local")
        record = self.submit(student, concern="Queued email " + _tag())
        admin = self.client("outbox.admin@test.local")
        items = admin.get("/api/outbox").get_json()["items"]
        mine = [item for item in items if item["reference"] == record["reference"]]
        self.assertTrue(mine)
        self.assertEqual(mine[0]["channel"], "email")
        self.assertEqual(mine[0]["status"], "queued")

    def test_sms_opt_in_queues_both_channels(self):
        student = self.client("outbox.sms@test.local")
        student.post("/api/profile", json={"phone": "+63 917 555 0000"})
        student.post("/api/profile/notifications", json={"notify_email": False, "notify_sms": True})
        record = self.submit(student, concern="SMS queue " + _tag())

        admin = self.client("outbox.admin@test.local")
        items = admin.get("/api/outbox").get_json()["items"]
        channels = {item["channel"] for item in items if item["reference"] == record["reference"]}
        self.assertEqual(channels, {"sms"})

    def test_flush_dry_run_marks_messages_sent(self):
        os.environ["GUIDANCE_OUTBOX_DRY_RUN"] = "1"
        try:
            admin = self.client("outbox.admin@test.local")
            result = admin.post("/api/outbox/flush")
            self.assertEqual(result.status_code, 200, result.get_data(as_text=True))
            self.assertGreaterEqual(result.get_json()["sent"], 1)
            sent = admin.get("/api/outbox?status=sent").get_json()
            self.assertGreaterEqual(sent["count"], 1)
        finally:
            os.environ.pop("GUIDANCE_OUTBOX_DRY_RUN", None)

    def test_outbox_is_admin_only(self):
        counselor = self.client("outbox.counselor@test.local")
        self.assertEqual(counselor.get("/api/outbox").status_code, 403)
        self.assertEqual(counselor.post("/api/outbox/flush").status_code, 403)
        self.assertEqual(counselor.post("/api/outbox/1/retry").status_code, 403)

    def test_retry_resets_a_failed_message(self):
        admin = self.client("outbox.admin@test.local")
        item_id = comms.enqueue(
            user_id=self.student["id"],
            reference="GR-2026-9999",
            channel="email",
            recipient="outbox.student@test.local",
            subject="Retry me",
            body="Retry body",
        )
        with db.connection() as conn:
            conn.execute(
                "UPDATE outbox SET status = 'failed', attempts = 3, last_error = 'provider down' WHERE id = ?",
                (item_id,),
            )
        retried = admin.post(f"/api/outbox/{item_id}/retry")
        self.assertEqual(retried.status_code, 200)
        with db.connection() as conn:
            row = conn.execute("SELECT * FROM outbox WHERE id = ?", (item_id,)).fetchone()
        self.assertEqual(row["status"], "queued")
        self.assertEqual(row["attempts"], 0)

    def test_certificate_issue_queues_a_message(self):
        student = self.client("outbox.student@test.local")
        record = self.submit(student, concern="Certificate mail " + _tag())
        staff = self.client("outbox.counselor@test.local")
        self.finish(staff, record["reference"])
        staff.post(
            "/api/payments",
            json={"reference": record["reference"], "amount": 50, "method": "cash", "or_no": "OR-COM-1"},
        )
        issued = staff.post("/api/certificates", json={"reference": record["reference"]})
        self.assertEqual(issued.status_code, 201, issued.get_data(as_text=True))

        admin = self.client("outbox.admin@test.local")
        items = admin.get("/api/outbox").get_json()["items"]
        self.assertTrue(
            any(item["reference"] == record["reference"] and item["subject"] == "Certificate ready" for item in items)
        )

    def test_kiosk_is_throttled_per_device(self):
        os.environ["GUIDANCE_KIOSK_LIMIT"] = "2"
        try:
            anon = app_module.app.test_client()
            codes = []
            for index in range(3):
                response = anon.post(
                    "/api/kiosk/ticket",
                    json={"student_id": f"2026-88{index:02d}", "service_type": "Good Moral Certificate"},
                )
                codes.append(response.status_code)
            self.assertEqual(codes[:2], [201, 201])
            self.assertEqual(codes[2], 429)
        finally:
            os.environ.pop("GUIDANCE_KIOSK_LIMIT", None)

    # -- approvals --------------------------------------------------------

    def test_priority_override_applies_only_after_approval(self):
        student = self.client("outbox.student@test.local")
        record = self.submit(student, concern="Override " + _tag())
        staff = self.client("outbox.counselor@test.local")

        created = staff.post(
            "/api/approvals",
            json={
                "kind": "priority-override",
                "reference": record["reference"],
                "reason": "Safety concern reported at the counter",
                "level": 1,
            },
        )
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        approval_id = created.get_json()["id"]
        before = staff.get(f"/api/requests/{record['reference']}").get_json()["record"]
        self.assertEqual(before["priority_level"], 3)

        self.assertEqual(
            staff.post(f"/api/approvals/{approval_id}/decide", json={"decision": "approve"}).status_code,
            403,
        )
        admin = self.client("outbox.admin@test.local")
        approved = admin.post(f"/api/approvals/{approval_id}/decide", json={"decision": "approve"})
        self.assertEqual(approved.status_code, 200, approved.get_data(as_text=True))

        after = staff.get(f"/api/requests/{record['reference']}").get_json()["record"]
        self.assertEqual(after["priority_level"], 1)
        self.assertIn("override", after["priority_label"].lower())

    def test_duplicate_pending_request_is_refused(self):
        student = self.client("outbox.student@test.local")
        record = self.submit(student, concern="Duplicate approval " + _tag())
        staff = self.client("outbox.counselor@test.local")
        payload = {
            "kind": "scholarship-endorsement",
            "reference": record["reference"],
            "reason": "Scholarship application",
        }
        self.assertEqual(staff.post("/api/approvals", json=payload).status_code, 201)
        self.assertEqual(staff.post("/api/approvals", json=payload).status_code, 409)

    def test_rejection_needs_a_note(self):
        student = self.client("outbox.student@test.local")
        record = self.submit(student, concern="Reject approval " + _tag())
        staff = self.client("outbox.counselor@test.local")
        approval_id = staff.post(
            "/api/approvals",
            json={"kind": "scholarship-endorsement", "reference": record["reference"], "reason": "Test"},
        ).get_json()["id"]
        admin = self.client("outbox.admin@test.local")
        self.assertEqual(
            admin.post(f"/api/approvals/{approval_id}/decide", json={"decision": "reject"}).status_code,
            400,
        )
        rejected = admin.post(
            f"/api/approvals/{approval_id}/decide",
            json={"decision": "reject", "note": "Not eligible this term"},
        )
        self.assertEqual(rejected.status_code, 200)
        self.assertEqual(rejected.get_json()["approval"]["status"], "rejected")

    def test_fee_waiver_approval_opens_the_release(self):
        student = self.client("outbox.student@test.local")
        record = self.submit(student, concern="Waiver approval " + _tag())
        staff = self.client("outbox.counselor@test.local")
        self.finish(staff, record["reference"])

        blocked = staff.post("/api/certificates", json={"reference": record["reference"]})
        self.assertEqual(blocked.status_code, 409)

        approval_id = staff.post(
            "/api/approvals",
            json={
                "kind": "fee-waiver",
                "reference": record["reference"],
                "reason": "Indigent student, verified by the office",
            },
        ).get_json()["id"]
        admin = self.client("outbox.admin@test.local")
        self.assertEqual(
            admin.post(f"/api/approvals/{approval_id}/decide", json={"decision": "approve"}).status_code,
            200,
        )
        issued = staff.post("/api/certificates", json={"reference": record["reference"]})
        self.assertEqual(issued.status_code, 201, issued.get_data(as_text=True))

    # -- calendar ---------------------------------------------------------

    def test_calendar_returns_appointments_and_groups(self):
        student = self.client("outbox.student@test.local")
        record = self.submit(student, concern="Calendar " + _tag())
        db.update_request(
            record["reference"],
            {"scheduled_date": "2026-12-22", "scheduled_time": "10:00 AM"},
        )
        staff = self.client("outbox.counselor@test.local")
        group = staff.post(
            "/api/groups",
            json={"title": "Calendar Group", "capacity": 5, "starts_at": "2026-12-23 09:00"},
        )
        self.assertEqual(group.status_code, 201)

        calendar = staff.get("/api/calendar?from=2026-12-20&to=2026-12-31")
        self.assertEqual(calendar.status_code, 200, calendar.get_data(as_text=True))
        payload = calendar.get_json()
        kinds = {item["kind"] for item in payload["items"]}
        self.assertIn("appointment", kinds)
        self.assertIn("group", kinds)
        self.assertTrue(
            any(item["reference"] == record["reference"] for item in payload["items"])
        )

    def test_calendar_rejects_a_backwards_range(self):
        staff = self.client("outbox.counselor@test.local")
        self.assertEqual(
            staff.get("/api/calendar?from=2026-12-31&to=2026-12-01").status_code, 400
        )
        self.assertEqual(
            staff.get("/api/calendar?from=2025-01-01&to=2026-12-31").status_code, 400
        )

    def test_calendar_is_staff_only(self):
        student = self.client("outbox.student@test.local")
        self.assertEqual(student.get("/api/calendar").status_code, 403)


if __name__ == "__main__":
    unittest.main(verbosity=2)
