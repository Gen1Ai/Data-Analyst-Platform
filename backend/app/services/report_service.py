"""Render markdown -> html / pdf / xlsx report files."""
from pathlib import Path
import re

import markdown as md_lib


def markdown_to_html(md_text: str, title: str = "Report") -> str:
    body = md_lib.markdown(md_text, extensions=["tables", "fenced_code"])
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{title}</title>"
        "<style>body{font-family:system-ui,Segoe UI,sans-serif;max-width:860px;margin:2rem auto;padding:0 1rem;line-height:1.55}"
        "table{border-collapse:collapse;width:100%}td,th{border:1px solid #d0d0d0;padding:6px 8px;text-align:left}"
        "th{background:#f5f5f5}code{background:#f4f4f4;padding:2px 5px;border-radius:3px}"
        "pre{background:#f7f7f7;padding:10px;overflow:auto}h1{border-bottom:2px solid #444;padding-bottom:6px}</style>"
        f"</head><body><h1>{title}</h1>{body}</body></html>"
    )


def write_html_report(md_text: str, out: Path, title: str = "Report") -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(markdown_to_html(md_text, title), encoding="utf-8")


def markdown_to_pdf(md_text: str, out: Path, title: str = "Report") -> None:
    """PDF via markdown -> html -> reportlab simple render.

    Shortcut: reportlab renders our limited subset (headings, paragraphs,
    tables, bullet lists). Rich markdown (nested code fences, images) is
    flattened to text. Upgrade path: swap in a weasyprint/htmldocx pipeline
    when full-fidelity PDF is required.
    """
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from reportlab.lib import colors

    out.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(out), pagesize=A4)
    styles = {
        "h1": ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=16, spaceAfter=8),
        "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=13, spaceBefore=10, spaceAfter=6),
        "h3": ParagraphStyle("h3", fontName="Helvetica-Bold", fontSize=11, spaceBefore=8, spaceAfter=4),
        "body": ParagraphStyle("body", fontName="Helvetica", fontSize=10, spaceAfter=4),
        "bullet": ParagraphStyle("bullet", fontName="Helvetica", fontSize=10, leftIndent=14, spaceAfter=2),
        "code": ParagraphStyle("code", fontName="Courier", fontSize=8, leftIndent=10, spaceAfter=4),
    }
    elements: list = []
    in_code = False
    code_buf: list[str] = []
    table_buf: list[list[str]] = []

    def flush_table():
        nonlocal table_buf
        if len(table_buf) >= 2:
            tbl = Table(table_buf, hAlign="LEFT")
            tbl.setStyle(TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
            ]))
            elements.append(Spacer(1, 4))
            elements.append(tbl)
            elements.append(Spacer(1, 6))
        table_buf = []

    for line in md_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            if in_code:
                elements.append(Paragraph("".join(code_buf).replace("\n", "<br/>"), styles["code"]))
                code_buf, in_code = [], False
            else:
                flush_table()
                in_code = True
            continue
        if in_code:
            code_buf.append(stripped)
            continue
        if re.match(r"^\|.*\|$", stripped) or (stripped and set(stripped) <= set("|-: ") and stripped):
            if stripped and set(stripped) <= set("|-: "):
                continue  # separator row
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            table_buf.append(cells)
            continue
        flush_table()
        m = re.match(r"^(#{1,3})\s+(.*)$", stripped)
        if m:
            lvl = len(m.group(1))
            elements.append(Paragraph(m.group(2).replace("<", "&lt;"), styles[f"h{lvl}"]))
        elif re.match(r"^\s*[-*]\s+", line):
            elements.append(Paragraph("• " + re.sub(r"^\s*[-*]\s+", "", line).replace("<", "&lt;"), styles["bullet"]))
        elif not stripped:
            elements.append(Spacer(1, 4))
        else:
            elements.append(Paragraph(stripped.replace("<", "&lt;").replace(">", "&gt;"), styles["body"]))
    flush_table()
    if in_code and code_buf:
        elements.append(Paragraph("".join(code_buf).replace("\n", "<br/>"), styles["code"]))
    elements.insert(0, Paragraph(title, styles["h1"]))
    doc.build(elements)


def markdown_to_xlsx(md_text: str, out: Path, title: str = "Report") -> None:
    """Workbook: sheet 'Report' (md text) + one sheet per markdown table."""
    from openpyxl import Workbook

    out.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Report"
    ws.append([title])
    ws.append([])
    for line in md_text.splitlines()[:500]:
        ws.append([line])
    tables = re.findall(r"(?:^\|.*\|\n)+", md_text, re.MULTILINE)
    for ti, tbl in enumerate(tables[:20], 1):
        rows = [[c.strip() for c in r.strip().strip("|").split("|")] for r in tbl.splitlines()
                if not set(r.strip()) <= set("|-: ")]
        sheet = wb.create_sheet(f"Table {ti}")
        for r in rows[:500]:
            sheet.append(r)
    wb.save(out)
