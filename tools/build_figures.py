#!/usr/bin/env python3
"""Draw the technical-documentation figures as PNG files.

Two diagrams replace ASCII art in the PDF:

    docs/figures/architecture.png   three-layer architecture
    docs/figures/structures.png     FIFO queue, min-heap, chained hash table

Run with the PDF environment (Pillow is available there).
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

FONT = "/system/fonts/DroidSans.ttf"
FONT_BOLD = "/system/fonts/DroidSans-Bold.ttf"

BLUE = (11, 77, 162)
DARK = (8, 58, 122)
LIGHT = (232, 240, 251)
PALE = (247, 249, 252)
INK = (30, 38, 52)
GRAY = (100, 112, 130)
GOLD = (255, 209, 102)
WHITE = (255, 255, 255)


def font(size: int, bold: bool = False):
    return ImageFont.truetype(FONT_BOLD if bold else FONT, size)


def center(draw, box, text, size=26, bold=False, fill=INK, spacing=6):
    x0, y0, x1, y1 = box
    lines = text.split("\n")
    f = font(size, bold)
    heights = []
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=f)
        heights.append(bbox[3] - bbox[1])
    total = sum(heights) + spacing * (len(lines) - 1)
    y = (y0 + y1) / 2 - total / 2
    for line, height in zip(lines, heights):
        draw.text(((x0 + x1) / 2, y), line, font=f, fill=fill, anchor="ma")
        y += height + spacing


def box(draw, xy, fill=WHITE, outline=BLUE, width=3, radius=18):
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def arrow(draw, start, end, color=BLUE, width=5):
    draw.line([start, end], fill=color, width=width)
    x, y = end
    px, py = start
    if abs(y - py) >= abs(x - px):
        direction = 1 if y > py else -1
        draw.polygon([(x, y), (x - 11, y - 18 * direction), (x + 11, y - 18 * direction)], fill=color)
    else:
        direction = 1 if x > px else -1
        draw.polygon([(x, y), (x - 18 * direction, y - 11), (x - 18 * direction, y + 11)], fill=color)


def architecture():
    img = Image.new("RGB", (1600, 1040), PALE)
    d = ImageDraw.Draw(img)

    # Browser
    box(d, (360, 40, 1240, 160), fill=WHITE)
    center(d, (360, 40, 1240, 112), "Browser / installable PWA", 34, True, DARK)
    center(d, (360, 108, 1240, 160), "Student · Counselor · Admin · Guardian · Kiosk", 23, False, GRAY)
    arrow(d, (800, 160), (800, 215))

    # Flask
    box(d, (260, 215, 1340, 355), fill=LIGHT)
    center(d, (260, 225, 1340, 300), "Flask application  (app.py)", 33, True, DARK)
    center(d, (260, 295, 1340, 345), "sessions · role gates · CSRF · state machine · JSON API", 23, False, GRAY)

    # Module row
    modules = [
        (60, "accounts / authx", "profile · guardian\n2FA · reset · lockout"),
        (590, "casework", "notes · risk · referral\nconsent · money · documents"),
        (1120, "comms / approvals", "outbox · approvals\nAPI keys · webhooks"),
    ]
    for x, title, sub in modules:
        box(d, (x, 430, x + 420, 600), fill=WHITE)
        center(d, (x, 440, x + 420, 505), title, 25, True, BLUE)
        center(d, (x, 505, x + 420, 590), sub, 20, False, GRAY)
    arrow(d, (800, 355), (270, 430))
    arrow(d, (800, 355), (800, 430))
    arrow(d, (800, 355), (1330, 430))

    # DSA layer
    box(d, (210, 675, 1390, 815), fill=(255, 248, 225))
    center(d, (210, 685, 1390, 755), "Custom DSA layer", 31, True, (120, 78, 8))
    center(d, (210, 750, 1390, 805),
           "linked FIFO queue · chained hash table · binary min-heap · merge sort · binary search · decision tree",
           21, False, (100, 80, 40))
    arrow(d, (800, 600), (800, 675))

    # SQLite
    box(d, (400, 885, 1200, 1010), fill=WHITE)
    center(d, (400, 895, 1200, 960), "SQLite  guidance.db", 30, True, DARK)
    center(d, (400, 955, 1200, 1005), "requests · users · casework · payments · certificates · audit · access log",
           20, False, GRAY)
    arrow(d, (800, 815), (800, 885))

    path = OUT / "architecture.png"
    img.save(path)
    return path


def structures():
    img = Image.new("RGB", (1600, 760), PALE)
    d = ImageDraw.Draw(img)

    # Panel 1: FIFO
    box(d, (40, 30, 520, 730), fill=WHITE)
    center(d, (40, 45, 520, 105), "FIFO queue", 30, True, DARK)
    center(d, (40, 100, 520, 140), "routine lane · arrival order", 19, False, GRAY)
    for index, x in enumerate((80, 220, 360)):
        box(d, (x, 250, x + 110, 340), fill=LIGHT)
        center(d, (x, 250, x + 110, 340), f"R{index + 1}", 25, True, BLUE)
    arrow(d, (190, 295), (220, 295))
    arrow(d, (330, 295), (360, 295))
    d.text((70, 360), "head", font=font(20), fill=GRAY)
    d.text((430, 360), "tail", font=font(20), fill=GRAY)
    center(d, (50, 470, 510, 560), "enqueue  O(1)\ndequeue  O(1)", 24, False, INK, 10)
    center(d, (50, 600, 510, 700), "A Python list with pop(0)\nwould cost O(n) per dequeue.", 18, False, GRAY, 8)

    # Panel 2: min-heap
    box(d, (560, 30, 1040, 730), fill=WHITE)
    center(d, (560, 45, 1040, 105), "Binary min-heap", 30, True, DARK)
    center(d, (560, 100, 1040, 140), "priority lane · stable by arrival", 19, False, GRAY)
    nodes = {
        "root": ((800, 220), "P1"),
        "left": ((700, 340), "P1"),
        "right": ((900, 340), "P2"),
        "ll": ((640, 460), "P2"),
        "lr": ((760, 460), "P3"),
        "rl": ((860, 460), "P3"),
    }
    for key, ((x, y), label) in nodes.items():
        d.ellipse((x - 45, y - 45, x + 45, y + 45), fill=LIGHT, outline=BLUE, width=4)
        center(d, (x - 45, y - 45, x + 45, y + 45), label, 24, True, DARK)
    for a, b in (("root", "left"), ("root", "right"), ("left", "ll"), ("left", "lr"), ("right", "rl")):
        (x1, y1) = nodes[a][0]
        (x2, y2) = nodes[b][0]
        d.line([(x1, y1 + 40), (x2, y2 - 40)], fill=BLUE, width=4)
    center(d, (580, 540, 1020, 610), "insert  O(log n)\nextract-min  O(log n)", 24, False, INK, 10)
    center(d, (580, 630, 1020, 710), "Ties use arrival sequence, so equal\npriorities stay first-come, first-served.", 18, False, GRAY, 8)

    # Panel 3: hash table
    box(d, (1080, 30, 1560, 730), fill=WHITE)
    center(d, (1080, 45, 1560, 105), "Hash table", 30, True, DARK)
    center(d, (1080, 100, 1560, 140), "three indexes · separate chaining", 19, False, GRAY)
    for index, y in enumerate((210, 300, 390, 480, 570)):
        d.rectangle((1120, y, 1200, y + 55), fill=LIGHT, outline=BLUE, width=3)
        d.text((1135, y + 12), str(index), font=font(21), fill=DARK)
    chains = [
        (210, ["GR-2026-0007"]),
        (300, ["G-0007", "2025-0001"]),
        (390, []),
        (480, ["GR-2026-0012"]),
        (570, ["G-0012"]),
    ]
    for y, values in chains:
        x = 1210
        for value in values:
            d.rounded_rectangle((x, y, x + 160, y + 55), radius=10, fill=WHITE, outline=BLUE, width=2)
            center(d, (x, y, x + 160, y + 55), value, 15, False, INK)
            x += 170
    center(d, (1100, 630, 1540, 700), "lookup  O(1) average\nresize at load factor 0.75", 20, False, INK, 8)

    path = OUT / "structures.png"
    img.save(path)
    return path


if __name__ == "__main__":
    print(architecture())
    print(structures())
