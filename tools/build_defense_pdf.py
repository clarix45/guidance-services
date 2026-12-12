#!/usr/bin/env python3
"""Build the 12-slide final oral defense deck (16:9) in the EnrollEase style.

No project-team names are drawn; the last slide leaves that space to the team.
"""

from __future__ import annotations

from pathlib import Path

from fpdf import FPDF

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"

FONT = "/system/fonts/DroidSans.ttf"
FONT_BOLD = "/system/fonts/DroidSans-Bold.ttf"

W, H = 338.67, 190.5
M = 24

NAVY = (16, 30, 60)
NAVY_SOFT = (24, 42, 78)
ORANGE = (230, 113, 37)
ORANGE_SOFT = (255, 243, 230)
BLUE = (37, 99, 235)
BLUE_SOFT = (232, 240, 251)
LIGHT = (244, 247, 251)
WHITE = (255, 255, 255)
INK = (15, 23, 42)
MUTED = (71, 85, 105)
LINE = (226, 232, 240)


class Deck(FPDF):
    def __init__(self) -> None:
        super().__init__(orientation="L", unit="mm", format=(H, W))
        self.set_auto_page_break(False)
        self.set_margins(0, 0, 0)
        self.add_font("Droid", "", FONT)
        self.add_font("Droid", "B", FONT_BOLD)


def bg(pdf: Deck, color=LIGHT) -> None:
    pdf.set_fill_color(*color)
    pdf.rect(0, 0, W, H, style="F")


def eyebrow(pdf: Deck, text: str, y: float = 18, x: float = M) -> None:
    pdf.set_xy(x, y)
    pdf.set_text_color(*ORANGE)
    pdf.set_font("Droid", "B", 8.5)
    try:
        pdf.set_char_spacing(1.3)
    except Exception:
        pass
    pdf.cell(0, 6, text.upper())
    try:
        pdf.set_char_spacing(0)
    except Exception:
        pass


def title(pdf: Deck, text: str, y: float = 26, size: float = 27) -> None:
    pdf.set_xy(M, y)
    pdf.set_text_color(*NAVY)
    pdf.set_font("Droid", "B", size)
    pdf.multi_cell(W - 2 * M, size * 0.42, text)


def body(pdf: Deck, x: float, y: float, w: float, text: str, size=10.5, color=INK,
         bold=False, line=1.5) -> None:
    pdf.set_xy(x, y)
    pdf.set_text_color(*color)
    pdf.set_font("Droid", "B" if bold else "", size)
    pdf.multi_cell(w, line, text)


def card(pdf: Deck, x: float, y: float, w: float, h: float, fill=WHITE) -> None:
    pdf.set_fill_color(*fill)
    pdf.set_draw_color(*LINE)
    pdf.set_line_width(0.3)
    pdf.rect(x, y, w, h, style="DF", round_corners=True, corner_radius=2.5)


def line(pdf: Deck, x1, y1, x2, y2, color=ORANGE, width=0.9) -> None:
    pdf.set_draw_color(*color)
    pdf.set_line_width(width)
    pdf.line(x1, y1, x2, y2)


# ---------------------------------------------------------------------------
# Simple line icons (no external image assets)
# ---------------------------------------------------------------------------


def icon_people(pdf: Deck, x: float, y: float, s: float, color=ORANGE) -> None:
    pdf.set_draw_color(*color)
    pdf.set_fill_color(*color)
    pdf.set_line_width(0.7)
    for cx, cy, size in ((0.18, 0.12, 0.15), (0.50, 0.06, 0.17), (0.82, 0.12, 0.15)):
        pdf.ellipse(x + s * (cx - size / 2), y + s * cy, s * size, s * size, style="F")
    for cx, cy, w, h in ((0.02, 0.34, 0.30, 0.38), (0.30, 0.28, 0.40, 0.46), (0.68, 0.34, 0.30, 0.38)):
        pdf.ellipse(x + s * cx, y + s * cy, s * w, s * h, style="F")


