#!/usr/bin/env python3
"""Deliver queued email and SMS messages.

Run this every minute from cron (or call ``POST /api/outbox/flush`` as an
administrator). With no provider configured the messages stay queued and the
script says so; with ``GUIDANCE_OUTBOX_DRY_RUN=1`` it records them as sent.

    python tools/send_outbox.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app as app_module  # noqa: E402  (initialises the schema)
import comms  # noqa: E402


def main() -> int:
    result = comms.deliver(limit=100)
    print(
        f"sent={result['sent']} queued={result['queued']} failed={result['failed']}"
    )
    if result["queued"] and not os.environ.get("SMTP_HOST") and not os.environ.get("GUIDANCE_SMS_WEBHOOK"):
        print("note: no provider configured; messages stay queued for a later run")
    return 0 if result["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
