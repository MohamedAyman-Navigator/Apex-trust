"""Build the 15-slide management deck from docs/PRESENTATION_SLIDES.md and local screenshots."""

import re
from collections import Counter
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile

from lxml import html
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE, MSO_SHAPE_TYPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

DOCS = Path(__file__).resolve().parents[1] / "docs"
SOURCE = DOCS / "PRESENTATION_SLIDES.md"
OUTPUT = DOCS / "ApexTrust_Bank_Security_Presentation.pptx"
W, H = 13 + 1 / 3, 7.5
LEFT, RIGHT = 0.68, W - 0.68
FULL = RIGHT - LEFT
NAVY, BLUE, PANEL = "081C31", "102E47", "0E263E"
RULE, SUBTLE = "284960", "ABC5D4"
WHITE, MINT, GOLD = "F7FBFA", "71E3C5", "F1C171"
BODY, SEA, DEEP = "D1E1E9", "15596A", "124658"
SANS, SERIF = "Segoe UI", "Georgia"


@dataclass
class Brief:
    number: int
    title: str
    section: str
    lead: str
    tables: list[list[list[str]]]
    fields: dict[str, str]
    notes: str
    picture: str = ""
    alt: str = ""

    @property
    def table(self):
        return self.tables[0]

    @property
    def rows(self):
        return self.table[1:]


def read_briefs():
    briefs = []
    groups = re.split(r"(?m)^## (\d\d)\. (.+)$", SOURCE.read_text(encoding="utf-8"))[1:]
    for pos in range(0, len(groups), 3):
        count, title, text = groups[pos : pos + 3]
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        fields = dict(re.findall(r"(?m)^\*\*(.+?)\*\* (.+)$", text))
        tables = []
        for block in re.findall(r"(?m)(?:^\|.*\|[ \t]*(?:\n|$))+", text):
            data = [
                [field.strip() for field in line[1:-1].split("|")]
                for line in block.strip().splitlines()
                if not line.startswith("| ---")
            ]
            if len(data) < 2 or any(len(row) != len(data[0]) for row in data):
                raise ValueError(f"Invalid Markdown table on slide {count}")
            tables.append(data)
        if len(tables) != (2 if int(count) == 13 else 1):
            raise ValueError(f"Unexpected number of tables on slide {count}")
        image = re.search(r"!\[([^\]]+)\]\((media/[a-z]+\.png)\)", text)
        briefs.append(
            Brief(
                number=int(count),
                title=title,
                section=lines[0].strip("*"),
                lead=lines[1],
                tables=tables,
                fields=fields,
                notes=fields["Speaker notes"],
                picture=image[2] if image else "",
                alt=image[1] if image else "",
            )
        )
    if [b.number for b in briefs] != list(range(1, 16)):
        raise ValueError("Expected the 15 consecutive numbered sections in the slide source.")
    return briefs


def submission_links(brief):
    """Read the visible labels and link targets from the governance slide."""
    links = []
    for key, host in (("Repository", "github.com"), ("Recording", "drive.google.com")):
        link = re.fullmatch(r"\[([^]]+)\]\((https://[^\s)]+)\)", brief.fields[key])
        if not link or urlsplit(link[2]).netloc != host:
            raise ValueError(f"Check the {key} link on slide 14.")
        links.append((link[1], link[2]))
    return links


def check_submission(briefs):
    """Keep the roster, accountable owners and links in the three deliverables aligned."""
    team, evidence = briefs[1], briefs[13]
    if team.table[0] != ["Name", "Student ID", "Role"] or len(team.rows) != 6:
        raise ValueError("Slide 2 needs six team members with names, IDs and roles.")
    names, ids, roles = zip(*team.rows)
    if roles[0] != "Project Lead" or briefs[0].rows[-1] != [names[0], roles[0]]:
        raise ValueError("Use the same Project Lead name and title on the cover and in the roster.")
    if (len(set(names)) != 6 or len(set(ids)) != 6 or not all(roles)
            or not all(re.fullmatch("[0-9]{9}", number) for number in ids)):
        raise ValueError("Check the six unique names, nine-digit IDs and assigned roles.")
    if len(evidence.rows) != 7 or any(status != "Complete" for _, status, _ in evidence.rows):
        raise ValueError("Review the seven completed evidence records on slide 14.")
    if {owner for _, _, owner in evidence.rows} != set(names):
        raise ValueError("Use the official roster for the evidence owners.")
    roster = ["| " + " | ".join(row) + " |" for row in team.rows]
    for path in (DOCS.parent / "README.md", DOCS / "PROJECT_DOCUMENTATION.md"):
        text = path.read_text(encoding="utf-8")
        if any(text.count(row) != 1 for row in roster):
            raise ValueError(f"The roster in {path.name} differs from slide 2.")
        if any(f"]({url})" not in text for _, url in submission_links(evidence)):
            raise ValueError(f"The submission links in {path.name} differ from slide 14.")


