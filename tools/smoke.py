#!/usr/bin/env python3
"""Live smoke test: boots the real Flask app on a throwaway database.

It logs in as each role, walks one request through the whole workflow, and
prints the HTTP status of every step so the run is auditable.

    python tools/smoke.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ["GUIDANCE_DB"] = os.path.join(tempfile.mkdtemp(prefix="gs-smoke-"), "smoke.db")
os.environ.setdefault("FLASK_SECRET_KEY", "smoke-secret")

import app as app_module  # noqa: E402
import database as db  # noqa: E402

RESULTS: list[tuple[str, str, int]] = []


def check(label: str, response, expected: int = 200) -> None:
    RESULTS.append((label, "PASS" if response.status_code == expected else "FAIL", response.status_code))


def login(email: str, password: str, code: str = ""):
    client = app_module.app.test_client()
    payload = {"email": email, "password": password}
    if code:
        payload["access_code"] = code
    response = client.post("/auth/login", json=payload)
    check(f"login {email}", response, 200)
    return client


def main() -> int:
    app_module.app.config.update(TESTING=True)

    anon = app_module.app.test_client()
    check("GET /login", anon.get("/login"))
    check("POST /auth/login admin without code", anon.post(
        "/auth/login", json={"email": "admin", "password": "admin123"}), 401)
    check("POST /auth/login admin wrong code", anon.post(
        "/auth/login", json={"email": "admin", "password": "admin123", "access_code": "0000"}), 401)
    check("GET /signup", anon.get("/signup"))
    check("GET /api/public/notices", anon.get("/api/public/notices"))
    check("GET / (signed out redirects)", anon.get("/"), 302)
    check("GET /api/state (signed out)", anon.get("/api/state"), 401)
    logo = anon.get("/static/logo.svg")
    check("GET /static/logo.svg", logo)
    boot = anon.get("/static/boot.js")
    check("GET /static/boot.js", boot)
    page = anon.get("/login").get_data(as_text=True)
    RESULTS.append(("boot screen markup", "PASS" if "boot-screen" in page else "FAIL", 200))
    RESULTS.append(("logo referenced", "PASS" if "logo" in page else "FAIL", 200))

    student = login("student@guidance.edu", "student123")
    counselor = login("counselor@guidance.edu", "counselor123", "2026")
    admin = login("admin@guidance.edu", "admin123", "2026")
    guardian = login("guardian@guidance.edu", "guardian123")

    check("GET / as student", student.get("/"))
    check("GET / as counselor", counselor.get("/"))
    check("GET / as admin", admin.get("/"))
    check("GET /api/notifications student", student.get("/api/notifications"))
    check("GET /api/dashboard student", student.get("/api/dashboard"))
    check("GET /api/export/requests.csv student", student.get("/api/export/requests.csv"))

    created = student.post(
        "/api/requests",
        json={
            "service_type": "Counseling Appointment",
            "concern": "Feeling overwhelmed with requirements this week.",
            "days_to_deadline": 1,
            "crisis_flag": True,
        },
    )
    check("POST /api/requests (crisis)", created, 201)
    record = created.get_json()["record"]
    reference = record["reference"]
    RESULTS.append(
        ("triage -> priority 1", "PASS" if record["priority_level"] == 1 else "FAIL", 200)
    )

    check("GET /api/queue", counselor.get("/api/queue"))
    served = counselor.post("/api/queue/call-next")
    check("POST /api/queue/call-next", served)
    RESULTS.append(
        ("served the crisis request", "PASS" if served.get_json()["record"]["reference"] == reference else "FAIL", 200)
    )

    check(
        "POST status -> Scheduled",
        counselor.post(
            f"/api/requests/{reference}/status",
            json={"status": "Scheduled", "scheduled_date": "2026-12-20", "scheduled_time": "09:00 AM"},
        ),
    )
    check(
        "POST status -> Completed without a safety plan",
        counselor.post(f"/api/requests/{reference}/status", json={"status": "Completed"}),
        409,
    )
    check(
        "POST risk assessment",
        counselor.post(
            f"/api/cases/{reference}/risk",
            json={
                "risk_level": "moderate",
                "protective": "Family and friends",
                "actions": "Safety plan agreed, follow-up booked",
                "contacted": "Guidance office",
                "follow_up_date": "2026-12-18",
                "supervisor": "Guidance Director",
            },
        ),
        201,
    )
    check(
        "POST status -> Completed after the plan",
        counselor.post(f"/api/requests/{reference}/status", json={"status": "Completed"}),
    )

    feed = student.get("/api/notifications?limit=50").get_json()
    titles = [item["title"] for item in feed["items"]]
    RESULTS.append(("student got completion notice", "PASS" if "Request completed" in titles else "FAIL", 200))

    check("GET /api/search", counselor.get(f"/api/search?q={reference}"))
    check("GET /api/summary", counselor.get("/api/summary"))
    check("GET /api/benchmark", admin.get("/api/benchmark"))
    check("GET /api/dashboard admin", admin.get("/api/dashboard"))
    check("GET /api/export/requests.csv admin", admin.get("/api/export/requests.csv"))
    check("GET /monitor", anon.get("/monitor"))
    check("GET /api/public/queue", anon.get("/api/public/queue"))
    check("GET /api/requests/<ref>/timeline", admin.get(
        f"/api/requests/{created.get_json()['record']['reference']}/timeline"))
    check("GET /api/audit", admin.get("/api/audit"))
    check("GET /api/cases/<ref>", counselor.get(f"/api/cases/{reference}"))
    check("GET /api/fees", student.get("/api/fees"))
    check("GET /api/status", anon.get("/api/status"))
    check("GET /verify", anon.get("/verify"))
    check("GET /kiosk", anon.get("/kiosk"))
    check("GET /status", anon.get("/status"))
    check("GET /api/privacy/assessment", anon.get("/api/privacy/assessment"))
    check("GET /forgot", anon.get("/forgot"))
    check("GET /reset", anon.get("/reset"))
    check("GET /verify-email", anon.get("/verify-email"))
    check("GET /api/auth/status student", student.get("/api/auth/status"))
    check("GET /api/csrf student", student.get("/api/csrf"))
    check("GET /api/approvals counselor", counselor.get("/api/approvals"))
    check("GET /api/calendar counselor", counselor.get("/api/calendar"))
    check("GET /api/outbox admin", admin.get("/api/outbox"))
    check("student blocked from calendar", student.get("/api/calendar"), 403)
    check("GET /api/admin/users admin", admin.get("/api/admin/users"))
    check("counselor blocked from users", counselor.get("/api/admin/users"), 403)
    check("GET /api/certificates student", student.get("/api/certificates"))
    check("POST bulk empty guarded", counselor.post("/api/certificates/bulk", json={"references": []}), 400)
    check("GET /api/admin/api-keys admin", admin.get("/api/admin/api-keys"))
    check("counselor blocked from api-keys", counselor.get("/api/admin/api-keys"), 403)
    check("GET /api/admin/webhooks admin", admin.get("/api/admin/webhooks"))
    check("GET /api/v1/requests without key", anon.get("/api/v1/requests"), 401)
    check("GET /static/manifest.webmanifest", anon.get("/static/manifest.webmanifest"))
    check("GET /static/sw.js", anon.get("/static/sw.js"))
    check("GET /api/i18n student", student.get("/api/i18n"))
    check("GET /api/settings/public", anon.get("/api/settings/public"))
    check("GET /api/admin/settings admin", admin.get("/api/admin/settings"))
    check("counselor blocked from settings", counselor.get("/api/admin/settings"), 403)
    check("GET /guardian", guardian.get("/guardian"))
    check("GET /api/guardian/overview", guardian.get("/api/guardian/overview"))
    check("GET /api/profile student", student.get("/api/profile"))
    check("GET /quick-reference counselor", counselor.get("/quick-reference"))
    check("GET /api/caseload counselor", counselor.get("/api/caseload"))
    check("GET /api/security/runbook admin", admin.get("/api/security/runbook"))
    check("student blocked from queue", student.get("/api/queue"), 403)

    width = max(len(label) for label, _, _ in RESULTS) + 2
    print(f"{'step'.ljust(width)}result  http")
    print("-" * (width + 14))
    failures = 0
    for label, verdict, code in RESULTS:
        if verdict == "FAIL":
            failures += 1
        print(f"{label.ljust(width)}{verdict:<8}{code}")
    print("-" * (width + 14))
    print(f"{len(RESULTS)} checks, {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
