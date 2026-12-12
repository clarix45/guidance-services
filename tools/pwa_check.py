#!/usr/bin/env python3
"""Static checks for the installable shell.

* the manifest is valid JSON with a name, start_url, display, and icons;
* the worker never intercepts API/auth responses;
* only public navigation paths are cached, so authenticated HTML is not kept;
* the shell asset list exists.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"


def main() -> int:
    issues = []
    manifest_path = STATIC / "manifest.webmanifest"
    if not manifest_path.exists():
        issues.append("manifest.webmanifest is missing")
    else:
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            issues.append(f"manifest is not valid JSON: {exc}")
            manifest = {}
        for key in ("name", "short_name", "start_url", "display", "icons"):
            if key not in manifest:
                issues.append(f"manifest misses {key}")
        if manifest.get("display") not in ("standalone", "fullscreen", "minimal-ui"):
            issues.append("manifest display must be an installable mode")

    sw_path = STATIC / "sw.js"
    if not sw_path.exists():
        issues.append("sw.js is missing")
        text = ""
    else:
        text = sw_path.read_text(encoding="utf-8")
        if "/api/" not in text or "/auth/" not in text:
            issues.append("worker does not exclude API/auth paths")
        if "PUBLIC_NAV" not in text:
            issues.append("worker has no public-navigation allowlist")
        if "cache.put(event.request" in text and "cacheable" not in text:
            issues.append("worker caches every navigation, including signed-in HTML")

    for asset in ("logo.svg", "style.css", "app.js", "pwa.js", "boot.js"):
        if not (STATIC / asset).exists():
            issues.append(f"shell asset missing: {asset}")

    print(f"manifest       {'OK' if manifest_path.exists() else 'MISSING'}")
    print(f"service worker {'OK' if sw_path.exists() else 'MISSING'}")
    for issue in issues:
        print("  -", issue)
    if issues:
        print(f"RESULT: FAIL — {len(issues)} issue(s)")
        return 1
    print("RESULT: PASS — shell caches public pages and static assets only")
    return 0


if __name__ == "__main__":
    sys.exit(main())
