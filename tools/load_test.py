#!/usr/bin/env python3
"""A small load test for the critical reads.

Seeds a throwaway database with the 500-record sample, starts the app on a
local port, and runs concurrent signed-in reads. The budget is a p95 under
500 ms on this machine; the report prints p50, p95, and the maximum so a
regression is visible even when the budget still passes.

    python tools/load_test.py
    python tools/load_test.py --requests 400 --workers 12
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a concurrent read load test.")
    parser.add_argument("--requests", type=int, default=240)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--budget-ms", type=float, default=500.0)
    args = parser.parse_args()

    os.environ["GUIDANCE_DB"] = os.path.join(tempfile.mkdtemp(prefix="guidance-load-"), "test.db")
    os.environ["GUIDANCE_SIGNUP_LIMIT"] = "1000"
    sys.path.insert(0, str(ROOT))

    import app as app_module
    import database as db
    from werkzeug.serving import make_server

    sample = ROOT / "data" / "sample_requests_500.csv"
    if sample.exists():
        db.load_sample_dataset(str(sample))

    server = make_server("127.0.0.1", 5059, app_module.app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = "http://127.0.0.1:5059"

    cookie = ""
    login = urllib.request.Request(
        base + "/auth/login",
        data=json.dumps(
            {"email": "counselor", "password": "counselor123", "access_code": "2026"}
        ).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(login, timeout=10) as response:
        cookie = (response.headers.get("Set-Cookie") or "").split(";")[0]
    if not cookie:
        print("RESULT: BLOCKED — could not sign in")
        server.shutdown()
        return 2

    paths = ["/api/state", "/api/requests?limit=50", "/api/dashboard", "/monitor"]
    latencies = []
    errors = []
    lock = threading.Lock()

    def worker(count: int):
        local = []
        local_errors = []
        for index in range(count):
            path = paths[index % len(paths)]
            started = time.perf_counter()
            try:
                req = urllib.request.Request(base + path, headers={"Cookie": cookie})
                with urllib.request.urlopen(req, timeout=15) as response:
                    response.read()
                    if response.status != 200:
                        local_errors.append(f"{path} -> {response.status}")
            except Exception as exc:
                local_errors.append(f"{path} -> {exc}")
            local.append((time.perf_counter() - started) * 1000)
        with lock:
            latencies.extend(local)
            errors.extend(local_errors)

    per_worker = max(1, args.requests // args.workers)
    started = time.perf_counter()
    threads = [threading.Thread(target=worker, args=(per_worker,)) for _ in range(args.workers)]
    for item in threads:
        item.start()
    for item in threads:
        item.join()
    elapsed = time.perf_counter() - started
    server.shutdown()

    if not latencies:
        print("RESULT: FAIL — no successful request")
        return 1
    ordered = sorted(latencies)
    p50 = statistics.median(ordered)
    p95 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))]
    maximum = ordered[-1]
    print(f"requests     {len(latencies)} across {args.workers} workers")
    print(f"elapsed      {elapsed:.2f}s ({len(latencies) / elapsed:.1f} req/s)")
    print(f"p50          {p50:.1f} ms")
    print(f"p95          {p95:.1f} ms")
    print(f"max          {maximum:.1f} ms")
    print(f"errors       {len(errors)}")
    if errors:
        for item in errors[:5]:
            print("  -", item)
    ok = not errors and p95 <= args.budget_ms
    print(
        f"RESULT: {'PASS' if ok else 'FAIL'} — p95 {p95:.1f} ms vs budget {args.budget_ms:.0f} ms"
    )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())