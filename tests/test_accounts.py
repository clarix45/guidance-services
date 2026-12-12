#!/usr/bin/env python3
"""Tests for profiles, guardians, minors, caseload, reissue, SSO, and incidents.

    python tests/test_accounts.py
"""
from __future__ import annotations

import hashlib
import hmac
import os
import sys
import tempfile
import unittest
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_TMP = tempfile.mkdtemp(prefix="guidance-accounts-test-")
os.environ["GUIDANCE_DB"] = os.path.join(_TMP, "test.db")
os.environ.setdefault("FLASK_SECRET_KEY", "accounts-secret")
os.environ["GUIDANCE_SIGNUP_LIMIT"] = "1000"

import app as app_module  # noqa: E402
import database as db  # noqa: E402


def _tag() -> str:
    return uuid.uuid4().hex[:8]


class AccountsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app_module.app.config.update(TESTING=True)
        cls.student = db.create_user(
            full_name="Minor Student",
            email="minor.student@test.local",
            password="pass1234",
            role="student",
            student_id="2026-2001",
            program="BSIS",
        )
        cls.student_b = db.create_user(
            full_name="Adult Student",
            email="adult.student@test.local",
            password="pass1234",
            role="student",
            student_id="2026-2002",
        )
        with db.connection() as conn:
            born = (date.today() - timedelta(days=365 * 15)).isoformat()
            conn.execute("UPDATE users SET birthdate = ? WHERE id = ?", (born, cls.student["id"]))
        cls.counselor = db.create_user(
            full_name="Counselor Load",
            email="counselor.load@test.local",
            password="pass1234",
            role="counselor",
        )
        cls.admin = db.create_user(
            full_name="Admin Accounts",
            email="admin.accounts@test.local",
            password="pass1234",
            role="admin",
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
            "concern": "Accounts test " + _tag(),
            "days_to_deadline": 7,
            "crisis_flag": False,
        }
        payload.update(overrides)
        response = client.post("/api/requests", json=payload)
        self.assertEqual(response.status_code, 201, response.get_data(as_text=True))
        return response.get_json()["record"]

    def finish(self, staff, reference: str):
        for _ in range(50):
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
        return done

    # -- profile and emergency contact -----------------------------------

    def test_profile_detects_a_minor(self):
        student = self.client("minor.student@test.local")
        born = (date.today() - timedelta(days=365 * 15)).isoformat()
        saved = student.post("/api/profile", json={"birthdate": born, "phone": "+63 917 000 1111"})
        self.assertEqual(saved.status_code, 200, saved.get_data(as_text=True))
        profile = student.get("/api/profile").get_json()
        self.assertTrue(profile["is_minor"])
        self.assertEqual(profile["profile"]["phone"], "+63 917 000 1111")

    def test_profile_rejects_a_future_birthdate(self):
        student = self.client("minor.student@test.local")
        future = (date.today() + timedelta(days=10)).isoformat()
        self.assertEqual(student.post("/api/profile", json={"birthdate": future}).status_code, 400)

    def test_emergency_contact_limit_and_verification(self):
        email = f"contacts.{_tag()}@test.local"
        db.create_user(
            full_name="Contact Owner",
            email=email,
            password="pass1234",
            role="student",
            student_id="2026-2999",
        )
        student = self.client(email)
        ids = []
        for index in range(3):
            response = student.post(
                "/api/profile/emergency",
                json={"name": f"Contact {index}", "relationship": "Parent", "phone": f"0917000000{index}", "pickup": True},
            )
            self.assertEqual(response.status_code, 201, response.get_data(as_text=True))
            ids.append(response.get_json()["id"])
        fourth = student.post(
            "/api/profile/emergency",
            json={"name": "Fourth", "phone": "09170000009"},
        )
        self.assertEqual(fourth.status_code, 409)

        counselor = self.client("counselor.load@test.local")
        verified = counselor.post(f"/api/profile/emergency/{ids[0]}/verify")
        self.assertEqual(verified.status_code, 200)
        contacts = student.get("/api/profile").get_json()["emergency_contacts"]
        self.assertTrue(any(item["verified"] for item in contacts))

    def test_contact_edit_needs_ownership(self):
        student = self.client("minor.student@test.local")
        other = self.client("adult.student@test.local")
        created = student.post(
            "/api/profile/emergency", json={"name": "Guardian", "phone": "09171112222"}
        ).get_json()["id"]
        response = other.post(
            "/api/profile/emergency", json={"id": created, "name": "Hacked", "phone": "0900"}
        )
        self.assertIn(response.status_code, (403, 404))

    # -- guardian ---------------------------------------------------------

    def make_guardian(self, student_id: int, email: str):
        admin = self.client("admin.accounts@test.local")
        response = admin.post(
            f"/api/admin/users/{student_id}/guardian",
            json={
                "full_name": "Guardian " + _tag(),
                "email": email,
                "password": "guardian123",
                "relationship": "Parent",
            },
        )
        self.assertEqual(response.status_code, 201, response.get_data(as_text=True))
        return response.get_json()

    def test_guardian_sees_only_appointments_and_documents(self):
        record = self.submit(self.client("minor.student@test.local"), concern="Guardian scope " + _tag())
        email = f"guardian.{_tag()}@test.local"
        self.make_guardian(self.student["id"], email)

        guardian = self.client(email, "guardian123")
        page = guardian.get("/guardian")
        self.assertEqual(page.status_code, 200)
        self.assertEqual(guardian.get("/").status_code, 302)

        overview = guardian.get("/api/guardian/overview").get_json()
        self.assertEqual(overview["student"]["student_id"], "2026-2001")
        references = [item["reference"] for item in overview["appointments"]]
        self.assertIn(record["reference"], references)
        body = str(overview).lower()
        for forbidden in ("concern", "case_notes", "referral", "notification"):
            self.assertNotIn(forbidden, body)

    def test_guardian_short_name_login_reaches_the_portal(self):
        client = app_module.app.test_client()
        response = client.post(
            "/auth/login", json={"email": "guardian", "password": "guardian123"}
        )
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        self.assertEqual(client.get("/api/state").get_json()["user"]["role"], "guardian")
        self.assertEqual(client.get("/guardian").status_code, 200)

    def test_guardian_cannot_use_student_or_staff_apis(self):
        email = f"guardian.{_tag()}@test.local"
        self.make_guardian(self.student["id"], email)
        guardian = self.client(email, "guardian123")
        self.assertEqual(guardian.get("/api/requests").status_code, 403)
        self.assertEqual(guardian.get("/api/queue").status_code, 403)
        self.assertEqual(guardian.get("/api/cases/GR-2026-0001").status_code, 403)
        self.assertEqual(
            guardian.post("/api/requests", json={"service_type": "Good Moral Certificate", "concern": "x"}).status_code,
            403,
        )

    def test_revoking_a_guardian_ends_access(self):
        email = f"guardian.{_tag()}@test.local"
        info = self.make_guardian(self.student["id"], email)
        guardian = self.client(email, "guardian123")
        self.assertEqual(guardian.get("/api/guardian/overview").status_code, 200)

        admin = self.client("admin.accounts@test.local")
        links = admin.get(f"/api/admin/users/{self.student['id']}/guardians").get_json()["items"]
        link = next(item for item in links if item["guardian_user_id"] == info["guardian_id"])
        self.assertEqual(admin.post(f"/api/guardian/{link['id']}/revoke").status_code, 200)
        self.assertEqual(guardian.get("/api/guardian/overview").status_code, 403)

    # -- minors -----------------------------------------------------------

    def test_minor_counselling_needs_guardian_consent_and_assent(self):
        student = self.client("minor.student@test.local")
        record = self.submit(
            student,
            service_type="Counseling Appointment",
            concern="Minor counselling " + _tag(),
        )
        staff = self.client("counselor.load@test.local")
        for _ in range(50):
            served = staff.post("/api/queue/call-next")
            if served.status_code != 200:
                break
            if served.get_json()["record"]["reference"] == record["reference"]:
                break
        blocked = staff.post(
            f"/api/requests/{record['reference']}/status", json={"status": "Scheduled"}
        )
        self.assertEqual(blocked.status_code, 409)
        self.assertIn("minor_consent_required", {item["code"] for item in blocked.get_json()["blockers"]})

        missing = staff.post(
            "/api/consents",
            json={
                "user_id": self.student["id"],
                "recipient": "Guidance Office",
                "scope": "minor-guardian",
                "expires_on": (date.today() + timedelta(days=30)).isoformat(),
            },
        )
        self.assertEqual(missing.status_code, 400)

        saved = student.post(
            "/api/consents",
            json={
                "recipient": "Guidance Office",
                "scope": "minor-guardian",
                "expires_on": (date.today() + timedelta(days=30)).isoformat(),
                "guardian_name": "Maria Dela Cruz",
                "student_assent": True,
            },
        )
        self.assertEqual(saved.status_code, 201, saved.get_data(as_text=True))
        allowed = staff.post(
            f"/api/requests/{record['reference']}/status", json={"status": "Scheduled"}
        )
        self.assertEqual(allowed.status_code, 200, allowed.get_data(as_text=True))

    # -- caseload ---------------------------------------------------------

    def test_caseload_ceiling_blocks_assignment_until_override(self):
        admin = self.client("admin.accounts@test.local")
        self.assertEqual(admin.post("/api/settings/caseload", json={"max": 1}).status_code, 200)

        student = self.client("adult.student@test.local")
        first = self.submit(student, concern="Load one " + _tag())
        second = self.submit(student, concern="Load two " + _tag())
        staff = self.client("counselor.load@test.local")

        assigned = staff.post(
            f"/api/requests/{first['reference']}/status",
            json={"status": "In Review", "counselor": "Counselor Load"},
        )
        self.assertEqual(assigned.status_code, 200, assigned.get_data(as_text=True))

        blocked = staff.post(
            f"/api/requests/{second['reference']}/status",
            json={"status": "In Review", "counselor": "Counselor Load"},
        )
        self.assertEqual(blocked.status_code, 409)
        self.assertIn("caseload_full", {item["code"] for item in blocked.get_json()["blockers"]})

        overridden = admin.post(
            f"/api/requests/{second['reference']}/status",
            json={"status": "In Review", "counselor": "Counselor Load", "override_reason": "Covering a leave"},
        )
        self.assertEqual(overridden.status_code, 200, overridden.get_data(as_text=True))
        self.assertEqual(admin.get("/api/caseload").get_json()["limit"], 1)
        admin.post("/api/settings/caseload", json={"max": 0})

    # -- certificate reissue ---------------------------------------------

    def test_reissue_links_to_the_revoked_original(self):
        student = self.client("adult.student@test.local")
        record = self.submit(student, concern="Reissue " + _tag())
        staff = self.client("counselor.load@test.local")
        self.finish(staff, record["reference"])
        staff.post(
            "/api/payments",
            json={"reference": record["reference"], "amount": 50, "method": "cash", "or_no": "OR-9001"},
        )
        serial = staff.post("/api/certificates", json={"reference": record["reference"]}).get_json()["serial"]

        missing_reason = staff.post(f"/api/certificates/{serial}/reissue", json={})
        self.assertEqual(missing_reason.status_code, 400)
        reissued = staff.post(
            f"/api/certificates/{serial}/reissue", json={"reason": "Wrong middle name"}
        )
        self.assertEqual(reissued.status_code, 201, reissued.get_data(as_text=True))
        new_serial = reissued.get_json()["serial"]
        self.assertNotEqual(new_serial, serial)

        public = app_module.app.test_client()
        self.assertFalse(public.get(f"/api/verify/{serial}").get_json()["valid"])
        self.assertTrue(public.get(f"/api/verify/{new_serial}").get_json()["valid"])

    # -- series occurrences ----------------------------------------------

    def test_series_materializes_and_cancels_one_occurrence(self):
        staff = self.client("counselor.load@test.local")
        student = self.client("adult.student@test.local")
        record = self.submit(student, concern="Series row " + _tag())
        created = staff.post(
            "/api/series",
            json={
                "reference": record["reference"],
                "weekday": 0,
                "starts_on": "2026-12-14",
                "ends_on": "2026-12-31",
            },
        )
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        series_id = created.get_json()["id"]
        occurrences = staff.get(f"/api/series/{series_id}/occurrences").get_json()
        self.assertGreaterEqual(occurrences["count"], 2)

        changed = staff.post(
            f"/api/series/{series_id}/occurrence/2026-12-21", json={"action": "cancel"}
        )
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(changed.get_json()["status"], "cancelled")
        after = staff.get(f"/api/series/{series_id}/occurrences").get_json()["items"]
        statuses = {item["occurrence_date"]: item["status"] for item in after}
        self.assertEqual(statuses["2026-12-21"], "cancelled")
        self.assertEqual(statuses.get("2026-12-28"), "scheduled")

    # -- privacy, quick reference, SSO, incidents ------------------------

    def test_privacy_assessment_is_public_and_dated(self):
        anon = app_module.app.test_client()
        payload = anon.get("/api/privacy/assessment").get_json()
        self.assertIn("assessment_date", payload)
        self.assertGreaterEqual(len(payload["data_map"]), 4)
        page = anon.get("/privacy").get_data(as_text=True)
        self.assertIn("Impact assessment", page)

    def test_quick_reference_page_prints_the_role_routes(self):
        staff = self.client("counselor.load@test.local")
        page = staff.get("/quick-reference")
        self.assertEqual(page.status_code, 200)
        self.assertIn("/#casework", page.get_data(as_text=True))

    def test_sso_needs_the_secret_valid_signature_and_freshness(self):
        anon = app_module.app.test_client()
        os.environ.pop("GUIDANCE_SSO_SECRET", None)
        self.assertEqual(
            anon.post("/auth/sso", json={"email": "counselor.load@test.local", "role": "counselor"}).status_code,
            503,
        )

        secret = "sso-test-secret"
        os.environ["GUIDANCE_SSO_SECRET"] = secret
        try:
            issued = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
            signature = hmac.new(
                secret.encode(), f"counselor.load@test.local|counselor|{issued}".encode(), hashlib.sha256
            ).hexdigest()
            bad = anon.post(
                "/auth/sso",
                json={
                    "email": "counselor.load@test.local",
                    "role": "counselor",
                    "issued_at": issued,
                    "signature": "0" * 64,
                },
            )
            self.assertEqual(bad.status_code, 401)

            stale = (datetime.now() - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%S")
            stale_sig = hmac.new(
                secret.encode(), f"counselor.load@test.local|counselor|{stale}".encode(), hashlib.sha256
            ).hexdigest()
            self.assertEqual(
                anon.post(
                    "/auth/sso",
                    json={
                        "email": "counselor.load@test.local",
                        "role": "counselor",
                        "issued_at": stale,
                        "signature": stale_sig,
                    },
                ).status_code,
                401,
            )

            ok = anon.post(
                "/auth/sso",
                json={
                    "email": "counselor.load@test.local",
                    "role": "counselor",
                    "issued_at": issued,
                    "signature": signature,
                },
            )
            self.assertEqual(ok.status_code, 200, ok.get_data(as_text=True))
            self.assertEqual(anon.get("/api/queue").status_code, 200)
        finally:
            os.environ.pop("GUIDANCE_SSO_SECRET", None)

    def test_incident_log_and_runbook_are_admin_only(self):
        counselor = self.client("counselor.load@test.local")
        self.assertEqual(counselor.get("/api/security/runbook").status_code, 403)

        admin = self.client("admin.accounts@test.local")
        runbook = admin.get("/api/security/runbook").get_json()
        self.assertEqual(len(runbook["stages"]), 5)

        bad = admin.post("/api/security/incidents", json={"stage": "panic", "owner": "x", "notes": "y"})
        self.assertEqual(bad.status_code, 400)
        logged = admin.post(
            "/api/security/incidents",
            json={"stage": "detect", "owner": "On-call admin", "notes": "Tabletop exercise"},
        )
        self.assertEqual(logged.status_code, 201, logged.get_data(as_text=True))
        listed = admin.get("/api/security/incidents").get_json()
        self.assertGreaterEqual(len(listed["items"]), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