def icon_clock(pdf: Deck, x: float, y: float, s: float, color=ORANGE) -> None:
    pdf.set_draw_color(*color)
    pdf.set_line_width(0.8)
    pdf.ellipse(x + s * 0.06, y + s * 0.06, s * 0.82, s * 0.82)
    pdf.line(x + s * 0.47, y + s * 0.47, x + s * 0.47, y + s * 0.22)
    pdf.line(x + s * 0.47, y + s * 0.47, x + s * 0.68, y + s * 0.58)


def icon_document(pdf: Deck, x: float, y: float, s: float, color=ORANGE) -> None:
    pdf.set_draw_color(*color)
    pdf.set_fill_color(*color)
    pdf.set_line_width(0.7)
    pdf.rect(x + s * 0.18, y + s * 0.04, s * 0.60, s * 0.86, style="D", round_corners=True, corner_radius=1)
    pdf.polygon([(x + s * 0.60, y + s * 0.04), (x + s * 0.78, y + s * 0.24), (x + s * 0.60, y + s * 0.24)], style="F")
    for offset in (0.42, 0.56, 0.70):
        pdf.line(x + s * 0.30, y + s * offset, x + s * 0.64, y + s * offset)


def icon_cap(pdf: Deck, x: float, y: float, s: float, color=BLUE) -> None:
    pdf.set_draw_color(*color)
    pdf.set_fill_color(*color)
    pdf.set_line_width(0.7)
    pdf.polygon([(x + s * 0.50, y + s * 0.12), (x + s * 0.92, y + s * 0.34), (x + s * 0.50, y + s * 0.56), (x + s * 0.08, y + s * 0.34)], style="F")
    pdf.line(x + s * 0.22, y + s * 0.44, x + s * 0.22, y + s * 0.66)
    pdf.line(x + s * 0.78, y + s * 0.44, x + s * 0.78, y + s * 0.62)
    pdf.line(x + s * 0.22, y + s * 0.66, x + s * 0.50, y + s * 0.76)
    pdf.line(x + s * 0.50, y + s * 0.76, x + s * 0.78, y + s * 0.62)


def icon_shield(pdf: Deck, x: float, y: float, s: float, color=BLUE) -> None:
    pdf.set_draw_color(*color)
    pdf.set_fill_color(*color)
    pdf.set_line_width(0.7)
    pdf.polygon([(x + s * 0.50, y + s * 0.04), (x + s * 0.86, y + s * 0.20), (x + s * 0.80, y + s * 0.66), (x + s * 0.50, y + s * 0.92), (x + s * 0.20, y + s * 0.66), (x + s * 0.14, y + s * 0.20)], style="D")
    pdf.line(x + s * 0.34, y + s * 0.48, x + s * 0.46, y + s * 0.60)
    pdf.line(x + s * 0.46, y + s * 0.60, x + s * 0.68, y + s * 0.34)


def icon_laptop(pdf: Deck, x: float, y: float, s: float, color=BLUE) -> None:
    pdf.set_draw_color(*color)
    pdf.set_line_width(0.8)
    pdf.rect(x + s * 0.18, y + s * 0.14, s * 0.64, s * 0.44, style="D", round_corners=True, corner_radius=1)
    pdf.line(x + s * 0.08, y + s * 0.70, x + s * 0.92, y + s * 0.70)
    pdf.line(x + s * 0.32, y + s * 0.58, x + s * 0.32, y + s * 0.62)
    pdf.line(x + s * 0.68, y + s * 0.58, x + s * 0.68, y + s * 0.62)
    pdf.line(x + s * 0.32, y + s * 0.62, x + s * 0.68, y + s * 0.62)


def icon_server(pdf: Deck, x: float, y: float, s: float, color=BLUE) -> None:
    pdf.set_draw_color(*color)
    pdf.set_line_width(0.7)
    for offset in (0.10, 0.38, 0.66):
        pdf.rect(x + s * 0.14, y + s * offset, s * 0.72, s * 0.20, style="D", round_corners=True, corner_radius=1)
        pdf.set_fill_color(*color)
        pdf.ellipse(x + s * 0.22, y + s * (offset + 0.07), s * 0.06, s * 0.06, style="F")
        pdf.ellipse(x + s * 0.33, y + s * (offset + 0.07), s * 0.06, s * 0.06, style="F")


