#!/usr/bin/env python3
"""API integration tests for the Guidance Services system.

Runs against a throwaway SQLite database (GUIDANCE_DB), never the real file.

    python tests/test_api.py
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

_TMP = tempfile.mkdtemp(prefix="guidance-api-test-")
os.environ["GUIDANCE_DB"] = os.path.join(_TMP, "test.db")
os.environ.setdefault("FLASK_SECRET_KEY", "test-secret")
os.environ["GUIDANCE_SIGNUP_LIMIT"] = "1000"

import app as app_module  # noqa: E402
import database as db  # noqa: E402


def _tag() -> str:
    return uuid.uuid4().hex[:8]


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_module.app.config.update(TESTING=True)
        cls.student = db.create_user(
            full_name="Student One",
            email="student.one@test.local",
            password="pass1234",
            role="student",
            student_id="2026-0001",
            program="BSIS",
            year_level="2nd Year",
        )
        cls.student_b = db.create_user(
            full_name="Student Two",
            email="student.two@test.local",
            password="pass1234",
            role="student",
            student_id="2026-0002",
        )
        cls.counselor = db.create_user(
            full_name="Counselor Test",
            email="counselor@test.local",
            password="pass1234",
            role="counselor",
        )
        cls.admin = db.create_user(
            full_name="Admin Test",
            email="admin@test.local",
            password="pass1234",
            role="admin",
        )

    def client(self, email: str):
        client = app_module.app.test_client()
        payload = {"email": email, "password": "pass1234"}
        # Staff sign-in carries the office access code.
        if "admin" in email or "counselor" in email:
            payload["access_code"] = app_module.STAFF_ACCESS_CODE
        response = client.post("/auth/login", json=payload)
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        return client

    def submit(self, client, **overrides):
        payload = {
            "service_type": "Good Moral Certificate",
            "concern": "Needed for scholarship application.",
            "days_to_deadline": 7,
            "graduating": False,
            "crisis_flag": False,
        }
        payload.update(overrides)
        response = client.post("/api/requests", json=payload)
        self.assertEqual(response.status_code, 201, response.get_data(as_text=True))
        return response.get_json()["record"]

    # -- public ---------------------------------------------------------

    def test_login_page_is_public(self):
        response = app_module.app.test_client().get("/login")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Guidance notices", response.data)

    def test_public_notices_need_no_session(self):
        response = app_module.app.test_client().get("/api/public/notices")
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["count"], 3)
        self.assertTrue(payload["items"])

    def test_state_requires_sign_in(self):
        response = app_module.app.test_client().get("/api/state")
        self.assertEqual(response.status_code, 401)

    def test_notifications_require_sign_in(self):
        response = app_module.app.test_client().get("/api/notifications")
        self.assertEqual(response.status_code, 401)

    def test_wrong_password_is_rejected(self):
        response = app_module.app.test_client().post(
            "/auth/login", json={"email": "student.one@test.local", "password": "wrong"}
        )
        self.assertEqual(response.status_code, 401)

    def test_login_accepts_short_name_and_code(self):
        client = app_module.app.test_client()
        response = client.post(
            "/auth/login",
            json={"email": "admin", "password": "admin123", "access_code": "2026"},
        )
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        state = client.get("/api/state")
        self.assertEqual(state.get_json()["user"]["role"], "admin")

    def test_admin_login_needs_the_access_code(self):
        client = app_module.app.test_client()
        missing = client.post(
            "/auth/login", json={"email": "admin", "password": "admin123"}
        )
        self.assertEqual(missing.status_code, 401)
        self.assertTrue(missing.get_json()["requires_code"])
        wrong = client.post(
            "/auth/login",
            json={"email": "admin", "password": "admin123", "access_code": "0000"},
        )
        self.assertEqual(wrong.status_code, 401)

    def test_counselor_login_needs_the_same_code(self):
        client = app_module.app.test_client()
        missing = client.post(
            "/auth/login", json={"email": "counselor", "password": "counselor123"}
        )
        self.assertEqual(missing.status_code, 401)
        ok = client.post(
            "/auth/login",
            json={"email": "counselor", "password": "counselor123", "access_code": "2026"},
        )
        self.assertEqual(ok.status_code, 200, ok.get_data(as_text=True))

    # -- student --------------------------------------------------------

    def test_student_page_renders(self):
        client = self.client("student.one@test.local")
        response = client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'data-user-role="student"', response.data)

    def test_submit_creates_reference_and_queue(self):
        client = self.client("student.one@test.local")
        record = self.submit(client)
        self.assertTrue(record["reference"].startswith("GR-"))
        self.assertTrue(record["queue_no"].startswith("G-"))
        self.assertEqual(record["status"], "New")
        self.assertEqual(record["priority_level"], 3)

    def test_crisis_request_is_priority_one(self):
        client = self.client("student.one@test.local")
        record = self.submit(client, crisis_flag=True, service_type="Counseling Appointment")
        self.assertEqual(record["priority_level"], 1)
        self.assertEqual(record["lane"], "counselor_now")

    def test_referral_is_priority_two(self):
        client = self.client("student.one@test.local")
        record = self.submit(client, service_type="Referral to Specialist")
        self.assertEqual(record["priority_level"], 2)

    def test_invalid_service_is_rejected(self):
        client = self.client("student.one@test.local")
        response = client.post("/api/requests", json={"service_type": "Nope", "concern": "x"})
        self.assertEqual(response.status_code, 400)

    def test_missing_concern_is_rejected(self):
        client = self.client("student.one@test.local")
        response = client.post(
            "/api/requests",
            json={"service_type": "Good Moral Certificate", "concern": ""},
        )
        self.assertEqual(response.status_code, 400)

    def test_student_only_sees_own_requests(self):
        client_a = self.client("student.one@test.local")
        client_b = self.client("student.two@test.local")
        record = self.submit(client_a, concern="Private concern " + _tag())

        state_b = client_b.get("/api/state").get_json()
        references = {item["reference"] for item in state_b["requests"]}
        self.assertNotIn(record["reference"], references)

        detail = client_b.get(f"/api/requests/{record['reference']}")
        self.assertEqual(detail.status_code, 403)

    def test_student_notifications_are_isolated(self):
        client_a = self.client("student.one@test.local")
        client_b = self.client("student.two@test.local")
        self.submit(client_a, concern="Isolation check " + _tag())

        notif_b = client_b.get("/api/notifications").get_json()
        for item in notif_b["items"]:
            self.assertEqual(item["user_id"], self.student_b["id"])

    def test_student_cannot_change_status(self):
        client = self.client("student.one@test.local")
        record = self.submit(client, concern="Role guard " + _tag())
        response = client.post(
            f"/api/requests/{record['reference']}/status", json={"status": "Completed"}
        )
        self.assertEqual(response.status_code, 403)

    def test_student_cannot_read_queue(self):
        client = self.client("student.one@test.local")
        self.assertEqual(client.get("/api/queue").status_code, 403)

    # -- staff ----------------------------------------------------------

    def test_staff_page_renders(self):
        client = self.client("counselor@test.local")
        response = client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'data-user-role="counselor"', response.data)

    def test_staff_sees_every_request(self):
        student = self.client("student.one@test.local")
        record = self.submit(student, concern="Staff visibility " + _tag())
        staff = self.client("counselor@test.local")
        references = {item["reference"] for item in staff.get("/api/state").get_json()["requests"]}
        self.assertIn(record["reference"], references)

    def test_call_next_serves_priority_before_routine(self):
        student = self.client("student.one@test.local")
        routine = self.submit(student, concern="Routine " + _tag(), service_type="Good Moral Certificate")
        urgent = self.submit(
            student,
            concern="Urgent " + _tag(),
            service_type="Counseling Appointment",
            crisis_flag=True,
        )

        staff = self.client("counselor@test.local")
        response = staff.post("/api/queue/call-next")
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        served = response.get_json()["record"]
        self.assertEqual(served["reference"], urgent["reference"])
        self.assertEqual(served["status"], "In Review")
        self.assertNotEqual(served["reference"], routine["reference"])

    def test_status_change_notifies_the_student(self):
        student = self.client("student.one@test.local")
        record = self.submit(student, concern="Notify me " + _tag())
        before = student.get("/api/notifications").get_json()["count"]

        staff = self.client("counselor@test.local")
        response = staff.post(
            f"/api/requests/{record['reference']}/status",
            json={"status": "In Review"},
        )
        self.assertEqual(response.status_code, 200)

        after = student.get("/api/notifications").get_json()
        self.assertGreater(after["count"], before)
        self.assertTrue(any(item["reference"] == record["reference"] for item in after["items"]))

    def test_invalid_status_is_rejected(self):
        student = self.client("student.one@test.local")
        record = self.submit(student, concern="Bad status " + _tag())
        staff = self.client("counselor@test.local")
        response = staff.post(
            f"/api/requests/{record['reference']}/status", json={"status": "Exploded"}
        )
        self.assertEqual(response.status_code, 400)

    def test_unknown_reference_returns_404(self):
        staff = self.client("counselor@test.local")
        self.assertEqual(staff.get("/api/requests/GR-0000-0000").status_code, 404)

    def test_search_by_reference_and_student_id(self):
        student = self.client("student.one@test.local")
        record = self.submit(student, concern="Searchable " + _tag())
        staff = self.client("counselor@test.local")

        by_reference = staff.get(f"/api/search?q={record['reference']}").get_json()
        self.assertEqual(by_reference["count"], 1)
        self.assertEqual(by_reference["items"][0]["reference"], record["reference"])

        by_student = staff.get("/api/search?q=2026-0001").get_json()
        self.assertGreaterEqual(by_student["count"], 1)

    def test_notification_limit_is_clamped(self):
        staff = self.client("counselor@test.local")
        self.assertLessEqual(staff.get("/api/notifications?limit=999").get_json()["count"], 50)
        self.assertGreaterEqual(staff.get("/api/notifications?limit=-5").get_json()["count"], 0)

    def test_summary_and_benchmark(self):
        staff = self.client("counselor@test.local")
        summary = staff.get("/api/summary")
        self.assertEqual(summary.status_code, 200)
        self.assertIn("counts", summary.get_json())

        benchmark = staff.post("/api/benchmark")
        self.assertEqual(benchmark.status_code, 200)
        payload = benchmark.get_json()
        for key in ("hash_us", "binary_us", "linear_us", "records"):
            self.assertIn(key, payload)

    def test_queue_endpoint_returns_lanes(self):
        staff = self.client("counselor@test.local")
        payload = staff.get("/api/queue").get_json()
        self.assertIn("priority_lane", payload)
        self.assertIn("routine_lane", payload)

    def test_dashboard_aggregates(self):
        student = self.client("student.one@test.local")
        self.submit(student, concern="Dashboard " + _tag())
        payload = student.get("/api/dashboard").get_json()
        for key in ("counts", "priorities", "services", "trend", "latest"):
            self.assertIn(key, payload)
        self.assertEqual(len(payload["trend"]), 14)
        self.assertEqual(payload["scope"], "student")
        self.assertGreaterEqual(payload["total"], 1)

        staff_payload = self.client("counselor@test.local").get("/api/dashboard").get_json()
        self.assertEqual(staff_payload["scope"], "staff")
        self.assertIn("counselors", staff_payload)

    def test_request_timeline_and_export(self):
        student = self.client("student.one@test.local")
        record = self.submit(student, concern="Timeline " + _tag())
        staff = self.client("counselor@test.local")

        timeline = staff.get(f"/api/requests/{record['reference']}/timeline")
        self.assertEqual(timeline.status_code, 200)
        payload = timeline.get_json()
        self.assertGreaterEqual(payload["event_count"], 1)
        self.assertTrue(payload["record"]["triage_path"])

        export = staff.get("/api/export/requests.csv")
        self.assertEqual(export.status_code, 200)
        self.assertIn("text/csv", export.headers["Content-Type"])
        self.assertIn(record["reference"], export.get_data(as_text=True))

    def test_public_queue_monitor_needs_no_session(self):
        anon = app_module.app.test_client()
        self.assertEqual(anon.get("/monitor").status_code, 200)
        payload = anon.get("/api/public/queue").get_json()
        self.assertIn("now_serving", payload)
        self.assertIn("next", payload)
        self.assertNotIn("student_name", str(payload))

    def test_illegal_transition_is_rejected(self):
        student = self.client("student.one@test.local")
        record = self.submit(student, concern="Skip ahead " + _tag())
        staff = self.client("counselor@test.local")
        response = staff.post(
            f"/api/requests/{record['reference']}/status", json={"status": "Completed"}
        )
        self.assertEqual(response.status_code, 409)
        self.assertIn("cannot move straight to", response.get_json()["error"])

    def test_string_false_crisis_flag_is_not_urgent(self):
        student = self.client("student.one@test.local")
        record = self.submit(
            student,
            concern="String flag " + _tag(),
            service_type="Counseling Appointment",
            crisis_flag="false",
            days_to_deadline=30,
        )
        self.assertEqual(record["priority_level"], 3)

    # -- Student self-registration ----------------------------------------

    def signup_payload(self, **overrides):
        tag = _tag()
        payload = {
            "full_name": "Maria Santos",
            "email": f"maria.{tag}@test.local",
            "student_id": f"2027-{tag[:4].translate(str.maketrans('abcdef', '123456'))}",
            "program": "BSIS",
            "year_level": "2nd Year",
            "password": "secret123",
            "confirm_password": "secret123",
        }
        payload.update(overrides)
        return payload

    def test_signup_page_renders(self):
        client = app_module.app.test_client()
        response = client.get("/signup")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Create student account", response.get_data())

    def test_signup_creates_student_and_signs_in(self):
        client = app_module.app.test_client()
        payload = self.signup_payload()
        response = client.post("/auth/signup", json=payload)
        self.assertEqual(response.status_code, 201, response.get_data(as_text=True))
        body = response.get_json()
        self.assertEqual(body["user"]["role"], "student")
        # The session is live immediately: no second login needed.
        state = client.get("/api/state").get_json()
        self.assertEqual(state["scope"], "student")
        # A welcome notification and an audit row exist.
        self.assertEqual(client.get("/api/notifications").get_json()["count"], 1)
        stored = db.get_user_by_email(payload["email"])
        self.assertNotIn("secret123", stored["password_hash"])
        self.assertTrue(db.verify_password("secret123", stored["password_hash"]))

    def test_signup_ignores_role_escalation(self):
        client = app_module.app.test_client()
        payload = self.signup_payload(role="admin")
        response = client.post("/auth/signup", json=payload)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(db.get_user_by_email(payload["email"])["role"], "student")

    def test_signup_accepts_digits_only_student_id(self):
        client = app_module.app.test_client()
        payload = self.signup_payload()
        digits = payload["student_id"].replace("-", "")
        payload["student_id"] = digits
        response = client.post("/auth/signup", json=payload)
        self.assertEqual(response.status_code, 201, response.get_data(as_text=True))
        self.assertEqual(
            db.get_user_by_email(payload["email"])["student_id"],
            f"{digits[:4]}-{digits[4:]}",
        )

    def test_signup_rejects_duplicate_email(self):
        client = app_module.app.test_client()
        payload = self.signup_payload()
        self.assertEqual(client.post("/auth/signup", json=payload).status_code, 201)
        again = self.signup_payload(email=payload["email"])
        response = client.post("/auth/signup", json=again)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.get_json()["field"], "email")

    def test_signup_rejects_duplicate_student_id(self):
        client = app_module.app.test_client()
        payload = self.signup_payload()
        self.assertEqual(client.post("/auth/signup", json=payload).status_code, 201)
        again = self.signup_payload(student_id=payload["student_id"])
        response = client.post("/auth/signup", json=again)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.get_json()["field"], "student_id")

    def test_signup_rejects_weak_and_mismatched_passwords(self):
        client = app_module.app.test_client()
        weak = self.signup_payload(password="short", confirm_password="short")
        response = client.post("/auth/signup", json=weak)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["field"], "password")

        mismatch = self.signup_payload(confirm_password="secret124")
        response = client.post("/auth/signup", json=mismatch)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["field"], "confirm_password")

    def test_signup_rejects_bad_student_id_and_program(self):
        client = app_module.app.test_client()
        response = client.post("/auth/signup", json=self.signup_payload(student_id="2025001"))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["field"], "student_id")

        response = client.post("/auth/signup", json=self.signup_payload(program="BS-MED"))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["field"], "program")


if __name__ == "__main__":
    unittest.main(verbosity=2)
