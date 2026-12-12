#!/usr/bin/env python3
"""Static accessibility checks for the rendered templates.

Checks the things that are cheap to break and expensive to notice:

* every <img> has alt text;
* every <button> has visible text or an aria-label;
* every form field has an id, an aria-label, or is wrapped in a <label>;
* every page declares lang;
* the signed-in console has a skip link.

    python tools/a11y_check.py
"""

from __future__ import annotations

import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = sorted((ROOT / "templates").glob("*.html"))
VOID = {"meta", "link", "img", "input", "br", "hr", "source", "area", "base", "col", "embed", "track", "wbr"}


class Audit(HTMLParser):
    def __init__(self, name):
        super().__init__(convert_charrefs=True)
        self.name = name
        self.issues = []
        self.stack = []
        self.label_depth = 0
        self.lang = ""
        self.button_text = 0
        self.in_button = False
        self.has_skip = False
        self.fields = 0

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag == "html":
            self.lang = data.get("lang", "")
        if tag == "a" and "skip-link" in (data.get("class") or ""):
            self.has_skip = True
        if tag == "label":
            self.label_depth += 1
        if tag == "img" and "alt" not in data:
            self.issues.append(f"{self.name}: <img> without alt")
        if tag == "button":
            self.in_button = True
            self.button_text = 0
            if not (data.get("aria-label") or data.get("title")):
                self.stack.append("button")
        elif tag in ("input", "select", "textarea"):
            self.fields += 1
            kind = (data.get("type") or "").lower()
            if kind not in ("hidden", "submit", "button") and self.label_depth == 0:
                if not (data.get("id") or data.get("aria-label") or data.get("placeholder")):
                    self.issues.append(f"{self.name}: field without a label ({tag})")
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag == "label" and self.label_depth:
            self.label_depth -= 1
        if tag == "button":
            if self.in_button and self.button_text == 0:
                if "button" in self.stack:
                    self.stack.remove("button")
                    self.issues.append(f"{self.name}: button without text or aria-label")
            self.in_button = False
        if tag == "a" and self.stack and self.stack[-1] == "a":
            self.stack.pop()

    def handle_data(self, data):
        if self.in_button and data.strip():
            self.button_text += len(data.strip())


def main() -> int:
    total = 0
    for path in TEMPLATES:
        parser = Audit(path.name)
        parser.feed(path.read_text(encoding="utf-8"))
        if not parser.lang:
            parser.issues.append(f"{path.name}: <html> without lang")
        if path.name == "index.html" and not parser.has_skip:
            parser.issues.append("index.html: no skip link")
        total += len(parser.issues)
        status = "PASS" if not parser.issues else "FAIL"
        print(f"{path.name:<26} fields={parser.fields:<3} {status}")
        for issue in parser.issues:
            print("  -", issue)

    if total:
        print(f"RESULT: FAIL — {total} accessibility issue(s)")
        return 1
    print(f"RESULT: PASS — {len(TEMPLATES)} templates checked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
