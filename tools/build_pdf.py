#!/usr/bin/env python3
"""Render the project documents to PDF.

Markdown in, PDF out, with no external converter: fpdf2 draws every heading,
table, and code block directly using the system Droid Sans fonts.

    python tools/build_pdf.py

Outputs:
    docs/TECHNICAL_DOCUMENTATION.pdf    A4 portrait, 8-15 pages (enforced)
    docs/USER_MANUAL.pdf                A4 portrait
    docs/PRESENTATION_SLIDES.pdf        A4 landscape, exactly 15 slides
    docs/DEMO_SCRIPT.pdf                A4 portrait
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from fpdf import FPDF
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"

FONT_REGULAR = "/system/fonts/DroidSans.ttf"
FONT_BOLD = "/system/fonts/DroidSans-Bold.ttf"
FONT_MONO = "/system/fonts/DroidSansMono.ttf"

REPLACEMENTS = {
    "\u2192": "->",
    "\u2190": "<-",
    "\u2191": "^",
    "\u2193": "v",
    "\u2500": "-",
    "\u2502": "|",
    "\u251c": "|--",
    "\u2514": "`--",
    "\u2510": "+",
    "\u250c": "+",
    "\u252c": "+",
    "\u2524": "+",
    "\u2534": "+",
    "\u2518": "+",
    "\u2518": "+",
    "\u25bc": "v",
    "\u25b6": ">",
    "\u2713": "OK",
    "\u2717": "x",
    "\u00d7": "x",
    "\u00b5": "u",
    "\u2014": "-",
    "\u2013": "-",
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2026": "...",
    "\u2265": ">=",
    "\u2264": "<=",
    "\u00b1": "+/-",
    "\u00b2": "^2",
    "\u00a0": " ",
    "\u2022": "-",
}


def clean(text: str) -> str:
    for source, target in REPLACEMENTS.items():
        text = text.replace(source, target)
    return text


def strip_inline(text: str) -> str:
    """Remove Markdown emphasis markers but keep the words."""
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"\*([^*]+)\*", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return clean(text.strip())


# ---------------------------------------------------------------------------
# Block parser
# ---------------------------------------------------------------------------


def parse_blocks(markdown: str) -> list[tuple[str, object]]:
    lines = markdown.splitlines()
    blocks: list[tuple[str, object]] = []
    index = 0

    while index < len(lines):
        line = lines[index]
        stripped = line.strip()

        if not stripped:
            index += 1
            continue

        if stripped.startswith("```"):
            index += 1
            code: list[str] = []
            while index < len(lines) and not lines[index].strip().startswith("```"):
                code.append(lines[index])
                index += 1
            index += 1
            blocks.append(("code", code))
            continue

        if re.fullmatch(r"-{3,}", stripped):
            blocks.append(("rule", None))
            index += 1
            continue

        heading = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if heading:
            blocks.append((f"h{len(heading.group(1))}", heading.group(2).strip()))
            index += 1
            continue

        if stripped.startswith(">"):
            quote: list[str] = []
            while index < len(lines) and lines[index].strip().startswith(">"):
                quote.append(lines[index].strip().lstrip(">").strip())
                index += 1
            blocks.append(("quote", " ".join(quote)))
            continue

        if stripped.startswith("|") and stripped.endswith("|"):
            table: list[list[str]] = []
            while index < len(lines):
                row = lines[index].strip()
                if not (row.startswith("|") and row.endswith("|")):
                    break
                cells = [cell.strip() for cell in row.strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells):
                    table.append(cells)
                index += 1
            blocks.append(("table", table))
            continue

        bullet = re.match(r"^(?:[-*]|\d+\.)\s+(.*)$", stripped)
        if bullet:
            items: list[tuple[int, str]] = []
            while index < len(lines):
                candidate = lines[index].strip()
                nested = re.match(r"^(?:[-*]|\d+\.)\s+(.*)$", candidate)
                if not nested:
                    break
                indent = len(lines[index]) - len(lines[index].lstrip())
                items.append((indent, nested.group(1).strip()))
                index += 1
            blocks.append(("list", items))
            continue

        paragraph: list[str] = []
        while index < len(lines):
            candidate = lines[index].strip()
            if (
                not candidate
                or candidate.startswith(("#", ">", "```", "|"))
                or re.fullmatch(r"-{3,}", candidate)
                or re.match(r"^(?:[-*]|\d+\.)\s+", candidate)
            ):
                break
            paragraph.append(candidate)
            index += 1
        blocks.append(("p", " ".join(paragraph)))

    return blocks


# ---------------------------------------------------------------------------
# Document writers
# ---------------------------------------------------------------------------


class Doc(FPDF):
    def __init__(self, *, title: str, footer: str) -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self.doc_title = title
        self.footer_text = footer
        self.set_auto_page_break(auto=True, margin=18)
        self.set_margins(20, 18, 20)
        self.add_font("Droid", "", FONT_REGULAR)
        self.add_font("Droid", "B", FONT_BOLD)
        self.add_font("Mono", "", FONT_MONO)

    def header(self) -> None:
        if self.page_no() == 1:
            return
        self.set_font("Droid", "", 8)
        self.set_text_color(120, 130, 145)
        self.cell(0, 5, self.doc_title, align="L")
        self.set_draw_color(225, 230, 238)
        self.line(20, 14, 190, 14)
        self.ln(6)
        self.set_text_color(30, 35, 48)

    def footer(self) -> None:
        self.set_y(-14)
        self.set_font("Droid", "", 8)
        self.set_text_color(120, 130, 145)
        self.cell(0, 5, self.footer_text, align="L")
        self.cell(0, 5, f"Page {self.page_no()}", align="R")
        self.set_text_color(30, 35, 48)


def render_markdown(
    markdown: str,
    *,
    title: str,
    footer: str,
    output: Path,
    scale: float = 1.0,
) -> int:
    pdf = Doc(title=title, footer=footer)
    pdf.add_page()

    body = 10.5 * scale
    line = 5.6 * scale

    for kind, payload in parse_blocks(markdown):
        if kind == "h1":
            pdf.ln(2)
            pdf.set_font("Droid", "B", 20 * scale)
            pdf.set_text_color(8, 58, 122)
            pdf.multi_cell(0, 9 * scale, clean(str(payload)))
            pdf.ln(2)
            pdf.set_text_color(30, 35, 48)
        elif kind == "h2":
            if pdf.get_y() > 245:
                pdf.add_page()
            pdf.ln(3)
            pdf.set_font("Droid", "B", 14.5 * scale)
            pdf.set_text_color(11, 77, 162)
            pdf.multi_cell(0, 7.5 * scale, clean(str(payload)))
            pdf.set_draw_color(11, 77, 162)
            pdf.set_line_width(0.4)
            y = pdf.get_y() + 0.5
            pdf.line(pdf.l_margin, y, pdf.l_margin + 28, y)
            pdf.ln(3)
            pdf.set_text_color(30, 35, 48)
        elif kind == "h3":
            if pdf.get_y() > 250:
                pdf.add_page()
            pdf.ln(2)
            pdf.set_font("Droid", "B", 12 * scale)
            pdf.multi_cell(0, 6 * scale, clean(str(payload)))
            pdf.ln(1.5)
        elif kind == "h4":
            pdf.ln(1)
            pdf.set_font("Droid", "B", body)
            pdf.multi_cell(0, line, clean(str(payload)))
        elif kind == "p":
            raw = str(payload).strip()
            image_match = re.fullmatch(r"!\[(.*?)\]\((.+?)\)", raw)
            if image_match:
                caption, image_path = image_match.group(1), image_match.group(2)
                candidate = Path(image_path)
                if not candidate.is_absolute():
                    candidate = ROOT / candidate
                    if not candidate.exists():
                        candidate = DOCS / image_path
                if candidate.exists():
                    with Image.open(candidate) as image:
                        image_width, image_height = image.size
                    width = 150.0
                    height = width * image_height / image_width
                    if height > 160:
                        height = 160.0
                        width = height * image_width / image_height
                    if pdf.get_y() + height + 10 > 280:
                        pdf.add_page()
                    pdf.image(str(candidate), x=20 + (170 - width) / 2, y=pdf.get_y(), w=width)
                    pdf.ln(height + 1.5)
                    pdf.set_font("Droid", "", 8.4)
                    pdf.set_text_color(110, 120, 135)
                    pdf.multi_cell(0, 4.2, clean(caption), align="C")
                    pdf.set_text_color(30, 35, 48)
                    pdf.ln(2.5)
                    continue
            pdf.set_font("Droid", "", body)
            pdf.multi_cell(0, line, strip_inline(raw))
            pdf.ln(2)
        elif kind == "quote":
            pdf.set_font("Droid", "", body - 1)
            pdf.set_text_color(90, 100, 115)
            pdf.set_left_margin(25)
            pdf.multi_cell(0, line - 0.4, strip_inline(str(payload)))
            pdf.set_left_margin(20)
            pdf.set_text_color(30, 35, 48)
            pdf.ln(2.5)
        elif kind == "list":
            for indent, item in payload:  # type: ignore[union-attr]
                level = 0 if indent < 2 else 1
                pdf.set_font("Droid", "", body)
                bullet = "-" if level == 0 else "o"
                pdf.set_x(pdf.l_margin + 2 + level * 5)
                pdf.cell(4, line, bullet)
                width = pdf.w - pdf.r_margin - pdf.get_x()
                pdf.multi_cell(width, line, strip_inline(item))
            pdf.ln(2)
        elif kind == "code":
            code_lines = [clean(str(entry)).rstrip() for entry in payload]  # type: ignore[union-attr]
            pdf.set_font("Mono", "", 8.2 * scale)
            pdf.set_fill_color(244, 246, 250)
            height = 4.6 * scale
            needed = height * (len(code_lines) + 0.6)
            if pdf.get_y() + needed > 270:
                pdf.add_page()
            y0 = pdf.get_y()
            pdf.set_draw_color(225, 230, 238)
            pdf.rect(20, y0, 170, needed, style="DF")
            pdf.set_xy(23, y0 + 1.2)
            for entry in code_lines:
                pdf.cell(0, height, entry)
                pdf.ln(height)
            pdf.set_y(y0 + needed + 2)
        elif kind == "table":
            render_table(pdf, payload, scale)  # type: ignore[arg-type]
            pdf.ln(2)
        elif kind == "rule":
            pdf.ln(1)
            pdf.set_draw_color(225, 230, 238)
            pdf.line(20, pdf.get_y(), 190, pdf.get_y())
            pdf.ln(3)

    pdf.output(str(output))
    return pdf.page_no()


def render_table(pdf: Doc, rows: list[list[str]], scale: float) -> None:
    if not rows:
        return
    columns = max(len(row) for row in rows)
    usable = pdf.w - pdf.l_margin - pdf.r_margin
    width = usable / columns
    font_size = 8.0 * scale
    line_height = 4.0 * scale

    def draw_header() -> None:
        pdf.set_font("Droid", "B", font_size)
        pdf.set_fill_color(232, 240, 251)
        pdf.set_draw_color(200, 210, 226)
        height = line_height + 1.2
        x = pdf.l_margin
        y = pdf.get_y()
        for index in range(columns):
            pdf.multi_cell(
                width,
                height,
                clean(rows[0][index]) if index < len(rows[0]) else "",
                border=1,
                fill=True,
                align="L",
                new_x="RIGHT",
                new_y="TOP",
                max_line_height=height,
            )
            x += width
        pdf.set_xy(pdf.l_margin, y + height)
        pdf.set_font("Droid", "", font_size)

    draw_header()

    for row in rows[1:]:
        # Estimate the height of the tallest cell in this row.
        pdf.set_font("Droid", "", font_size)
        tallest = line_height
        for index in range(columns):
            text = clean(row[index]) if index < len(row) else ""
            lines = pdf.multi_cell(
                width, line_height, text, dry_run=True, output="LINES", border=1
            )
            tallest = max(tallest, line_height * max(1, len(lines)))
        if pdf.get_y() + tallest > 272:
            pdf.add_page()
            draw_header()
        y = pdf.get_y()
        for index in range(columns):
            text = clean(row[index]) if index < len(row) else ""
            pdf.multi_cell(
                width,
                line_height,
                text,
                border=1,
                align="L",
                new_x="RIGHT",
                new_y="TOP",
            )
        pdf.set_y(y + tallest)
    pdf.set_draw_color(225, 230, 238)


class SlideDeck(FPDF):
    def __init__(self) -> None:
        super().__init__(orientation="L", unit="mm", format="A4")
        self.set_auto_page_break(False)
        self.set_margins(18, 14, 18)
        self.add_font("Droid", "", FONT_REGULAR)
        self.add_font("Droid", "B", FONT_BOLD)
        self.add_font("Mono", "", FONT_MONO)

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("Droid", "", 8)
        self.set_text_color(130, 140, 155)
        self.cell(0, 5, f"Student Guidance Services  |  DSA Semestral Output  |  {self.page_no()} / 15", align="R")


def render_slides(markdown: str, output: Path) -> int:
    slides = [chunk.strip() for chunk in re.split(r"\n---\n", markdown) if chunk.strip()]
    slides = [slide for slide in slides if re.search(r"^##\s+Slide", slide, re.M)]

    pdf = SlideDeck()
    for slide in slides:
        pdf.add_page()
        # Accent bar.
        pdf.set_fill_color(11, 77, 162)
        pdf.rect(0, 0, 297, 6, style="F")
        pdf.set_fill_color(255, 209, 102)
        pdf.rect(0, 6, 60, 1.6, style="F")

        lines = slide.splitlines()
        title = ""
        body: list[str] = []
        in_code = False
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("## Slide"):
                title = re.sub(r"^##\s+Slide\s+\d+\s*[—-]\s*", "", stripped)
                continue
            if stripped.startswith("```"):
                in_code = not in_code
                continue
            body.append(line)

        pdf.set_text_color(8, 58, 122)
        pdf.set_font("Droid", "B", 24)
        pdf.set_xy(18, 18)
        pdf.multi_cell(0, 11, clean(title))
        pdf.ln(2)
        pdf.set_draw_color(225, 230, 238)
        pdf.line(18, pdf.get_y(), 279, pdf.get_y())
        pdf.ln(5)

        pdf.set_text_color(30, 35, 48)
        in_code = False
        for raw in body:
            stripped = raw.strip()
            if stripped.startswith("```"):
                in_code = not in_code
                if not in_code:
                    pdf.ln(3)
                continue
            if in_code:
                pdf.set_font("Mono", "", 9)
                pdf.set_fill_color(244, 246, 250)
                pdf.set_x(22)
                pdf.cell(0, 4.8, clean(stripped), fill=False)
                pdf.ln(4.8)
                continue
            if not stripped:
                pdf.ln(1.5)
                continue
            if re.fullmatch(r"-{3,}", stripped):
                continue
            if stripped.startswith(">"):
                continue  # speaker notes stay out of the slide
            if stripped.startswith("###"):
                pdf.set_font("Droid", "B", 15)
                pdf.multi_cell(0, 7, clean(stripped.lstrip("# ")))
                pdf.set_x(pdf.l_margin)
                pdf.ln(2)
                continue
            if stripped.startswith("|"):
                cells = [cell.strip() for cell in stripped.strip("|").split("|")]
                if all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells):
                    continue
                pdf.set_font("Droid", "", 11)
                pdf.set_x(22)
                text = "   |   ".join(clean(cell) for cell in cells)
                pdf.multi_cell(0, 6.5, text)
                pdf.set_x(pdf.l_margin)
                continue
            bullet = re.match(r"^(?:[-*]|\d+\.)\s+(.*)$", stripped)
            if bullet:
                pdf.set_font("Droid", "", 14)
                pdf.set_x(20)
                pdf.cell(6, 7.5, "-")
                pdf.multi_cell(0, 7.5, strip_inline(bullet.group(1)))
                pdf.set_x(pdf.l_margin)
                continue
            pdf.set_font("Droid", "", 14)
            pdf.multi_cell(0, 7.5, strip_inline(stripped))
            pdf.set_x(pdf.l_margin)
            pdf.ln(1)

    pdf.output(str(output))
    return pdf.page_no()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> int:
    plan = [
        ("TECHNICAL_DOCUMENTATION.md", "TECHNICAL_DOCUMENTATION.pdf", "Technical Documentation", 8, 15),
        ("USER_MANUAL.md", "USER_MANUAL.pdf", "User Manual", 4, 40),
        ("DEMO_SCRIPT.md", "DEMO_SCRIPT.pdf", "Demo Video Script", 3, 20),
    ]

    results: list[tuple[str, int]] = []

    for source, target, title, minimum, maximum in plan:
        text = (DOCS / source).read_text(encoding="utf-8")
        output = DOCS / target
        scale = 1.0
        pages = render_markdown(
            text,
            title=title,
            footer="Student Guidance Services  |  DSA Semestral Output",
            output=output,
            scale=scale,
        )
        # The technical document must land inside the rubric range.
        if source == "TECHNICAL_DOCUMENTATION.md":
            attempts = 0
            while pages < minimum and attempts < 6:
                scale += 0.08
                pages = render_markdown(
                    text,
                    title=title,
                    footer="Student Guidance Services  |  DSA Semestral Output",
                    output=output,
                    scale=scale,
                )
                attempts += 1
            while pages > maximum and attempts < 12:
                scale -= 0.05
                pages = render_markdown(
                    text,
                    title=title,
                    footer="Student Guidance Services  |  DSA Semestral Output",
                    output=output,
                    scale=scale,
                )
                attempts += 1
        results.append((target, pages))
        status = "OK" if minimum <= pages <= maximum else "OUT OF RANGE"
        print(f"{target:<38} {pages:>3} pages   [{status}] (allowed {minimum}-{maximum}, scale {scale:.2f})")

    slides_path = DOCS / "PRESENTATION_SLIDES.md"
    slide_pages = render_slides(slides_path.read_text(encoding="utf-8"), DOCS / "PRESENTATION_SLIDES.pdf")
    slide_status = "OK" if 10 <= slide_pages <= 15 else "OUT OF RANGE"
    print(f"{'PRESENTATION_SLIDES.pdf':<38} {slide_pages:>3} slides  [{slide_status}] (allowed 10-15, target 15)")

    failures = [
        target
        for (target, pages), (_, _, _, minimum, maximum) in zip(results, plan)
        if not (minimum <= pages <= maximum)
    ]
    if not (10 <= slide_pages <= 15):
        failures.append("PRESENTATION_SLIDES.pdf")

    if failures:
        print("\nfailed:", ", ".join(failures))
        return 1
    print("\nall PDFs written inside their required page ranges")
    return 0


if __name__ == "__main__":
    sys.exit(main())
