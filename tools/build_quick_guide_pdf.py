#!/usr/bin/env python3
"""Render the quick operational guide to docs/USER_MANUAL_QUICK.pdf."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from build_pdf import render_markdown  # noqa: E402


def main() -> int:
    text = (ROOT / "docs" / "USER_MANUAL_QUICK.md").read_text(encoding="utf-8")
    pages = render_markdown(
        text,
        title="User Manual & Operational Guide",
        footer="Student Guidance Services  |  User Manual & Operational Guide",
        output=ROOT / "docs" / "USER_MANUAL_QUICK.pdf",
    )
    print(f"USER_MANUAL_QUICK.pdf {pages} pages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