def icon_chip(pdf: Deck, x: float, y: float, s: float, color=ORANGE) -> None:
    pdf.set_draw_color(*color)
    pdf.set_fill_color(*color)
    pdf.set_line_width(0.7)
    pdf.rect(x + s * 0.22, y + s * 0.22, s * 0.56, s * 0.56, style="D", round_corners=True, corner_radius=1)
    for offset in (0.18, 0.34, 0.62, 0.78):
        pdf.line(x + s * offset, y + s * 0.14, x + s * offset, y + s * 0.22)
        pdf.line(x + s * offset, y + s * 0.78, x + s * offset, y + s * 0.86)
        pdf.line(x + s * 0.14, y + s * offset, x + s * 0.22, y + s * offset)
        pdf.line(x + s * 0.78, y + s * offset, x + s * 0.86, y + s * offset)


def icon_database(pdf: Deck, x: float, y: float, s: float, color=BLUE) -> None:
    pdf.set_draw_color(*color)
    pdf.set_line_width(0.7)
    for offset in (0.12, 0.40, 0.68):
        pdf.ellipse(x + s * 0.16, y + s * offset, s * 0.68, s * 0.20)
    pdf.line(x + s * 0.16, y + s * 0.22, x + s * 0.16, y + s * 0.78)
    pdf.line(x + s * 0.84, y + s * 0.22, x + s * 0.84, y + s * 0.78)


def icon_star(pdf: Deck, x: float, y: float, s: float, color=ORANGE) -> None:
    import math
    points = []
    for index in range(10):
        angle = -math.pi / 2 + index * math.pi / 5
        radius = s * 0.50 if index % 2 == 0 else s * 0.22
        points.append((x + s * 0.5 + radius * math.cos(angle), y + s * 0.5 + radius * math.sin(angle)))
    pdf.set_fill_color(*color)
    pdf.polygon(points, style="F")


def icon_check(pdf: Deck, x: float, y: float, s: float, color=ORANGE) -> None:
    pdf.set_draw_color(*color)
    pdf.set_line_width(1.0)
    pdf.line(x + s * 0.14, y + s * 0.52, x + s * 0.40, y + s * 0.78)
    pdf.line(x + s * 0.40, y + s * 0.78, x + s * 0.86, y + s * 0.22)


def icon_search(pdf: Deck, x: float, y: float, s: float, color=BLUE) -> None:
    pdf.set_draw_color(*color)
    pdf.set_line_width(0.9)
    pdf.ellipse(x + s * 0.14, y + s * 0.14, s * 0.50, s * 0.50)
    pdf.line(x + s * 0.58, y + s * 0.58, x + s * 0.88, y + s * 0.88)


def icon_sort(pdf: Deck, x: float, y: float, s: float, color=BLUE) -> None:
    pdf.set_draw_color(*color)
    pdf.set_line_width(0.9)
    for offset, height in ((0.22, 0.30), (0.44, 0.52), (0.66, 0.40)):
        pdf.line(x + s * offset, y + s * 0.84, x + s * offset, y + s * (0.84 - height))
    pdf.line(x + s * 0.14, y + s * 0.88, x + s * 0.86, y + s * 0.88)
    pdf.line(x + s * 0.72, y + s * 0.16, x + s * 0.88, y + s * 0.30)
    pdf.line(x + s * 0.88, y + s * 0.30, x + s * 0.72, y + s * 0.44)


def icon_calendar(pdf: Deck, x: float, y: float, s: float, color=ORANGE) -> None:
    pdf.set_draw_color(*color)
    pdf.set_line_width(0.7)
    pdf.rect(x + s * 0.12, y + s * 0.18, s * 0.76, s * 0.68, style="D", round_corners=True, corner_radius=1)
    pdf.line(x + s * 0.12, y + s * 0.36, x + s * 0.88, y + s * 0.36)
    pdf.line(x + s * 0.30, y + s * 0.10, x + s * 0.30, y + s * 0.24)
    pdf.line(x + s * 0.70, y + s * 0.10, x + s * 0.70, y + s * 0.24)