def check_burp_counts(brief):
    """Check the Markdown totals against individual records in the two local HTML files."""
    paths = ["scans/before/burp_before.html", "scans/after/burp_after.html"]
    if re.findall(r"\[([^]]+)\]\(", brief.fields["Reports"]) != paths:
        raise ValueError("Slide 13 must cite both Burp reports.")
    levels = ["High", "Medium", "Low", "Informational", "Total"]
    if [row[0] for row in brief.rows] != levels:
        raise ValueError("Slide 13 must contain the four Burp severities and total.")
    for column, relative in enumerate(paths, 1):
        report = html.fromstring(
            (DOCS.parent / relative).read_bytes(), parser=html.HTMLParser(no_network=True)
        )
        issues = report.xpath('//table[@class="summary_table"]')
        ratings = Counter(
            issue.xpath("(.//tr)[1]/td[last()]")[0].text_content().strip() for issue in issues
        )
        actual = [ratings[key] for key in ("High", "Medium", "Low", "Information")]
        if sum(actual) != len(issues) or not issues:
            raise ValueError(f"Unexpected Burp report format in {relative}")
        if actual + [len(issues)] != [int(row[column]) for row in brief.rows]:
            raise ValueError(f"Slide 13 and {relative} disagree. Review the findings.")
    return paths


def color(value):
    return RGBColor.from_string(value)


def solid(fill, value):
    fill.solid()
    fill.fore_color.rgb = color(value)


def box(slide, x, y, w, h, fill, shape=MSO_SHAPE.RECTANGLE):
    obj = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    solid(obj.fill, fill)
    obj.line.fill.background()
    obj.shadow.inherit = False
    return obj


def line(slide, x1, y1, x2, y2, shade=RULE, weight=0.85):
    obj = slide.shapes.add_connector(
        MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2)
    )
    obj.line.color.rgb = color(shade)
    obj.line.width = Pt(weight)
    obj.shadow.inherit = False
    return obj


def type_style(p, size, shade, bold=False, face=SANS, align=PP_ALIGN.LEFT, italic=False):
    p.alignment = align
    p.space_after = p.space_before = Pt(0)
    p.line_spacing = 1.02
    p.font.name = face
    p.font.size = Pt(size)
    p.font.bold = bold
    p.font.italic = italic
    p.font.color.rgb = color(shade)


def label(
    slide,
    x,
    y,
    w,
    h,
    text,
    size=16,
    shade=WHITE,
    bold=False,
    face=SANS,
    align=PP_ALIGN.LEFT,
    wrap=True,
    top=False,
    italic=False,
):
    obj = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    obj.name = text[:48].replace("\n", " ")
    frame = obj.text_frame
    frame.clear()
    frame.auto_size = MSO_AUTO_SIZE.NONE
    frame.word_wrap = wrap
    frame.vertical_anchor = MSO_ANCHOR.TOP if top else MSO_ANCHOR.MIDDLE
    frame.margin_top = frame.margin_bottom = frame.margin_left = frame.margin_right = 0
    p = frame.paragraphs[0]
    p.text = text.replace("\n", "\v")
    type_style(p, size, shade, bold, face, align, italic)
    return obj


def mark(slide, x, y, size):
    box(slide, x, y, size, size * 0.88, MINT, MSO_SHAPE.ISOSCELES_TRIANGLE)
    box(
        slide,
        x + size * 0.21,
        y + size * 0.364,
        size * 0.58,
        size * 0.52,
        NAVY,
        MSO_SHAPE.ISOSCELES_TRIANGLE,
    )
    box(
        slide,
        x + size * 0.355,
        y + size * 0.615,
        size * 0.29,
        size * 0.265,
        GOLD,
        MSO_SHAPE.ISOSCELES_TRIANGLE,
    )


