#!/usr/bin/env python3
"""Render docs/PROPOSAL.md to docs/PROPOSAL.pdf with the shared PDF renderer."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from build_pdf import render_markdown  # noqa: E402


def main() -> int:
    text = (ROOT / "docs" / "PROPOSAL.md").read_text(encoding="utf-8")
    pages = render_markdown(
        text,
        title="Project Proposal",
        footer="Student Guidance Services  |  DSA Project Proposal",
        output=ROOT / "docs" / "PROPOSAL.pdf",
    )
    print(f"PROPOSAL.pdf {pages} pages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