def icon_mail(pdf: Deck, x: float, y: float, s: float, color=ORANGE) -> None:
    pdf.set_draw_color(*color)
    pdf.set_line_width(0.7)
    pdf.rect(x + s * 0.10, y + s * 0.22, s * 0.80, s * 0.56, style="D", round_corners=True, corner_radius=1)
    pdf.line(x + s * 0.10, y + s * 0.24, x + s * 0.50, y + s * 0.54)
    pdf.line(x + s * 0.90, y + s * 0.24, x + s * 0.50, y + s * 0.54)


def icon_folder(pdf: Deck, x: float, y: float, s: float, color=BLUE) -> None:
    pdf.set_draw_color(*color)
    pdf.set_line_width(0.7)
    pdf.polygon([(x + s * 0.10, y + s * 0.24), (x + s * 0.42, y + s * 0.24), (x + s * 0.50, y + s * 0.34), (x + s * 0.90, y + s * 0.34), (x + s * 0.90, y + s * 0.78), (x + s * 0.10, y + s * 0.78)], style="D")


def icon_chart(pdf: Deck, x: float, y: float, s: float, color=BLUE) -> None:
    pdf.set_draw_color(*color)
    pdf.set_line_width(0.9)
    for offset, height in ((0.18, 0.26), (0.42, 0.50), (0.66, 0.36)):
        pdf.rect(x + s * offset, y + s * (0.82 - height), s * 0.16, s * height, style="F", round_corners=True, corner_radius=0.6)


def icon_globe(pdf: Deck, x: float, y: float, s: float, color=BLUE) -> None:
    pdf.set_draw_color(*color)
    pdf.set_line_width(0.7)
    pdf.ellipse(x + s * 0.10, y + s * 0.10, s * 0.80, s * 0.80)
    pdf.line(x + s * 0.10, y + s * 0.50, x + s * 0.90, y + s * 0.50)
    pdf.ellipse(x + s * 0.30, y + s * 0.10, s * 0.40, s * 0.80)


# ---------------------------------------------------------------------------
# Slides
# ---------------------------------------------------------------------------


def slide_1(pdf: Deck) -> None:
    bg(pdf, NAVY)
    pdf.set_fill_color(*ORANGE)
    pdf.ellipse(M, 34, 14, 14, style="F")
    pdf.set_xy(M, 37)
    pdf.set_text_color(*WHITE)
    pdf.set_font("Droid", "B", 9)
    pdf.cell(14, 8, "GS", align="C")

    eyebrow(pdf, "DATA STRUCTURES & ALGORITHMS  •  FINAL ORAL DEFENSE", 37, M + 20)
    pdf.set_xy(M, 68)
    pdf.set_text_color(*WHITE)
    pdf.set_font("Droid", "B", 58)
    pdf.cell(0, 24, "Guidance Services")

    pdf.set_xy(M, 100)
    pdf.set_text_color(203, 213, 225)
    pdf.set_font("Droid", "", 20)
    pdf.multi_cell(260, 9, "Student Requests, Counselling Casework,\nand Certificate Release")

    line(pdf, M, 132, M + 20, 132, ORANGE, 1.2)
    body(pdf, M, 142, 240, "BSIS  •  AY 2026–2027", 11, (148, 163, 184))


def slide_2(pdf: Deck) -> None:
    bg(pdf)
    eyebrow(pdf, "01  •  PROBLEM CONTEXT")
    title(pdf, "Guidance Office Bottlenecks")
    items = [
        ("Long Physical Queues", "Students wait in line during enrollment and exam weeks.", icon_people),
        ("No Status Visibility", "Nothing tells a student that a request moved forward.", icon_clock),
        ("Paper Case Records", "Notes, referrals, and certificates sit in separate folders.", icon_document),
    ]
    for index, (heading, text, draw_icon) in enumerate(items):
        x = M + index * 100
        card(pdf, x, 75, 92, 74)
        draw_icon(pdf, x + 12, 86, 13)
        body(pdf, x + 12, 108, 68, heading, 13, NAVY, True, 6)
        body(pdf, x + 12, 121, 68, text, 9.5, MUTED, False, 4.8)


