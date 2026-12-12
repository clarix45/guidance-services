#!/usr/bin/env python3
"""End-to-end tests for the guidance workflow.

    student submits -> triage -> staff calls -> schedules -> completes
    -> student sees every change in the notification feed

Runs on a throwaway SQLite database (GUIDANCE_DB).

    python tests/test_flows.py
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

_TMP = tempfile.mkdtemp(prefix="guidance-flow-test-")
os.environ["GUIDANCE_DB"] = os.path.join(_TMP, "test.db")
os.environ.setdefault("FLASK_SECRET_KEY", "flow-secret")

import app as app_module  # noqa: E402
import database as db  # noqa: E402
from decision_tree import triage_request  # noqa: E402


class FlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_module.app.config.update(TESTING=True)
        cls.student = db.create_user(
            full_name="Flow Student",
            email=f"flow.{uuid.uuid4().hex[:6]}@test.local",
            password="pass1234",
            role="student",
            student_id="2026-9999",
        )
        cls.counselor = db.create_user(
            full_name="Flow Counselor",
            email=f"counselor.{uuid.uuid4().hex[:6]}@test.local",
            password="pass1234",
            role="counselor",
        )

    def setUp(self):
        self.student_client = app_module.app.test_client()
        response = self.student_client.post(
            "/auth/login", json={"email": self.student["email"], "password": "pass1234"}
        )
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))

        self.staff_client = app_module.app.test_client()
        response = self.staff_client.post(
            "/auth/login",
            json={
                "email": self.counselor["email"],
                "password": "pass1234",
                "access_code": app_module.STAFF_ACCESS_CODE,
            },
        )
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))

    def _submit(self, **overrides):
        payload = {
            "service_type": "Good Moral Certificate",
            "concern": "Flow test " + uuid.uuid4().hex[:6],
            "days_to_deadline": 10,
        }
        payload.update(overrides)
        response = self.student_client.post("/api/requests", json=payload)
        self.assertEqual(response.status_code, 201, response.get_data(as_text=True))
        return response.get_json()["record"]

    def _notification_titles(self):
        payload = self.student_client.get("/api/notifications?limit=50").get_json()
        return [item["title"] for item in payload["items"]]

    def test_submission_creates_a_notification(self):
        record = self._submit()
        titles = self._notification_titles()
        self.assertTrue(any(record["reference"] in title for title in titles), titles)

    def test_full_lifecycle_reaches_completed(self):
        record = self._submit(crisis_flag=False, service_type="Counseling Appointment")
        reference = record["reference"]

        self.staff_client.post("/api/queue/call-next")
        state = self.student_client.get("/api/state").get_json()
        current = next(item for item in state["requests"] if item["reference"] == reference)
        self.assertEqual(current["status"], "In Review")

        scheduled = self.staff_client.post(
            f"/api/requests/{reference}/status",
            json={"status": "Scheduled", "scheduled_date": "2026-12-20", "scheduled_time": "09:00 AM"},
        )
        self.assertEqual(scheduled.status_code, 200)
        self.assertEqual(scheduled.get_json()["record"]["scheduled_date"], "2026-12-20")

        completed = self.staff_client.post(
            f"/api/requests/{reference}/status", json={"status": "Completed"}
        )
        self.assertEqual(completed.status_code, 200)
        self.assertEqual(completed.get_json()["record"]["status"], "Completed")

        titles = self._notification_titles()
        self.assertIn("Schedule confirmed", titles)
        self.assertIn("Request completed", titles)

    def test_cancelled_request_leaves_the_queue(self):
        record = self._submit(service_type="Absence Excuse")
        response = self.staff_client.post(
            f"/api/requests/{record['reference']}/status", json={"status": "Cancelled"}
        )
        self.assertEqual(response.status_code, 200)

        queue = self.staff_client.get("/api/queue").get_json()
        queued = [item["reference"] for item in queue["priority_lane"] + queue["routine_lane"]]
        self.assertNotIn(record["reference"], queued)

    def test_reopening_puts_the_request_back(self):
        record = self._submit(service_type="Absence Excuse")
        self.staff_client.post(f"/api/requests/{record['reference']}/status", json={"status": "Cancelled"})
        self.staff_client.post(f"/api/requests/{record['reference']}/status", json={"status": "New"})

        queue = self.staff_client.get("/api/queue").get_json()
        queued = [item["reference"] for item in queue["priority_lane"] + queue["routine_lane"]]
        self.assertIn(record["reference"], queued)

    def test_no_change_is_idempotent(self):
        record = self._submit(service_type="Absence Excuse")
        first = self.staff_client.post(f"/api/requests/{record['reference']}/status", json={"status": "In Review"})
        count_after_first = self.student_client.get("/api/notifications?limit=50").get_json()["count"]
        second = self.staff_client.post(f"/api/requests/{record['reference']}/status", json={"status": "In Review"})
        count_after_second = self.student_client.get("/api/notifications?limit=50").get_json()["count"]
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(count_after_first, count_after_second)

    def test_triage_matches_the_server_for_a_known_case(self):
        record = self._submit(service_type="Good Moral Certificate", graduating=True, days_to_deadline=5)
        expected = triage_request(
            service_type="Good Moral Certificate", graduating=True, days_to_deadline=5
        )
        self.assertEqual(record["priority_level"], expected.priority_level)


if __name__ == "__main__":
    unittest.main(verbosity=2)