def mast(slide, brief):
    mark(slide, LEFT, 0.32, 0.32)
    label(slide, LEFT + 0.43, 0.25, 4.7, 0.38, "ApexTrust Bank", 16, WHITE, True, SERIF)
    label(
        slide,
        6.21,
        0.28,
        RIGHT - 6.21,
        0.32,
        brief.section.upper(),
        11,
        MINT,
        True,
        align=PP_ALIGN.RIGHT,
    )
    line(slide, LEFT, 0.77, RIGHT, 0.77)
    label(slide, LEFT, 0.94, FULL, 0.62, brief.title, 32, WHITE, face=SERIF, wrap=False)
    label(slide, LEFT, 1.64, FULL, 0.39, brief.lead, 16, BODY, wrap=False)


def footer(slide, number):
    line(slide, LEFT, 6.97, RIGHT, 6.97, RULE, 0.7)
    line(slide, LEFT, 6.97, LEFT + FULL * number / 15, 6.97, MINT, 1.2)
    label(
        slide, LEFT, 7.025, 7.8, 0.28, "DIGITAL BANKING     /     PRE-LAUNCH REVIEW", 9.5, SUBTLE, True
    )
    label(
        slide,
        10.75,
        7.02,
        RIGHT - 10.75,
        0.29,
        f"{number:02}    /    15",
        11,
        WHITE,
        True,
        align=PP_ALIGN.RIGHT,
    )


def screenshot(slide, brief, x, y, w):
    pic = slide.shapes.add_picture(str(DOCS / brief.picture), Inches(x), Inches(y), width=Inches(w))
    pic.name = brief.alt
    pic._element.nvPicPr.cNvPr.set("descr", brief.alt)
    return pic


def list_rows(slide, rows, x, y, w, step, body=15.5, title=18, numbered=True, offset=0):
    indent = 0.62 if numbered else 0
    for i, (name, detail) in enumerate(rows):
        top = y + step * i
        if i:
            line(slide, x, top - 0.06, x + w, top - 0.06)
        if numbered:
            label(slide, x, top + 0.035, 0.48, 0.34, f"{i + offset + 1:02}", 14.5, MINT, True)
        label(slide, x + indent, top, w - indent, 0.41, name, title, WHITE, True)
        label(slide, x + indent, top + 0.455, w - indent, step - 0.53, detail, body, BODY, top=True)


def cell_lines(cell, shade):
    # Override the default PowerPoint table style with fine, consistent separators.
    props = cell._tc.get_or_add_tcPr()
    for side in ("L", "R", "T", "B"):
        edge = OxmlElement("a:ln" + side)
        edge.set("w", "7900")
        paint = OxmlElement("a:solidFill")
        rgb = OxmlElement("a:srgbClr")
        rgb.set("val", shade)
        paint.append(rgb)
        edge.append(paint)
        props.insert(0, edge)


def table(
    slide, data, fractions, x=LEFT, y=2.32, w=FULL, h=4.21, size=15, numeric=False, highlight=False
):
    count, cols = len(data), len(fractions)
    assert len(data[0]) == cols and abs(sum(fractions) - 1) < 0.001
    obj = slide.shapes.add_table(count, cols, Inches(x), Inches(y), Inches(w), Inches(h))
    obj.name = " / ".join(data[0])
    grid = obj.table
    grid.first_row = True
    grid.horz_banding = False
    head = 0.55
    for col, ratio in enumerate(fractions):
        grid.columns[col].width = Inches(w * ratio)
    for row, values in enumerate(data):
        grid.rows[row].height = Inches(head if row == 0 else (h - head) / (count - 1))
        for col, value in enumerate(values):
            cell = grid.cell(row, col)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = cell.margin_right = Inches(0.155)
            cell.margin_top = cell.margin_bottom = Inches(0.025)
            cell.text_frame.word_wrap = True
            total = highlight and row == count - 1
            fill = DEEP if (row == 0 or total) else (PANEL if row % 2 else BLUE)
            solid(cell.fill, fill)
            cell_lines(cell, RULE)
            shade = MINT if row == 0 else (WHITE if col == 0 or total else BODY)
            if row and value in ("Critical", "Pending"):
                shade = GOLD
            elif row and value in ("Complete", "Yes", "6 of 6", "+$85.00"):
                shade = MINT
            p = cell.text_frame.paragraphs[0]
            p.text = value.upper() if row == 0 else value
            align = PP_ALIGN.RIGHT if numeric and col > 0 else PP_ALIGN.LEFT
            type_style(p, 12 if row == 0 else size, shade, row == 0 or col == 0 or total, SANS, align)
    return obj