def slide_3(pdf: Deck) -> None:
    bg(pdf)
    eyebrow(pdf, "02  •  PROPOSED SOLUTION")
    title(pdf, "Role-Based Digital Workflow")
    columns = [
        (M, "Student Portal", "Submit a request, receive a queue number, track the status, and open My records.", icon_cap, BLUE, BLUE_SOFT),
        (M + 100, "Counsellor Console", "Work the queue, open the case file, clear the gates, and release documents.", icon_shield, ORANGE, ORANGE_SOFT),
        (M + 200, "Admin & Guardian", "Approve overrides, manage accounts, and give guardians a narrow read-only view.", icon_people, BLUE, BLUE_SOFT),
    ]
    for x, heading, text, draw_icon, icon_color, panel in columns:
        pdf.set_fill_color(*panel)
        pdf.rect(x, 72, 18, 18, style="F", round_corners=True, corner_radius=2)
        draw_icon(pdf, x + 3, 75, 12, icon_color)
        body(pdf, x, 100, 84, heading, 14, NAVY, True, 7)
        body(pdf, x, 116, 84, text, 9.8, MUTED, False, 4.8)
    for x in (M + 92, M + 192):
        pdf.set_draw_color(*LINE)
        pdf.set_line_width(0.3)
        pdf.line(x, 78, x, 146)


def slide_4(pdf: Deck) -> None:
    bg(pdf)
    eyebrow(pdf, "03  •  ARCHITECTURE")
    title(pdf, "End-to-End System Pipeline")
    boxes = [
        ("Web Frontend", "HTML / CSS / JS\nPWA + SVG charts", icon_laptop, BLUE, WHITE, NAVY),
        ("Flask Backend", "Routes, sessions\nrole gates, CSRF", icon_server, BLUE, WHITE, NAVY),
        ("Custom DSA Core", "Queue, Heap, Hash\nSort, Search, Triage", icon_chip, ORANGE, NAVY, WHITE),
        ("Storage & Logs", "SQLite records\naudit + access log", icon_database, BLUE, WHITE, NAVY),
    ]
    width, height, gap = 68, 66, 12
    for index, (heading, text, draw_icon, icon_color, fill, text_color) in enumerate(boxes):
        x = M + index * (width + gap)
        card(pdf, x, 78, width, height, fill)
        draw_icon(pdf, x + width / 2 - 6, 88, 12, icon_color)
        body(pdf, x + 4, 108, width - 8, heading, 11.5, text_color, True, 5.5)
        body(pdf, x + 4, 120, width - 8, text, 8.8, (203, 213, 225) if fill == NAVY else MUTED, False, 4.4)
        if index < 3:
            pdf.set_text_color(*MUTED)
            pdf.set_font("Droid", "B", 16)
            pdf.set_xy(x + width + 1, 108)
            pdf.cell(10, 8, ">", align="C")


