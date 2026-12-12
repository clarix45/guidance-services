#!/usr/bin/env python3
"""Build the one-page submission links sheet (Markdown + PDF).

The PDF mirrors the EnrollEase hand-in style: title block, repository links,
live deployment, demo accounts, architecture diagram, and a local quick start.
Every URL is a real clickable link in the PDF.

    python tools/build_submission_pdf.py
"""

from __future__ import annotations

from pathlib import Path

from fpdf import FPDF

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"

FONT_REGULAR = "/system/fonts/DroidSans.ttf"
FONT_BOLD = "/system/fonts/DroidSans-Bold.ttf"
FONT_MONO = "/system/fonts/DroidSansMono.ttf"

BLUE = (11, 77, 162)
BLUE_DARK = (8, 58, 122)
GRAY = (95, 105, 120)
LIGHT = (245, 247, 251)
ORANGE = (255, 209, 102)

GITHUB = "https://github.com/clarix45/guidance-services"
LIVE = "https://guidance-services.vercel.app"
COMMIT = "1e21ba8"


class Doc(FPDF):
    def __init__(self) -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self.set_auto_page_break(True, margin=18)
        self.set_margins(20, 18, 20)
        self.add_font("Droid", "", FONT_REGULAR)
        self.add_font("Droid", "B", FONT_BOLD)
        self.add_font("Mono", "", FONT_MONO)


def bars(pdf: Doc) -> None:
    pdf.set_fill_color(*BLUE)
    pdf.rect(0, 0, 210, 10, style="F")
    pdf.set_fill_color(*ORANGE)
    pdf.rect(0, 10, 62, 1.6, style="F")


def section(pdf: Doc, title: str) -> None:
    pdf.ln(5)
    pdf.set_text_color(*BLUE_DARK)
    pdf.set_font("Droid", "B", 13.5)
    pdf.cell(0, 8, title, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)


def label(pdf: Doc, text: str) -> None:
    pdf.set_text_color(*GRAY)
    pdf.set_font("Droid", "", 8.5)
    pdf.cell(0, 5, text, new_x="LMARGIN", new_y="NEXT")


def link(pdf: Doc, text: str, url: str, size: float = 9.5) -> None:
    pdf.set_text_color(*BLUE)
    pdf.set_font("Droid", "", size)
    pdf.cell(0, 5.4, text, link=url, new_x="LMARGIN", new_y="NEXT")


def note(pdf: Doc, text: str, color=GRAY) -> None:
    pdf.set_text_color(*color)
    pdf.set_font("Droid", "", 8)
    pdf.multi_cell(0, 4.2, text)
    pdf.ln(1)


def code_block(pdf: Doc, lines: list[str]) -> None:
    pdf.set_fill_color(*LIGHT)
    pdf.set_text_color(40, 48, 60)
    pdf.set_font("Mono", "", 8.6)
    width = pdf.w - pdf.l_margin - pdf.r_margin
    height = 4.8 * len(lines) + 5
    x, y = pdf.get_x(), pdf.get_y()
    pdf.rect(x, y, width, height, style="F")
    pdf.set_xy(x + 3, y + 2.5)
    for line in lines:
        pdf.cell(0, 4.8, line, new_x="LMARGIN", new_y="NEXT")
    pdf.set_y(y + height + 2)