def cover(slide, b):
    # All artwork is composed of editable PowerPoint shapes.
    mark(slide, LEFT, 0.55, 0.52)
    label(slide, LEFT + 0.7, 0.56, 4.4, 0.42, "DIGITAL BANKING", 14, MINT, True)
    line(slide, LEFT, 1.27, RIGHT, 1.27)
    label(slide, LEFT, 1.94, 7.9, 0.38, "PRE-LAUNCH SECURITY REVIEW", 14, GOLD, True)
    label(slide, LEFT - 0.04, 2.48, 8.3, 1.11, b.title, 54, WHITE, face=SERIF, wrap=False)
    label(slide, LEFT, 3.69, 7.85, 0.75, b.lead, 33, MINT, face=SERIF)
    line(slide, LEFT, 4.94, LEFT + 1, 4.94, GOLD, 2.8)
    label(slide, LEFT, 5.2, 7.8, 0.42, "   /   ".join(b.rows[0]), 16, BODY)
    label(slide, LEFT, 5.77, 7.8, 0.42, "   ·   ".join(b.rows[1]), 16, WHITE, True)
    # A rising sun behind the bank's geometric peak.
    box(slide, 9.68, 1.99, 2.32, 2.32, GOLD, MSO_SHAPE.OVAL)
    box(slide, 7.65, 2.44, 4.97, 3.92, BLUE, MSO_SHAPE.ISOSCELES_TRIANGLE)
    box(slide, 9.14, 3.64, 3.62, 2.72, DEEP, MSO_SHAPE.ISOSCELES_TRIANGLE)
    for i in range(13):
        d = i * 0.129
        line(slide, 7.67 + d, 6.36, 10.135, 2.44 + d * 1.58, MINT, 0.95)
        line(slide, 10.135, 2.44 + d * 1.58, 12.60 - d, 6.36, MINT, 0.95)
    box(slide, 9.70, 5.65, 0.87, 0.71, GOLD, MSO_SHAPE.ISOSCELES_TRIANGLE)


def team_roster(slide, b):
    grid = table(slide, b.table, [0.22, 0.16, 0.62], y=2.25, h=4.43, size=15.2).table
    for row in range(len(b.table)):
        paragraph = grid.cell(row, 1).text_frame.paragraphs[0]
        paragraph.alignment = PP_ALIGN.CENTER
        if row:
            paragraph.font.color.rgb = color(MINT)


def governance(slide, b):
    table(slide, b.table, [0.53, 0.17, 0.30], y=2.20, h=3.86, size=14.7)
    locations = [(LEFT, 7.82), (LEFT + 8.00, FULL - 8.00)]
    for (caption, url), (x, width) in zip(submission_links(b), locations):
        button = label(
            slide, x, 6.25, width, 0.55, caption, 13.5, MINT, True,
            align=PP_ALIGN.CENTER, wrap=False,
        )
        solid(button.fill, BLUE)
        button.click_action.hyperlink.address = url
        button._element.nvSpPr.cNvPr.set("descr", f"Open {caption}")
        line(slide, x, 6.80, x + width, 6.80, SEA, 1.2)