def slide_5(pdf: Deck) -> None:
    bg(pdf)
    eyebrow(pdf, "04  •  CORE ENGINE")
    title(pdf, "3 Data Structures & 3 Algorithms")
    rows = [
        ("FIFO Queue", "Data Structure", "Routine lane arrival order", "O(1)", "O(n)"),
        ("Min-Heap", "Data Structure", "Urgent / elevated priority lane", "O(log n)", "O(n)"),
        ("Hash Table", "Data Structure", "Lookup by reference, queue, or ID", "O(1) avg", "O(n)"),
        ("Binary Search", "Algorithm", "Sorted key lookup", "O(log n)", "O(1)"),
        ("Merge Sort", "Algorithm", "Stable ordering and reports", "O(n log n)", "O(n)"),
        ("Decision Tree", "Algorithm", "Explainable triage path", "O(depth)", "O(1)"),
    ]
    x, y = M, 72
    widths = [62, 54, 110, 44, 24]
    pdf.set_fill_color(*NAVY)
    pdf.rect(x, y, sum(widths), 12, style="F")
    headers = ["Component", "Type", "System Role", "Time", "Space"]
    cx = x
    for width, header in zip(widths, headers):
        pdf.set_xy(cx + 3, y + 3)
        pdf.set_text_color(*WHITE)
        pdf.set_font("Droid", "B", 9.5)
        pdf.cell(width - 4, 6, header)
        cx += width
    for index, row in enumerate(rows):
        ry = y + 12 + index * 14
        pdf.set_fill_color(*(WHITE if index % 2 == 0 else (248, 250, 252)))
        pdf.rect(x, ry, sum(widths), 14, style="F")
        pdf.set_draw_color(*LINE)
        pdf.set_line_width(0.2)
        pdf.line(x, ry + 14, x + sum(widths), ry + 14)
        cx = x
        for width, value, bold, color in zip(
            widths, row,
            (True, False, False, True, False),
            (NAVY, MUTED, INK, ORANGE if index < 3 else BLUE, MUTED),
        ):
            pdf.set_xy(cx + 3, ry + 4)
            pdf.set_text_color(*color)
            pdf.set_font("Droid", "B" if bold else "", 9.4)
            pdf.cell(width - 4, 6, value)
            cx += width


def slide_6(pdf: Deck) -> None:
    bg(pdf)
    eyebrow(pdf, "05  •  QUEUE MECHANICS")
    title(pdf, "Dual-Lane Dispatch Architecture")
    card(pdf, M, 78, 140, 82, WHITE)
    body(pdf, M + 10, 88, 120, "O(1)  ENQUEUE / DEQUEUE", 9.5, BLUE, True, 5)
    body(pdf, M + 10, 98, 120, "Regular Lane: FIFO Queue", 16, NAVY, True, 8)
    checks = [
        "Strict fairness: first-come, first-served",
        "Constant time: head and tail pointers",
        "Standard pool: routine guidance requests",
    ]
    for index, text in enumerate(checks):
        icon_check(pdf, M + 11, 114 + index * 12, 7, ORANGE)
        body(pdf, M + 22, 113 + index * 12, 108, text, 9.5, INK, False, 4.6)

    pdf.set_fill_color(*NAVY)
    pdf.rect(M + 150, 78, 140, 82, style="F", round_corners=True, corner_radius=2.5)
    body(pdf, M + 160, 88, 120, "O(log n)  EXTRACT-MIN", 9.5, (251, 146, 60), True, 5)
    body(pdf, M + 160, 98, 120, "Priority Lane: Min-Heap", 16, WHITE, True, 8)
    stars = [
        "P1 Urgent: crisis or immediate safety",
        "P2 Elevated: referral or near deadline",
        "Tie-breaker: arrival sequence resolves equal ranks",
    ]
    for index, text in enumerate(stars):
        icon_star(pdf, M + 160, 113 + index * 12, 6, ORANGE)
        body(pdf, M + 168, 113 + index * 12, 110, text, 9.5, (226, 232, 240), False, 4.6)


