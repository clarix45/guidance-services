#!/usr/bin/env python3
"""Synthetic monitor for the critical guidance flow.

The monitor signs in as a dedicated test student, submits a routine request,
lets a counselor call it, schedules it, completes it, and asserts that the
student received the completion notification. Every step records latency.

Two ways to run it:

    # Against a deployed URL (writes test rows there; use a demo database)
    python tools/synthetic_monitor.py --base https://guidance-services.vercel.app

    # Offline proof that the monitor itself works: starts the app in a thread
    # on a throwaway database and runs the same HTTP flow
    python tools/synthetic_monitor.py --self-test

Exit code 1 means the flow failed; wire this into a 15-minute schedule.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STAFF_CODE = os.environ.get("GUIDANCE_STAFF_CODE", "2026")


class Session:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self.cookie = ""

    def call(self, method: str, path: str, payload: dict | None = None, timeout: float = 15.0):
        started = time.perf_counter()
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(
            self.base + path,
            data=body,
            method=method,
            headers={
                "Content-Type": "application/json",
                "Cookie": self.cookie,
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read().decode("utf-8")
                set_cookie = response.headers.get("Set-Cookie")
                if set_cookie:
                    self.cookie = set_cookie.split(";")[0]
                status = response.status
        except urllib.error.HTTPError as error:
            raw = error.read().decode("utf-8")
            status = error.code
        elapsed = time.perf_counter() - started
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            data = {"raw": raw[:120]}
        return status, data, elapsed


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the critical guidance flow end to end.")
    parser.add_argument("--base", default="")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--student", default="student@guidance.edu")
    parser.add_argument("--student-password", default="student123")
    parser.add_argument("--counselor", default="counselor@guidance.edu")
    parser.add_argument("--counselor-password", default="counselor123")
    args = parser.parse_args()

    server = None
    base = args.base
    if args.self_test:
        os.environ["GUIDANCE_DB"] = os.path.join(tempfile.mkdtemp(prefix="guidance-synthetic-"), "test.db")
        os.environ["GUIDANCE_SIGNUP_LIMIT"] = "1000"
        sys.path.insert(0, str(ROOT))
        from werkzeug.serving import make_server
        import app as app_module

        server = make_server("127.0.0.1", 5057, app_module.app, threaded=True)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = "http://127.0.0.1:5057"

    if not base:
        print("RESULT: BLOCKED — pass --base or --self-test")
        return 2

    student = Session(base)
    counselor = Session(base)
    steps = []

    def record(label: str, ok: bool, seconds: float, detail: str = "") -> None:
        steps.append({"step": label, "ok": ok, "seconds": round(seconds, 3), "detail": detail})
        print(f"{'PASS' if ok else 'FAIL'}  {label:<28} {seconds:6.3f}s  {detail}")

    status, data, seconds = student.call(
        "POST", "/auth/login", {"email": args.student, "password": args.student_password}
    )
    record("student login", status == 200, seconds, str(status))

    status, data, seconds = counselor.call(
        "POST",
        "/auth/login",
        {"email": args.counselor, "password": args.counselor_password, "access_code": STAFF_CODE},
    )
    record("counselor login", status == 200, seconds, str(status))

    concern = "Synthetic monitor " + uuid.uuid4().hex[:6]
    status, data, seconds = student.call(
        "POST",
        "/api/requests",
        {"service_type": "Good Moral Certificate", "concern": concern, "days_to_deadline": 7},
    )
    reference = (data.get("record") or {}).get("reference", "")
    record("submit request", status == 201 and bool(reference), seconds, reference or str(data)[:60])

    status, data, seconds = counselor.call("POST", "/api/queue/call-next")
    record("call next", status == 200, seconds, str((data.get("record") or {}).get("reference", "")))

    if reference:
        status, data, seconds = counselor.call(
            "POST",
            f"/api/requests/{reference}/status",
            {"status": "Scheduled", "scheduled_date": "2026-12-20", "scheduled_time": "09:00 AM"},
        )
        record("schedule request", status == 200, seconds, str(status))

        status, data, seconds = counselor.call(
            "POST", f"/api/requests/{reference}/status", {"status": "Completed"}
        )
        if status == 409:
            blockers = data.get("blockers") or []
            detail = blockers[0]["code"] if blockers else data.get("error", "")
            record("complete request", False, seconds, f"blocked: {detail}")
        else:
            record("complete request", status == 200, seconds, str(status))

        status, data, seconds = student.call("GET", "/api/notifications?limit=50")
        titles = [item.get("title", "") for item in (data.get("items") or [])]
        record("completion notification", "Request completed" in titles, seconds, f"{len(titles)} notices")

    failed = [step for step in steps if not step["ok"]]
    print("-" * 58)
    print(f"{len(steps) - len(failed)}/{len(steps)} steps passed")
    if server is not None:
        server.shutdown()
    if failed:
        print("RESULT: FAIL — " + failed[0]["step"])
        return 1
    print("RESULT: PASS — the critical flow works end to end")
    return 0


if __name__ == "__main__":
    sys.exit(main())
