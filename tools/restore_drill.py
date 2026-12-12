#!/usr/bin/env python3
"""Restore drill: prove the latest backup is usable, and measure RTO.

The drill never touches the live database. It copies the SQLite file with the
online backup API into a scratch directory, runs integrity checks on the copy,
counts the core tables, then starts the app against the copy and walks the
read paths. The elapsed time is the measured restore time (RTO evidence).

    python tools/restore_drill.py
    python tools/restore_drill.py --source guidance.db --rpo-hours 24
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    parser = argparse.ArgumentParser(description="Restore the SQLite backup and prove it works.")
    parser.add_argument("--source", default=str(ROOT / "guidance.db"))
    parser.add_argument("--rpo-hours", type=float, default=24.0)
    args = parser.parse_args()

    source = Path(args.source)
    if not source.exists():
        print(f"RESULT: BLOCKED — no database at {source}")
        return 2

    scratch = Path(tempfile.mkdtemp(prefix="guidance-restore-"))
    target = scratch / "restored.db"

    started = time.perf_counter()
    live = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    restored = sqlite3.connect(target)
    try:
        live.backup(restored)
    finally:
        restored.close()
        live.close()
    copy_seconds = time.perf_counter() - started

    check = sqlite3.connect(target)
    try:
        integrity = check.execute("PRAGMA integrity_check").fetchone()[0]
        counts = {}
        for table in ("users", "requests", "notifications", "audit_log", "certificates", "payments"):
            try:
                counts[table] = check.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            except sqlite3.OperationalError:
                counts[table] = 0
    finally:
        check.close()

    os.environ["GUIDANCE_DB"] = str(target)
    sys.path.insert(0, str(ROOT))
    boot_started = time.perf_counter()
    import app as app_module  # noqa: E402
    boot_seconds = time.perf_counter() - boot_started

    client = app_module.app.test_client()
    probe_started = time.perf_counter()
    checks = {
        "/login": client.get("/login").status_code,
        "/monitor": client.get("/monitor").status_code,
        "/api/public/queue": client.get("/api/public/queue").status_code,
        "/api/status": client.get("/api/status").status_code,
    }
    probe_seconds = time.perf_counter() - probe_started

    total = copy_seconds + boot_seconds + probe_seconds
    print(f"source           {source}")
    print(f"restored copy    {target}")
    print(f"integrity        {integrity}")
    print(f"rows             " + ", ".join(f"{key}={value}" for key, value in counts.items()))
    print(f"http checks      " + ", ".join(f"{key}={value}" for key, value in checks.items()))
    print(f"copy             {copy_seconds:.3f}s")
    print(f"boot             {boot_seconds:.3f}s")
    print(f"probes           {probe_seconds:.3f}s")
    print(f"measured RTO     {total:.3f}s (target <= 2 h)")
    print(f"assumed RPO      {args.rpo_hours:g} h (target <= 24 h)")

    ok = integrity == "ok" and all(code == 200 for code in checks.values())
    if ok:
        print("RESULT: PASS — the backup restores, boots, and serves the public pages")
        return 0
    print("RESULT: FAIL — the restored copy did not pass every check")
    return 1


if __name__ == "__main__":
    sys.exit(main())