def slide_7(pdf: Deck) -> None:
    bg(pdf)
    eyebrow(pdf, "06  •  SEARCH & REPORTING")
    title(pdf, "Eliminating Logbook Delays")
    pdf.set_fill_color(*ORANGE_SOFT)
    pdf.rect(M, 82, 140, 82, style="F", round_corners=True, corner_radius=2.5)
    pdf.set_xy(M, 90)
    pdf.set_text_color(*ORANGE)
    pdf.set_font("Droid", "B", 50)
    pdf.cell(140, 24, "O(1)", align="C")
    body(pdf, M + 10, 122, 120, "Hash Table Lookup", 15, NAVY, True, 6)
    body(pdf, M + 10, 134, 120, "Instant retrieval by reference, queue number, or student ID, with no O(n) scan.", 9.5, MUTED, False, 4.6)

    icon_search(pdf, M + 160, 86, 8, BLUE)
    body(pdf, M + 172, 84, 120, "Binary Search  •  O(log n)", 12, NAVY, True, 6)
    body(pdf, M + 172, 94, 120, "Halves a sorted key list per step for fast directory queries.", 9.3, MUTED, False, 4.4)

    icon_sort(pdf, M + 160, 112, 8, BLUE)
    body(pdf, M + 172, 110, 120, "Stable Merge Sort  •  O(n log n)", 12, NAVY, True, 6)
    body(pdf, M + 172, 120, 120, "Guarantees worst-case ordering for reports, exports, and audit timelines.", 9.3, MUTED, False, 4.4)


def slide_8(pdf: Deck) -> None:
    bg(pdf)
    eyebrow(pdf, "07  •  OPERATIONAL WORKFLOW")
    title(pdf, "From Request to Released Certificate")
    steps = [
        ("1", "Sign In & Request", "Choose a service and describe the concern.", NAVY),
        ("2", "Queue Number", "Receive a reference and a queue number.", NAVY),
        ("3", "Triage & Case File", "The decision tree sets the lane; the counselor opens the file.", NAVY),
        ("4", "Payment & Approval", "Collect a fee or route an override to an admin.", ORANGE),
        ("5", "Certificate & Verify", "Issue a serial, share with consent, verify publicly.", BLUE),
    ]
    width, gap = 54, 7
    for index, (number, heading, text, color) in enumerate(steps):
        x = M + index * (width + gap)
        card(pdf, x, 78, width, 74, WHITE)
        pdf.set_fill_color(*color)
        pdf.ellipse(x + 8, 87, 11, 11, style="F")
        pdf.set_xy(x + 8, 89)
        pdf.set_text_color(*WHITE)
        pdf.set_font("Droid", "B", 10)
        pdf.cell(11, 7, number, align="C")
        body(pdf, x + 6, 104, width - 12, heading, 10.5, NAVY, True, 4.8)
        body(pdf, x + 6, 122, width - 12, text, 8.6, MUTED, False, 4.1)


def slide_9(pdf: Deck) -> None:
    bg(pdf)
    eyebrow(pdf, "08  •  CAPABILITIES")
    title(pdf, "Built for Guidance Efficiency")
    cards = [
        (M, 78, "Casework Gates", "Risk plan, supervisor sign-off, and referral closure before a case can end.", icon_shield, ORANGE),
        (M + 150, 78, "Guardian Scope", "Appointments and released documents only; no notes or messages.", icon_people, BLUE),
        (M, 122, "Approvals & Audit", "Priority and fee overrides need a second decision; readers are logged.", icon_document, ORANGE),
        (M + 150, 122, "Bilingual & PWA", "English and Filipino labels; installable shell with an offline banner.", icon_globe, BLUE),
    ]
    for x, y, heading, text, draw_icon, color in cards:
        card(pdf, x, y, 140, 38, WHITE)
        draw_icon(pdf, x + 10, y + 10, 9, color)
        body(pdf, x + 24, y + 7, 108, heading, 12.5, NAVY, True, 5.6)
        body(pdf, x + 24, y + 18, 108, text, 8.7, MUTED, False, 4.2)