def architecture(slide, b):
    for i, (part, desc) in enumerate(b.rows):
        x = LEFT + 3.085 * i
        if i < 3:
            line(slide, x + 0.50, 2.82, x + 3.09, 2.82, SEA, 2)
        box(slide, x, 2.53, 0.58, 0.58, MINT if i != 3 else GOLD, MSO_SHAPE.OVAL)
        label(slide, x, 2.52, 0.58, 0.57, str(i + 1), 18, NAVY, True, align=PP_ALIGN.CENTER)
        label(slide, x, 3.28, 2.7, 0.53, part, 22, WHITE, True)
        label(slide, x, 3.96, 2.72, 1.03, desc, 16.5, BODY, top=True)
    box(slide, LEFT, 5.34, FULL, 1.13, BLUE)
    line(slide, 6.60, 5.55, 6.60, 6.26, RULE, 1)
    for x, title, detail, shade in [
        (1, "01   /   PROTOTYPE", "HTTP  5000     ·     baseline.sqlite3", GOLD),
        (6.94, "02   /   HARDENED", "HTTPS  8443     ·     bank.sqlite3", MINT),
    ]:
        label(slide, x, 5.47, 5.4, 0.32, title, 12, shade, True)
        label(slide, x, 5.86, 5.4, 0.43, detail, 17.5, WHITE)


def login_path(slide, b):
    list_rows(slide, b.rows, LEFT, 2.26, 7.32, 1.49, body=15.5, title=18)
    box(slide, 8.40, 2.29, 4.25, 4.39, PANEL)
    label(slide, 8.76, 2.50, 3.46, 0.36, "FAILURE LIMITS", 12, MINT, True)
    for i, (count, tag) in enumerate([("5", "per account"), ("15", "per IP address")]):
        y = 3.01 + i * 1.14
        label(slide, 8.73, y, 1.02, 0.86, count, 43, WHITE, face=SERIF)
        label(slide, 9.80, y + 0.16, 2.61, 0.68, tag, 16, BODY)
        line(slide, 8.76, y + 1.02, 12.26, y + 1.02)
    label(slide, 8.76, 5.50, 3.52, 0.35, "15-minute block", 18, GOLD, True)
    label(slide, 8.76, 5.99, 3.59, 0.42, "HTTP 429 with a wait time", 15, BODY)


def proof(slide, b):
    record = re.search(
        r"On (\d{1,2} [A-Za-z]+ \d{4}) all (\d+) cases passed, with no failures or skips", b.notes
    )
    if not record:
        raise ValueError("Confirm the recorded test date and result in the notes for slide 12.")
    date, count = record.groups()
    label(slide, LEFT, 2.45, 4.28, 1.15, f"{count} / {count}", 52, MINT, face=SERIF, wrap=False)
    label(slide, LEFT, 3.66, 3.92, 0.54, "automated cases passed", 17.5, WHITE, True)
    line(slide, LEFT, 4.56, 4.43, 4.56)
    label(slide, LEFT, 4.83, 3.85, 0.45, "0 failed      0 skipped", 16, WHITE, True)
    label(slide, LEFT, 5.55, 3.78, 1.08, f"Local pytest run\n{date}", 15.5, SUBTLE)
    line(slide, 4.85, 2.42, 4.85, 6.58, RULE, 1.2)
    for i, (test, result) in enumerate(b.rows):
        y = 2.25 + 0.89 * i
        label(slide, 5.22, y, 7.4, 0.32, test, 15.3, MINT, True)
        label(slide, 5.22, y + 0.32, 7.42, 0.5, result, 14.5, BODY, top=True)


def comparison(slide, b):
    """Keep scanner counts, analyst decisions and separate wire observations distinct."""
    reports = check_burp_counts(b)
    summary = table(
        slide, b.table, [0.50, 0.25, 0.25], y=2.25, w=4.96, h=3.87,
        size=15.5, numeric=True, highlight=True,
    )
    for row, col, shade in [(1, 1, GOLD), (1, 2, MINT), (5, 2, MINT)]:
        p = summary.table.cell(row, col).text_frame.paragraphs[0]
        p.font.color.rgb = color(shade)
        p.font.bold = True

    x = 6.04
    w = RIGHT - x
    count, caption = b.fields["Outcome"].split(" ", 1)
    label(slide, x, 2.08, 0.66, 0.92, count, 49, MINT, face=SERIF, wrap=False)
    label(slide, x + 0.81, 2.15, w - 0.81, 0.80, caption, 17.5, WHITE, True)
    label(slide, x, 3.05, w, 0.36, b.fields["Certificate"], 14.2, GOLD, wrap=False)
    label(slide, x, 3.47, w, 0.36, b.fields["False positives"], 14.2, BODY, wrap=False)
    line(slide, x, 3.99, RIGHT, 3.99)
    label(slide, x, 4.05, w, 0.30, "WIRE CHECKS     /     BEFORE  →  AFTER", 11.5, MINT, True)
    for i, (name, before, after) in enumerate(b.tables[1][1:]):
        y = 4.42 + i * 0.44
        label(slide, x, y, 1.29, 0.35, name, 13.8, WHITE, True, wrap=False)
        label(slide, x + 1.39, y, w - 1.39, 0.35, f"{before}  →  {after}", 13.8, BODY, wrap=False)

    line(slide, LEFT, 6.33, RIGHT, 6.33)
    for start, tag, path in [(LEFT, "BEFORE", reports[0]), (x, "AFTER", reports[1])]:
        label(slide, start, 6.45, 0.88, 0.30, tag, 11, MINT, True)
        label(slide, start + 0.93, 6.42, 4.39, 0.36, path, 13.5, SUBTLE, wrap=False)