def build() -> Path:
    pdf = Doc()
    pdf.add_page()
    bars(pdf)

    pdf.set_y(24)
    pdf.set_text_color(*BLUE_DARK)
    pdf.set_font("Droid", "B", 24)
    pdf.cell(0, 11, "Student Guidance Services", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(50, 60, 75)
    pdf.set_font("Droid", "", 11)
    pdf.cell(0, 6, "Guidance Services Management System", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(*GRAY)
    pdf.set_font("Droid", "", 9)
    pdf.cell(0, 5, "BSIS - Data Structures and Algorithms  |  AY 2025-2026 / 2026-2027",
             align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 5, "Card-MRI Development Institute, Inc. (CMDI)",
             align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    section(pdf, "1. Source Code Repository (with full commit history)")
    label(pdf, "GitHub repository")
    link(pdf, GITHUB, GITHUB)
    label(pdf, "README with setup instructions")
    link(pdf, f"{GITHUB}/blob/main/README.md", f"{GITHUB}/blob/main/README.md")
    label(pdf, "Commit history")
    link(pdf, f"{GITHUB}/commits/main", f"{GITHUB}/commits/main")
    note(pdf, "Branch main. The repository is PRIVATE: invite the instructor as a "
              "collaborator, or make it public before submitting.", (180, 83, 9))

    section(pdf, "2. Live Deployed App")
    label(pdf, "Login page")
    link(pdf, f"{LIVE}/login", f"{LIVE}/login")
    label(pdf, "Public lobby monitor")
    link(pdf, f"{LIVE}/monitor", f"{LIVE}/monitor")
    label(pdf, "Certificate verification")
    link(pdf, f"{LIVE}/verify", f"{LIVE}/verify")
    label(pdf, "Walk-in kiosk")
    link(pdf, f"{LIVE}/kiosk", f"{LIVE}/kiosk")
    label(pdf, "System status")
    link(pdf, f"{LIVE}/status", f"{LIVE}/status")
    pdf.ln(2)
    note(pdf, "Demo accounts (synthetic data only) - staff accounts also need the office code 2026:")
    pdf.set_font("Droid", "", 8.5)
    pdf.set_text_color(50, 60, 75)
    pdf.set_fill_color(*LIGHT)
    rows = [
        ("Student", "student", "student123", "-"),
        ("Counselor", "counselor", "counselor123", "2026"),
        ("Admin", "admin", "admin123", "2026"),
        ("Guardian", "guardian", "guardian123", "-"),
    ]
    for role, user, password, code in rows:
        pdf.cell(30, 6, role, border=1, fill=True)
        pdf.cell(42, 6, user, border=1, fill=True)
        pdf.cell(46, 6, password, border=1, fill=True)
        pdf.cell(22, 6, code, border=1, fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    note(pdf, "The Vercel demo uses /tmp SQLite and reseeds on a cold start. Run locally for the "
              "persistent copy; both use the same 500-record synthetic dataset.")

    pdf.add_page()
    bars(pdf)
    pdf.set_y(24)

    section(pdf, "3. Architecture Diagram")
    pdf.set_draw_color(190, 202, 220)
    pdf.set_fill_color(*LIGHT)
    pdf.set_text_color(40, 48, 60)
    pdf.set_font("Droid", "", 8.6)

    def box(x: float, y: float, w: float, h: float, text: str) -> None:
        pdf.rect(x, y, w, h, style="DF")
        pdf.set_xy(x + 1.5, y + 1.5)
        pdf.multi_cell(w - 3, 4.2, text, align="C")

    def arrow(x1: float, y1: float, x2: float, y2: float) -> None:
        pdf.set_draw_color(*BLUE)
        pdf.line(x1, y1, x2, y2)
        pdf.set_fill_color(*BLUE)
        pdf.circle(x2 - 1, y2 - 1, 1.1, style="F")

    box(45, 34, 120, 12, "Browser: student / counselor / admin / guardian")
    arrow(105, 46, 105, 55)
    box(25, 55, 160, 13, "Flask routes (app.py) - role gates, CSRF, security headers")
    arrow(60, 68, 45, 78)
    arrow(105, 68, 105, 78)
    arrow(150, 68, 165, 78)
    box(15, 78, 55, 20, "accounts / authx\nprofile, guardian, 2FA, reset, lockout")
    box(77, 78, 56, 20, "casework\nnotes, risk, referral, consent, money, certificates")
    box(140, 78, 55, 20, "comms / approvals\nintegrations, outbox, API keys, webhooks")
    arrow(42, 98, 70, 108)
    arrow(105, 98, 105, 108)
    arrow(167, 98, 140, 108)
    box(55, 108, 100, 14, "dsa_core + decision_tree\nFIFO, hash table, min-heap, merge sort, triage")
    arrow(105, 122, 105, 132)
    box(35, 132, 140, 14, "SQLite guidance.db + audit_log + access_log")
    pdf.set_y(154)
    note(pdf, "Full diagram and module responsibilities: docs/TECHNICAL_DOCUMENTATION.pdf, section 3.")

    section(pdf, "4. Quick Start (run locally)")
    code_block(pdf, [
        f"git clone {GITHUB}.git",
        "cd guidance-services",
        "python -m venv .venv",
        "source .venv/bin/activate",
        "pip install -r requirements.txt",
        "python app.py",
    ])
    note(pdf, "Then open http://127.0.0.1:5000. The SQLite file is created and seeded on first run.")

    section(pdf, "5. Documentation, Tests, and Quality")
    pdf.set_font("Droid", "", 8.6)
    pdf.set_text_color(50, 60, 75)
    pdf.multi_cell(0, 4.6,
        "Technical documentation (15 pp), user manual (10 pp), demo script (4 pp), and "
        "15 presentation slides are in the docs/ folder. The test suite is 198 checks plus "
        "77 live smoke checks, with accessibility, PWA, dependency, restore, synthetic, and "
        "load tools in tools/.")
    pdf.ln(1)
    code_block(pdf, [
        "python tests/test_api.py && python tools/smoke.py",
        "python tools/a11y_check.py && python tools/pwa_check.py",
        "python tools/load_test.py",
    ])

    output = DOCS / "SUBMISSION_LINKS.pdf"
    pdf.output(str(output))
    return output


def write_markdown() -> Path:
    text = f"""# Student Guidance Services

**Guidance Services Management System**
BSIS - Data Structures and Algorithms | AY 2025-2026 / 2026-2027
Card-MRI Development Institute, Inc. (CMDI)

## 1. Source Code Repository (with full commit history)

GitHub repository
{GITHUB}

README with setup instructions
{GITHUB}/blob/main/README.md

Commit history
{GITHUB}/commits/main

> Branch `main`. The repository is **private**: invite the instructor as a collaborator,
> or make it public before submitting.

## 2. Live Deployed App

Login page
{LIVE}/login

Public lobby monitor
{LIVE}/monitor

Certificate verification
{LIVE}/verify

Walk-in kiosk
{LIVE}/kiosk

System status
{LIVE}/status

Demo accounts (synthetic data only; staff accounts also need office code `2026`):

| Role | Login | Password | Code |
|---|---|---|---|
| Student | `student` | `student123` | - |
| Counselor | `counselor` | `counselor123` | `2026` |
| Admin | `admin` | `admin123` | `2026` |
| Guardian | `guardian` | `guardian123` | - |

> The Vercel demo uses `/tmp` SQLite and reseeds on a cold start. Run locally for the
> persistent copy; both use the same 500-record synthetic dataset.

## 3. Architecture Diagram

```
Browser: student / counselor / admin / guardian
                     |
                     v
Flask routes (app.py) - role gates, CSRF, security headers
        |                  |                   |
        v                  v                   v
accounts / authx     casework            comms / approvals
profile, guardian,   notes, risk,        integrations, outbox,
2FA, reset, lockout  referral, consent,  API keys, webhooks
                     money, certificates
        \\                  |                   /
         \\                 v                  /
          dsa_core + decision_tree
          FIFO, hash table, min-heap, merge sort, triage
                           |
                           v
          SQLite guidance.db + audit_log + access_log
```

Full diagram and module responsibilities: `docs/TECHNICAL_DOCUMENTATION.pdf`, section 3.

## 4. Quick Start (run locally)

```bash
git clone {GITHUB}.git
cd guidance-services
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Then open <http://127.0.0.1:5000>. The SQLite file is created and seeded on first run.

## 5. Documentation, Tests, and Quality

Technical documentation (15 pp), user manual (10 pp), demo script (4 pp), and 15
presentation slides are in `docs/`. The suite is **198 tests + 77 smoke checks**, with
accessibility, PWA, dependency, restore, synthetic, and load tools in `tools/`.

```bash
python tests/test_api.py
python tests/test_casework.py
python tests/test_accounts.py
python tools/smoke.py
python tools/a11y_check.py
python tools/pwa_check.py
python tools/load_test.py
```
"""
    output = DOCS / "SUBMISSION_LINKS.md"
    output.write_text(text, encoding="utf-8")
    return output


if __name__ == "__main__":
    md = write_markdown()
    pdf = build()
    print(f"wrote {md}")
    print(f"wrote {pdf}")