def slide_10(pdf: Deck) -> None:
    bg(pdf)
    eyebrow(pdf, "09  •  VERIFICATION & SCALE")
    title(pdf, "Testing & Empirical Validation")
    card(pdf, M, 78, 290, 58, WHITE)
    stats = [
        ("198", "Automated tests", NAVY),
        ("77", "Live smoke checks", ORANGE),
        ("p95", "Load under 500 ms", BLUE),
    ]
    for index, (number, label, color) in enumerate(stats):
        x = M + index * 96.6
        pdf.set_xy(x, 86)
        pdf.set_text_color(*color)
        pdf.set_font("Droid", "B", 38)
        pdf.cell(96, 18, number, align="C")
        body(pdf, x + 6, 108, 84, label, 9.5, MUTED, False, 4.5)
        if index < 2:
            pdf.set_draw_color(*LINE)
            pdf.set_line_width(0.3)
            pdf.line(x + 96.6, 86, x + 96.6, 126)
    icon_check(pdf, M + 2, 150, 6, BLUE)
    body(pdf, M + 11, 148, 132, "Unit tests: queue, heap, hash resize, sort, search, gates", 9.2, INK, False, 4.4)
    icon_check(pdf, M + 156, 150, 6, BLUE)
    body(pdf, M + 165, 148, 125, "Cloud live: Vercel + CI workflow; restore and staging drills", 9.2, INK, False, 4.4)


def slide_11(pdf: Deck) -> None:
    bg(pdf)
    eyebrow(pdf, "10  •  BOUNDARIES & INSIGHTS")
    title(pdf, "System Scope & Engineering Takeaways")
    pdf.set_fill_color(248, 250, 252)
    pdf.rect(M, 78, 140, 90, style="F", round_corners=True, corner_radius=2.5)
    pdf.rect(M + 150, 78, 140, 82, style="F", round_corners=True, corner_radius=2.5)
    body(pdf, M + 10, 86, 120, "Scope & Limitations", 15, NAVY, True, 7)
    left = [
        ("Focused domain:", " guidance requests, casework, certificates, and guardian access."),
        ("External systems:", " does not replace the school SIS, grading, or full accounting."),
        ("Privacy:", " role gates, consents, and an access log on every sensitive read."),
    ]
    for index, (label, text) in enumerate(left):
        body(pdf, M + 10, 100 + index * 17, 120, label, 9.3, NAVY, True, 4.4)
        body(pdf, M + 10, 105 + index * 17, 120, text, 9.3, MUTED, False, 4.4)
    body(pdf, M + 160, 86, 120, "Key DSA Reflection", 15, NAVY, True, 7)
    right = [
        ("Right tool fit:", " queue for fairness, heap for urgency, hash for speed."),
        ("Scalable design:", " constant and logarithmic operations prevent queue lag."),
        ("Real impact:", " theory removes the logbook wait and the missing-status visit."),
    ]
    for index, (label, text) in enumerate(right):
        body(pdf, M + 160, 100 + index * 17, 120, label, 9.3, NAVY, True, 4.4)
        body(pdf, M + 160, 105 + index * 17, 120, text, 9.3, MUTED, False, 4.4)


def slide_12(pdf: Deck) -> None:
    bg(pdf, NAVY)
    pdf.set_fill_color(*ORANGE)
    pdf.ellipse(W / 2 - 11, 46, 22, 22, style="F")
    pdf.set_xy(W / 2 - 11, 53)
    pdf.set_text_color(*WHITE)
    pdf.set_font("Droid", "B", 14)
    pdf.cell(22, 8, "GS", align="C")
    pdf.set_xy(0, 82)
    pdf.set_text_color(*WHITE)
    pdf.set_font("Droid", "B", 44)
    pdf.cell(W, 20, "Thank You", align="C")
    pdf.set_xy(0, 108)
    pdf.set_text_color(203, 213, 225)
    pdf.set_font("Droid", "", 13)
    pdf.cell(W, 8, "Student Guidance Services Management System", align="C")
    pdf.set_xy(0, 132)
    pdf.set_text_color(148, 163, 184)
    pdf.set_font("Droid", "", 11)
    pdf.cell(W, 6, "BSIS  •  AY 2026–2027", align="C")


def build() -> Path:
    pdf = Deck()
    for slide in (slide_1, slide_2, slide_3, slide_4, slide_5, slide_6, slide_7, slide_8, slide_9, slide_10, slide_11, slide_12):
        pdf.add_page()
        slide(pdf)
    output = DOCS / "FINAL-ORAL-DEFENSE.pdf"
    pdf.output(str(output))
    return output


if __name__ == "__main__":
    path = build()
    print(path)