def request_controls(slide, b):
    for i, (boundary, control) in enumerate(b.rows):
        y = 2.19 + 0.75 * i
        proposed = i == len(b.rows) - 1
        line(slide, LEFT, y, RIGHT, y)
        label(slide, LEFT + 0.03, y + 0.10, 0.48, 0.54, f"{i + 1:02}", 14, MINT, True)
        label(
            slide, LEFT + 0.68, y + 0.10, 2.58, 0.54, boundary,
            16, GOLD if proposed else WHITE, True,
        )
        label(slide, 4.06, y + 0.05, 8.53, 0.64, control, 15, BODY)


def final_decision(slide, b):
    mark(slide, LEFT, 0.46, 0.45)
    label(slide, LEFT + 0.62, 0.46, 5, 0.42, "ApexTrust Bank", 18, WHITE, True, SERIF)
    label(
        slide, 7.70, 0.48, RIGHT - 7.70, 0.33, b.section.upper(), 11.5, MINT, True, align=PP_ALIGN.RIGHT
    )
    line(slide, LEFT, 1.12, RIGHT, 1.12)
    label(slide, LEFT, 1.76, 5.40, 0.48, b.title.upper(), 13.2, GOLD, True)
    label(slide, LEFT, 2.43, 5.76, 2.85, b.lead, 36, WHITE, face=SERIF, top=True)
    line(slide, LEFT, 5.60, LEFT + 1.20, 5.60, MINT, 2.7)
    label(slide, LEFT, 5.9, 5.4, 0.46, "Project Lead  ·  Digital Banking", 15.2, SUBTLE)
    label(slide, 6.68, 1.71, 5.86, 0.52, b.table[0][0].upper(), 13.2, MINT, True)
    list_rows(slide, b.rows, 6.68, 2.47, 5.91, 1.40, body=15, title=17, numbered=False)


def render(slide, b):
    solid(slide.background.fill, NAVY)
    slide.notes_slide.notes_text_frame.text = b.notes
    n = b.number
    if n not in (1, 15):
        mast(slide, b)
    if n == 1:
        cover(slide, b)
    elif n == 2:
        team_roster(slide, b)
    elif n == 3:
        architecture(slide, b)
    elif n == 4:
        table(slide, b.table, [0.15, 0.37, 0.48], h=4.35)
    elif n == 5:
        table(slide, b.table, [0.21, 0.295, 0.16, 0.16, 0.175], h=4.36, size=14.3)
    elif n == 6:
        list_rows(slide, b.rows[:3], LEFT, 2.34, 5.63, 1.44, body=15.2, title=17)
        line(slide, 6.66, 2.37, 6.66, 6.5, RULE)
        list_rows(slide, b.rows[3:], 7.02, 2.34, 5.63, 1.44, body=15.2, title=17, offset=3)
    elif n == 7:
        screenshot(slide, b, LEFT, 2.34, 6.57)
        label(
            slide,
            LEFT,
            5.86,
            6.45,
            0.35,
            "V1    /    LOCAL HTTP    /    127.0.0.1:5000",
            12,
            GOLD,
            True,
        )
        label(
            slide, LEFT, 6.24, 6.55, 0.41, "The two builds share this customer interface.", 14.5, BODY
        )
        list_rows(slide, b.rows, 7.72, 2.21, 4.94, 1.14, body=14.2, title=16.5, numbered=False)
    elif n == 8:
        login_path(slide, b)
    elif n == 9:
        screenshot(slide, b, LEFT, 2.31, 7.03)
        list_rows(slide, b.rows, 8.03, 2.26, 4.62, 1.47, body=14.5, title=17, numbered=False)
    elif n == 10:
        table(
            slide,
            b.table,
            [0.22, 0.26, 0.23, 0.29],
            w=9.03,
            y=2.36,
            h=3.09,
            size=15.5,
            numeric=True,
            highlight=True,
        )
        label(slide, LEFT, 5.74, 9.04, 0.41, "Total deposits stayed at $44,555.75.", 19, MINT, True)
        label(
            slide,
            LEFT,
            6.17,
            9.1,
            0.52,
            "Both balances, both entries and the audit event commit together.",
            15,
            BODY,
        )
        screenshot(slide, b, 10.29, 2.10, 2.16)
    elif n == 11:
        request_controls(slide, b)
    elif n == 12:
        proof(slide, b)
    elif n == 13:
        comparison(slide, b)
    elif n == 14:
        governance(slide, b)
    elif n == 15:
        final_decision(slide, b)
    footer(slide, n)


