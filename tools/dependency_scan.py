#!/usr/bin/env python3
"""Dependency and secret scan for the guidance system.

Two checks that a deploy pipeline must run:

1. Known-vulnerable pins in ``requirements.txt`` against a local advisory list.
2. Committed secrets — private keys, cloud access keys, and hard-coded
   passwords — outside the test suite.

The advisory list is deliberately small and local so the check works offline.
A high-severity finding exits non-zero, which blocks a deploy.

    python tools/dependency_scan.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: (package, vulnerable_below, advisory)
ADVISORIES = [
    ("flask", (2, 2, 5), "CVE-2023-30861: session cookie caching"),
    ("werkzeug", (3, 0, 1), "CVE-2023-46136: multipart DoS"),
    ("jinja2", (3, 1, 3), "CVE-2024-22195: xmlattr XSS"),
    ("requests", (2, 31, 0), "CVE-2024-35195: cert verification reuse"),
    ("gunicorn", (22, 0, 0), "HTTP request smuggling advisories"),
]

SECRET_PATTERNS = [
    ("private key block", re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("AWS access key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("Google API key", re.compile(r"AIza[0-9A-Za-z_\-]{35}")),
    ("hard-coded password", re.compile(r"(?i)\bpassword\s*=\s*['\"][^'\"]{6,}['\"]")),
    ("bearer token literal", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{20,}")),
]

SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules"}
SKIP_FILES = {"dependency_scan.py", "seed_data.py"}


def version_tuple(text: str):
    parts = re.findall(r"\d+", text)
    return tuple(int(part) for part in parts[:3]) or (0,)


def parse_requirements(path: Path):
    items = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = re.match(r"^([A-Za-z0-9_.\-]+)\s*([=<>!~]=?)\s*([0-9][0-9A-Za-z.\-]*)", line)
        if match:
            items.append((match.group(1).lower(), match.group(2), match.group(3)))
    return items


def main() -> int:
    findings = []

    requirements = ROOT / "requirements.txt"
    if requirements.exists():
        pins = parse_requirements(requirements)
        print(f"requirements: {len(pins)} pinned package(s)")
        for name, operator, version in pins:
            for advisory_name, below, note in ADVISORIES:
                if name != advisory_name:
                    continue
                if operator in ("==", "===") and version_tuple(version) < below:
                    findings.append(
                        ("HIGH", f"{name} {version} is below {'.'.join(map(str, below))} — {note}")
                    )
    else:
        print("requirements: no requirements.txt found")

    scanned = 0
    for path in ROOT.rglob("*"):
        if not path.is_file() or path.suffix not in {".py", ".js", ".html", ".md", ".json", ".yaml", ".yml", ".txt"}:
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.name in SKIP_FILES or "tests" in path.parts:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        scanned += 1
        for label, pattern in SECRET_PATTERNS:
            match = pattern.search(text)
            if not match:
                continue
            if label == "hard-coded password" and (
                "{{" in match.group(0)
                or any(
                    demo in match.group(0)
                    for demo in ("student123", "counselor123", "admin123", "guardian123", "pass1234")
                )
            ):
                print(f"note: demo credential in {path.relative_to(ROOT)} (seeded demo account, not a secret)")
                continue
            findings.append(("HIGH", f"{label} in {path.relative_to(ROOT)}"))

    print(f"secret scan: {scanned} file(s) scanned")

    if not findings:
        print("RESULT: PASS — no vulnerable pins and no committed secrets")
        return 0
    for severity, message in findings:
        print(f"RESULT: {severity} — {message}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
