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


def login(email: str, password: str):
    client = app_module.app.test_client()
    response = client.post("/auth/login", json={"email": email, "password": password})
    check(f"login {email}", response, 200)
    return client


def main() -> int:
    app_module.app.config.update(TESTING=True)

    anon = app_module.app.test_client()
    check("GET /login", anon.get("/login"))
    check("GET /signup", anon.get("/signup"))
    check("GET /api/public/notices", anon.get("/api/public/notices"))
    check("GET /api/prompts (signed out)", anon.get("/api/prompts"), 401)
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
    counselor = login("counselor@guidance.edu", "counselor123")
    admin = login("admin@guidance.edu", "admin123")

    check("GET / as student", student.get("/"))
    check("GET / as counselor", counselor.get("/"))
    check("GET / as admin", admin.get("/"))
    check("GET /api/notifications student", student.get("/api/notifications"))

    prompts = student.get("/api/prompts")
    check("GET /api/prompts", prompts)
    RESULTS.append(
        (
            "fifty reflection prompts",
            "PASS" if prompts.get_json().get("total") == 50 else "FAIL",
            200,
        )
    )
    shared = student.post(
        "/api/reflections",
        json={
            "prompt_id": "EM-01",
            "body": "Smoke test: naming a feeling instead of hiding it.",
            "share": True,
            "mood": "lighter",
        },
    )
    check("POST /api/reflections (shared)", shared, 201)
    check("GET /api/reflections as student", student.get("/api/reflections"))
    check("GET /api/reflections as counselor", counselor.get("/api/reflections"))

    signup = app_module.app.test_client().post(
        "/auth/signup",
        json={
            "full_name": "Smoke Student",
            "email": "smoke.student@guidance.edu",
            "student_id": "2026-9001",
            "program": "BSIS",
            "year_level": "1st Year",
            "password": "smoke1234",
            "confirm_password": "smoke1234",
        },
    )
    check("POST /auth/signup", signup, 201)
    RESULTS.append(
        (
            "signup lands as student",
            "PASS" if signup.get_json().get("user", {}).get("role") == "student" else "FAIL",
            201,
        )
    )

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
        "POST status -> Completed",
        counselor.post(f"/api/requests/{reference}/status", json={"status": "Completed"}),
    )

    feed = student.get("/api/notifications?limit=50").get_json()
    titles = [item["title"] for item in feed["items"]]
    RESULTS.append(("student got completion notice", "PASS" if "Request completed" in titles else "FAIL", 200))

    check("GET /api/search", counselor.get(f"/api/search?q={reference}"))
    check("GET /api/summary", counselor.get("/api/summary"))
    check("GET /api/benchmark", admin.get("/api/benchmark"))
    check("GET /api/audit", admin.get("/api/audit"))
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