def check_content_bounds(slide, number):
    """Check text, tables and screenshots. Decorative shapes intentionally form layers."""
    content = [
        item for item in slide.shapes
        if item.has_table or item.shape_type == MSO_SHAPE_TYPE.PICTURE
        or (item.has_text_frame and item.text.strip())
    ]
    for first, second in combinations(content, 2):
        width = min(first.left + first.width, second.left + second.width) - max(first.left, second.left)
        height = min(first.top + first.height, second.top + second.height) - max(first.top, second.top)
        if min(width, height) > Pt(0.25):
            raise RuntimeError(
                f"Overlapping content on slide {number}: {first.name!r} and {second.name!r}"
            )


def verify(path, briefs):
    with ZipFile(path) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("PowerPoint archive validation failed.")
    saved = Presentation(path)
    if len(saved.slides) != 15:
        raise RuntimeError("Expected exactly 15 slides.")
    roster = next(shape.table for shape in saved.slides[1].shapes if shape.has_table)
    rows = [[cell.text for cell in row.cells] for row in roster.rows]
    if rows[1:] != briefs[1].rows:
        raise RuntimeError("The saved roster must match all six names, IDs and roles.")
    links = {
        rel.target_ref for rel in saved.slides[13].part.rels.values()
        if rel.is_external and rel.reltype.endswith("/hyperlink")
    }
    if links != {url for _, url in submission_links(briefs[13])}:
        raise RuntimeError("The two submission links are missing or incorrect on slide 14.")
    for slide, b in zip(saved.slides, briefs):
        if slide.notes_slide.notes_text_frame.text != b.notes:
            raise RuntimeError(f"Speaker notes missing from slide {b.number}")
        if not any(
            shape.has_text_frame and shape.text.lower() == b.title.lower() for shape in slide.shapes
        ):
            raise RuntimeError(f"Missing title on slide {b.number}")
        check_content_bounds(slide, b.number)
        for obj in slide.shapes:
            if (
                obj.left < 0
                or obj.top < 0
                or obj.left + obj.width > saved.slide_width + 1
                or obj.top + obj.height > saved.slide_height + 1
            ):
                raise RuntimeError(f"Off-slide shape on {b.number}: {obj.name}")


def main():
    briefs = read_briefs()
    check_submission(briefs)
    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(W), Inches(H)
    deck.core_properties.title = "ApexTrust Bank — Online Banking Portal"
    lead, _, full_role = briefs[1].rows[0]
    deck.core_properties.author = f"{lead}, {full_role}"
    deck.core_properties.subject = "Pre-launch software security review"
    deck.core_properties.keywords = "Burp Suite Professional v2026.11, Flask, SQLite, classroom banking"
    for brief in briefs:
        render(deck.slides.add_slide(deck.slide_layouts[6]), brief)
    draft = OUTPUT.with_suffix(".tmp")
    deck.save(draft)
    verify(draft, briefs)
    draft.replace(OUTPUT)
    print(
        f"Built and reopened {OUTPUT.name} | 15 slides with notes | six members and two links "
        "| Burp counts, bounds and content overlap checked"
    )


if __name__ == "__main__":
    main()
