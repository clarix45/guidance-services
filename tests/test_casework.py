#!/usr/bin/env python3
"""Tests for the casework, consent, money, scheduling, and operations module.

Runs on a throwaway SQLite database (GUIDANCE_DB), never the real file.

    python tests/test_casework.py
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
import uuid
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_TMP = tempfile.mkdtemp(prefix="guidance-case-test-")
os.environ["GUIDANCE_DB"] = os.path.join(_TMP, "test.db")
os.environ.setdefault("FLASK_SECRET_KEY", "case-secret")
os.environ["GUIDANCE_SIGNUP_LIMIT"] = "1000"

import app as app_module  # noqa: E402
import database as db  # noqa: E402


def _tag() -> str:
    return uuid.uuid4().hex[:8]


class CaseworkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_module.app.config.update(TESTING=True)
        cls.student = db.create_user(
            full_name="Case Student",
            email="case.student@test.local",
            password="pass1234",
            role="student",
            student_id="2026-1001",
            program="BSIS",
            year_level="2nd Year",
        )
        cls.student_b = db.create_user(
            full_name="Second Student",
            email="case.student2@test.local",
            password="pass1234",
            role="student",
            student_id="2026-1002",
        )
        cls.counselor = db.create_user(
            full_name="Counselor One",
            email="counselor.one@test.local",
            password="pass1234",
            role="counselor",
        )
        cls.counselor_b = db.create_user(
            full_name="Counselor Two",
            email="counselor.two@test.local",
            password="pass1234",
            role="counselor",
        )
        cls.admin = db.create_user(
            full_name="Case Admin",
            email="admin.case@test.local",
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
            "concern": "Casework test " + _tag(),
            "days_to_deadline": 7,
            "crisis_flag": False,
            "graduating": False,
        }
        payload.update(overrides)
        response = client.post("/api/requests", json=payload)
        self.assertEqual(response.status_code, 201, response.get_data(as_text=True))
        return response.get_json()["record"]

    def to_in_review(self, staff, reference: str):
        """Call next until this reference is the one served, then return it."""
        for _ in range(50):
            response = staff.post("/api/queue/call-next")
            if response.status_code != 200:
                break
            if response.get_json()["record"]["reference"] == reference:
                return response
        self.fail(f"{reference} was never called")

    def complete(self, staff, reference: str, **extra):
        return staff.post(
            f"/api/requests/{reference}/status", json={"status": "Completed", **extra}
        )

    def finish(self, staff, reference: str):
        self.to_in_review(staff, reference)
        staff.post(
            f"/api/requests/{reference}/status",
            json={"status": "Scheduled", "scheduled_date": "2026-12-20", "scheduled_time": "09:00 AM"},
        )
        response = self.complete(staff, reference)
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        return response

    # -- notes ------------------------------------------------------------

    def test_private_note_is_invisible_to_another_counselor(self):
        student = self.client("case.student@test.local")
        record = self.submit(student, concern="Private note " + _tag())
        author = self.client("counselor.one@test.local")
        other = self.client("counselor.two@test.local")

        created = author.post(
            f"/api/cases/{record['reference']}/notes",
            json={"body": "Sensitive session detail", "visibility": "private"},
        )
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))

        mine = author.get(f"/api/cases/{record['reference']}/notes").get_json()
        theirs = other.get(f"/api/cases/{record['reference']}/notes").get_json()
        self.assertEqual(mine["count"], 1)
        self.assertEqual(theirs["count"], 0)

        admin_notes = self.client("admin.case@test.local").get(
            f"/api/cases/{record['reference']}/notes"
        ).get_json()
        self.assertEqual(admin_notes["count"], 1)

    def test_team_note_read_is_logged(self):
        student = self.client("case.student@test.local")
        record = self.submit(student, concern="Team note " + _tag())
        author = self.client("counselor.one@test.local")
        author.post(
            f"/api/cases/{record['reference']}/notes",
            json={"body": "Shared observation", "visibility": "team"},
        )
        other = self.client("counselor.two@test.local")
        other.get(f"/api/cases/{record['reference']}/notes")

        log = other.get("/api/access-log").get_json()
        self.assertTrue(
            any(item["target"].startswith(record["reference"]) for item in log["items"])
        )

    def test_student_cannot_open_the_case_file(self):
        student = self.client("case.student@test.local")
        record = self.submit(student, concern="Student case guard " + _tag())
        self.assertEqual(student.get(f"/api/cases/{record['reference']}").status_code, 403)

    # -- risk gates -------------------------------------------------------

    def test_p1_cannot_complete_without_a_risk_assessment(self):
        student = self.client("case.student@test.local")
        record = self.submit(
            student,
            service_type="Counseling Appointment",
            crisis_flag=True,
            concern="Crisis " + _tag(),
        )
        staff = self.client("counselor.one@test.local")
        self.to_in_review(staff, record["reference"])
        staff.post(
            f"/api/requests/{record['reference']}/status",
            json={"status": "Scheduled", "scheduled_date": "2026-12-20"},
        )
        blocked = self.complete(staff, record["reference"])
        self.assertEqual(blocked.status_code, 409)
        codes = {item["code"] for item in blocked.get_json()["blockers"]}
        self.assertIn("risk_assessment_required", codes)

        saved = staff.post(
            f"/api/cases/{record['reference']}/risk",
            json={
                "risk_level": "moderate",
                "protective": "Family support",
                "actions": "Safety plan agreed",
                "contacted": "Guidance office",
                "follow_up_date": "2026-12-18",
                "supervisor": "Case Admin",
            },
        )
        self.assertEqual(saved.status_code, 201, saved.get_data(as_text=True))
        unblocked = self.complete(staff, record["reference"])
        self.assertEqual(unblocked.status_code, 200, unblocked.get_data(as_text=True))

    def test_high_risk_needs_a_mandated_report_checklist(self):
        student = self.client("case.student@test.local")
        record = self.submit(
            student,
            service_type="Counseling Appointment",
            crisis_flag=True,
            concern="High risk " + _tag(),
        )
        staff = self.client("counselor.one@test.local")
        self.to_in_review(staff, record["reference"])

        missing_supervisor = staff.post(
            f"/api/cases/{record['reference']}/risk",
            json={"risk_level": "high", "follow_up_date": "2026-12-18"},
        )
        self.assertEqual(missing_supervisor.status_code, 400)

        staff.post(
            f"/api/cases/{record['reference']}/risk",
            json={
                "risk_level": "high",
                "follow_up_date": "2026-12-18",
                "supervisor": "Case Admin",
            },
        )
        blockers = staff.get(f"/api/cases/{record['reference']}/blockers").get_json()["blockers"]
        self.assertIn("mandated_report_required", {item["code"] for item in blockers})

        logged = staff.post(
            f"/api/cases/{record['reference']}/mandated-report",
            json={
                "category": "risk to self",
                "notified": "Guidance director",
                "decision": "Referred for urgent evaluation",
            },
        )
        self.assertEqual(logged.status_code, 201, logged.get_data(as_text=True))
        blockers = staff.get(f"/api/cases/{record['reference']}/blockers").get_json()["blockers"]
        self.assertNotIn("mandated_report_required", {item["code"] for item in blockers})

    def test_referral_must_be_closed_before_completion(self):
        student = self.client("case.student@test.local")
        record = self.submit(student, service_type="Referral to Specialist", concern="Referral " + _tag())
        staff = self.client("counselor.one@test.local")
        self.to_in_review(staff, record["reference"])
        staff.post(
            f"/api/requests/{record['reference']}/status",
            json={"status": "Scheduled", "scheduled_date": "2026-12-20"},
        )
        blocked = self.complete(staff, record["reference"])
        self.assertEqual(blocked.status_code, 409)
        self.assertIn("referral_missing", {item["code"] for item in blocked.get_json()["blockers"]})

        staff.post(
            f"/api/cases/{record['reference']}/referral",
            json={"office": "City Mental Health Clinic", "reason": "Specialist assessment"},
        )
        still_open = self.complete(staff, record["reference"])
        self.assertEqual(still_open.status_code, 409)
        self.assertIn("referral_open", {item["code"] for item in still_open.get_json()["blockers"]})

        staff.post(
            f"/api/cases/{record['reference']}/referral/close",
            json={"attended": True, "outcome": "Assessment completed; follow-up in January"},
        )
        closed = self.complete(staff, record["reference"])
        self.assertEqual(closed.status_code, 200, closed.get_data(as_text=True))

    # -- consent and documents -------------------------------------------

    def test_consent_expiry_must_be_in_the_future(self):
        staff = self.client("counselor.one@test.local")
        past = (date.today() - timedelta(days=1)).isoformat()
        response = staff.post(
            "/api/consents",
            json={
                "user_id": self.student["id"],
                "recipient": "Scholarship Office",
                "scope": "release-of-information",
                "expires_on": past,
            },
        )
        self.assertEqual(response.status_code, 400)

    def certificate_fixture(self):
        student = self.client("case.student@test.local")
        record = self.submit(student, concern="Certificate " + _tag())
        staff = self.client("counselor.one@test.local")
        self.finish(staff, record["reference"])
        return student, staff, record

    def test_certificate_needs_payment_before_release(self):
        student, staff, record = self.certificate_fixture()
        blocked = staff.post("/api/certificates", json={"reference": record["reference"]})
        self.assertEqual(blocked.status_code, 409)
        self.assertIn("fee_unpaid", {item["code"] for item in blocked.get_json()["blockers"]})

        paid = staff.post(
            "/api/payments",
            json={
                "reference": record["reference"],
                "amount": 50,
                "method": "cash",
                "or_no": "OR-1001",
                "payer": "Case Student",
            },
        )
        self.assertEqual(paid.status_code, 201, paid.get_data(as_text=True))

        issued = staff.post("/api/certificates", json={"reference": record["reference"]})
        self.assertEqual(issued.status_code, 201, issued.get_data(as_text=True))
        serial = issued.get_json()["serial"]

        verified = self.client("case.student@test.local").get(f"/api/verify/{serial}").get_json()
        self.assertTrue(verified["valid"])
        self.assertNotIn("Case Student", str(verified))

    def test_share_requires_active_consent_and_revocation_blocks_it(self):
        student, staff, record = self.certificate_fixture()
        staff.post(
            "/api/payments",
            json={
                "reference": record["reference"],
                "amount": 50,
                "method": "cash",
                "or_no": "OR-2002",
            },
        )
        serial = staff.post("/api/certificates", json={"reference": record["reference"]}).get_json()["serial"]

        no_consent = staff.post(f"/api/certificates/{serial}/share")
        self.assertEqual(no_consent.status_code, 409)

        created = staff.post(
            "/api/consents",
            json={
                "user_id": self.student["id"],
                "recipient": "Scholarship Office",
                "scope": "release-of-information",
                "purpose": "Scholarship application",
                "expires_on": (date.today() + timedelta(days=30)).isoformat(),
            },
        )
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        consent_id = created.get_json()["id"]

        shared = staff.post(f"/api/certificates/{serial}/share")
        self.assertEqual(shared.status_code, 200, shared.get_data(as_text=True))

        student.post(f"/api/consents/{consent_id}/revoke")
        blocked = staff.post(f"/api/certificates/{serial}/share")
        self.assertEqual(blocked.status_code, 409)

    def test_revoked_certificate_stops_verifying(self):
        student, staff, record = self.certificate_fixture()
        staff.post(
            "/api/payments",
            json={"reference": record["reference"], "amount": 50, "method": "gcash", "or_no": "GC-1"},
        )
        serial = staff.post("/api/certificates", json={"reference": record["reference"]}).get_json()["serial"]
        revoked = staff.post(
            f"/api/certificates/{serial}/revoke", json={"reason": "Issued with the wrong name"}
        )
        self.assertEqual(revoked.status_code, 200)
        payload = self.client("case.student@test.local").get(f"/api/verify/{serial}").get_json()
        self.assertFalse(payload["valid"])
        self.assertEqual(payload["status"], "revoked")

    def test_student_sees_only_their_own_certificate(self):
        student_b = self.client("case.student2@test.local")
        payload = student_b.get("/api/certificates").get_json()
        self.assertEqual(payload["count"], 0)

    # -- money ------------------------------------------------------------

    def test_cashier_variance_needs_a_reason(self):
        staff = self.client("counselor.one@test.local")
        refused = staff.post("/api/cashier/report", json={"counted": 999})
        self.assertEqual(refused.status_code, 400)
        accepted = staff.post(
            "/api/cashier/report",
            json={"counted": 0, "reason": "Test count with a deliberate variance"},
        )
        self.assertEqual(accepted.status_code, 201, accepted.get_data(as_text=True))
        self.assertIn("expected", accepted.get_json())

    def test_only_admin_can_refund(self):
        student = self.client("case.student@test.local")
        record = self.submit(student, concern="Refund " + _tag())
        staff = self.client("counselor.one@test.local")
        payment = staff.post(
            "/api/payments",
            json={"reference": record["reference"], "amount": 50, "method": "cash", "or_no": "OR-3003"},
        )
        payment_id = payment.get_json()["id"]

        denied = staff.post(f"/api/payments/{payment_id}/refund", json={"reason": "Duplicate"})
        self.assertEqual(denied.status_code, 403)

        admin = self.client("admin.case@test.local")
        refunded = admin.post(f"/api/payments/{payment_id}/refund", json={"reason": "Duplicate payment"})
        self.assertEqual(refunded.status_code, 201, refunded.get_data(as_text=True))
        self.assertEqual(float(admin.get("/api/payments").get_json()["items"][0]["amount"]), -50.0)

    def test_fee_waiver_releases_without_cash(self):
        student = self.client("case.student@test.local")
        record = self.submit(student, concern="Waiver " + _tag())
        staff = self.client("counselor.one@test.local")
        self.finish(staff, record["reference"])
        waived = staff.post(
            "/api/payments",
            json={"reference": record["reference"], "method": "waiver", "note": "Indigent student"},
        )
        self.assertEqual(waived.status_code, 201)
        issued = staff.post("/api/certificates", json={"reference": record["reference"]})
        self.assertEqual(issued.status_code, 201, issued.get_data(as_text=True))

    # -- pulse ------------------------------------------------------------

    def test_pulse_opens_only_after_completion(self):
        student = self.client("case.student@test.local")
        record = self.submit(student, concern="Pulse " + _tag())
        early = student.post(
            "/api/pulse", json={"reference": record["reference"], "progress": 4, "heard": 5}
        )
        self.assertEqual(early.status_code, 409)

        staff = self.client("counselor.one@test.local")
        self.finish(staff, record["reference"])
        accepted = student.post(
            "/api/pulse", json={"reference": record["reference"], "progress": 4, "heard": 5}
        )
        self.assertEqual(accepted.status_code, 201, accepted.get_data(as_text=True))
        summary = staff.get("/api/pulse/summary").get_json()
        self.assertGreaterEqual(summary["count"], 1)

    # -- scheduling -------------------------------------------------------

    def test_room_double_booking_is_refused(self):
        staff = self.client("counselor.one@test.local")
        first = staff.post(
            "/api/rooms/bookings",
            json={"room": "Room A", "starts_at": "2026-12-20 09:00", "ends_at": "2026-12-20 10:00"},
        )
        self.assertEqual(first.status_code, 201)
        clash = staff.post(
            "/api/rooms/bookings",
            json={"room": "Room A", "starts_at": "2026-12-20 09:30", "ends_at": "2026-12-20 10:30"},
        )
        self.assertEqual(clash.status_code, 409)

    def test_group_full_goes_to_the_waitlist(self):
        staff = self.client("counselor.one@test.local")
        created = staff.post(
            "/api/groups",
            json={"title": "Study Skills", "capacity": 1, "starts_at": "2026-12-21 09:00", "room": "Room B"},
        )
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        group_id = created.get_json()["id"]

        student = self.client("case.student@test.local")
        first = self.submit(student, concern="Group one " + _tag())
        second = self.submit(student, concern="Group two " + _tag())
        enrolled = student.post(f"/api/groups/{group_id}/join", json={"reference": first["reference"]})
        self.assertEqual(enrolled.status_code, 201)
        waitlisted = student.post(f"/api/groups/{group_id}/join", json={"reference": second["reference"]})
        self.assertEqual(waitlisted.status_code, 202)
        self.assertEqual(waitlisted.get_json()["status"], "waitlisted")

    def test_waitlist_offer_then_expiry_moves_to_the_next(self):
        staff = self.client("counselor.one@test.local")
        student = self.client("case.student@test.local")
        first = self.submit(student, concern="Waitlist one " + _tag())
        second = self.submit(student, concern="Waitlist two " + _tag())
        entry_a = staff.post("/api/waitlist", json={"reference": first["reference"]}).get_json()["id"]
        staff.post("/api/waitlist", json={"reference": second["reference"]})

        offered = staff.post(f"/api/waitlist/{entry_a}/offer", json={"minutes": 30})
        self.assertEqual(offered.status_code, 200)
        self.assertEqual(offered.get_json()["status"], "offered")

        expired = staff.post(f"/api/waitlist/{entry_a}/expire")
        self.assertEqual(expired.status_code, 200)
        self.assertIsNotNone(expired.get_json()["next_waiting"])

    def test_series_occurrence_must_be_inside_the_series(self):
        staff = self.client("counselor.one@test.local")
        student = self.client("case.student@test.local")
        record = self.submit(student, concern="Series " + _tag())
        created = staff.post(
            "/api/series",
            json={
                "reference": record["reference"],
                "weekday": 0,
                "starts_on": "2026-12-14",
                "ends_on": "2027-01-30",
            },
        )
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        series_id = created.get_json()["id"]
        outside = staff.post(
            f"/api/series/{series_id}/occurrence/2026-02-01", json={"action": "cancel"}
        )
        self.assertEqual(outside.status_code, 400)
        inside = staff.post(
            f"/api/series/{series_id}/occurrence/2026-12-21", json={"action": "cancel"}
        )
        self.assertEqual(inside.status_code, 200)

    # -- public surfaces --------------------------------------------------

    def test_kiosk_issues_a_ticket_without_a_session(self):
        anon = app_module.app.test_client()
        response = anon.post(
            "/api/kiosk/ticket",
            json={"student_id": "2026-1001", "service_type": "Good Moral Certificate"},
        )
        self.assertEqual(response.status_code, 201, response.get_data(as_text=True))
        self.assertTrue(response.get_json()["queue_no"].startswith("G-"))

    def test_status_page_state_is_admin_only(self):
        anon = app_module.app.test_client()
        self.assertEqual(anon.post("/api/status", json={"component": "login", "state": "degraded"}).status_code, 403)

        counselor = self.client("counselor.one@test.local")
        self.assertEqual(
            counselor.post("/api/status", json={"component": "login", "state": "degraded"}).status_code,
            403,
        )

        admin = self.client("admin.case@test.local")
        changed = admin.post(
            "/api/status", json={"component": "login", "state": "degraded", "note": "Planned test"}
        )
        self.assertEqual(changed.status_code, 201)
        self.assertEqual(anon.get("/api/status").get_json()["overall"], "degraded")

        admin.post("/api/status", json={"component": "login", "state": "operational"})

    # -- operations -------------------------------------------------------

    def test_export_writes_a_ledger_row_and_can_be_replayed(self):
        staff = self.client("counselor.one@test.local")
        csv_response = staff.get("/api/export/requests.csv?status=New")
        self.assertEqual(csv_response.status_code, 200)
        ledger = staff.get("/api/exports").get_json()
        self.assertGreaterEqual(ledger["count"], 1)
        entry = ledger["items"][0]
        self.assertEqual(entry["kind"], "requests.csv")
        self.assertIn("status=New", entry["filters"])
        replay = staff.get(f"/api/exports/replay/{entry['id']}")
        self.assertEqual(replay.status_code, 200)

    def test_security_headers_are_sent(self):
        anon = app_module.app.test_client()
        response = anon.get("/login")
        self.assertEqual(response.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(response.headers.get("X-Frame-Options"), "DENY")
        self.assertTrue(
            response.headers.get("Content-Security-Policy")
            or response.headers.get("Content-Security-Policy-Report-Only")
        )

    def test_admin_can_merge_duplicate_accounts(self):
        student = db.create_user(
            full_name="Merge Target",
            email=f"merge.{_tag()}@test.local",
            password="pass1234",
            role="student",
            student_id="2026-7777",
        )
        duplicate = db.create_user(
            full_name="Merge Target",
            email=f"merge.copy.{_tag()}@test.local",
            password="pass1234",
            role="student",
            student_id="2026-7777",
        )
        duplicate_client = app_module.app.test_client()
        login = duplicate_client.post(
            "/auth/login", json={"email": duplicate["email"], "password": "pass1234"}
        )
        self.assertEqual(login.status_code, 200)
        record = self.submit(duplicate_client, concern="Merge request " + _tag())

        admin = self.client("admin.case@test.local")
        found = admin.get("/api/duplicates").get_json()
        self.assertGreaterEqual(found["count"], 1)

        merged = admin.post(
            "/api/duplicates/merge", json={"keep_id": student["id"], "merge_id": duplicate["id"]}
        )
        self.assertEqual(merged.status_code, 200, merged.get_data(as_text=True))
        moved = db.get_request(record["reference"])
        self.assertEqual(moved["user_id"], student["id"])

    def test_graduated_student_can_request_a_certificate_but_not_counselling(self):
        admin = self.client("admin.case@test.local")
        changed = admin.post(
            f"/api/admin/users/{self.student_b['id']}/lifecycle", json={"lifecycle": "graduated"}
        )
        self.assertEqual(changed.status_code, 200)

        student = self.client("case.student2@test.local")
        blocked = student.post(
            "/api/requests",
            json={"service_type": "Counseling Appointment", "concern": "After graduation"},
        )
        self.assertEqual(blocked.status_code, 409)
        allowed = student.post(
            "/api/requests",
            json={"service_type": "Good Moral Certificate", "concern": "Employment requirement"},
        )
        self.assertEqual(allowed.status_code, 201, allowed.get_data(as_text=True))
        admin.post(f"/api/admin/users/{self.student_b['id']}/lifecycle", json={"lifecycle": "active"})

    def test_campus_scoping_hides_another_campus_request(self):
        admin = self.client("admin.case@test.local")
        admin.post(f"/api/admin/users/{self.student['id']}/campus", json={"campus": "Manila"})
        admin.post(f"/api/admin/users/{self.counselor['id']}/campus", json={"campus": "Cebu"})

        student = self.client("case.student@test.local")
        record = self.submit(student, concern="Campus " + _tag())

        cebu = self.client("counselor.one@test.local")
        self.assertEqual(cebu.get(f"/api/cases/{record['reference']}").status_code, 404)
        self.assertEqual(admin.get(f"/api/cases/{record['reference']}").status_code, 200)

        with db.connection() as conn:
            conn.execute("UPDATE users SET campus = '' WHERE id IN (?, ?)",
                         (self.student["id"], self.counselor["id"]))

    def test_sandbox_reset_is_off_by_default(self):
        admin = self.client("admin.case@test.local")
        response = admin.post("/api/sandbox/reset")
        self.assertEqual(response.status_code, 403)

    def test_quick_reference_lists_public_paths(self):
        student = self.client("case.student@test.local")
        payload = student.get("/api/quick-reference").get_json()
        self.assertGreater(payload["count"], 0)
        self.assertTrue(any(item["path"] == "/verify" for item in payload["items"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
