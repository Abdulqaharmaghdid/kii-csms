"""Inventory exports (PDF / Excel / CSV) branded with the KII logo."""
import csv
import logging
from datetime import datetime
from io import BytesIO, StringIO
from html import escape

from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Image as RLImage, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..config import ASSETS_DIR, COPYRIGHT

PLUM = "#0044D8"
ROW_A = "#FFFFFF"
ROW_B = "#EFF4FB"
FORMULA_PREFIXES = ("=", "+", "-", "@")


def _sheet_safe(value):
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def _pdf_text(value) -> str:
    return escape(str(value))


def _logo_path():
    p = ASSETS_DIR / "kiilogo.png"
    return p if p.exists() else None


def to_csv(headers: list[str], rows: list[list]) -> bytes:
    buf = StringIO()
    w = csv.writer(buf)
    w.writerow(headers)
    w.writerows([[_sheet_safe(v) for v in row] for row in rows])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def to_xlsx(title: str, headers: list[str], rows: list[list], totals: list[str] | None = None) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = title[:30]
    start = 1
    logo = _logo_path()
    if logo:
        try:
            img = XLImage(str(logo))
            ratio = 60 / max(img.height, 1)
            img.height, img.width = 60, int(img.width * ratio)
            ws.add_image(img, "A1")
        except Exception:
            logging.getLogger(__name__).debug("Could not embed logo in XLSX export", exc_info=True)
    ws.row_dimensions[1].height = 26
    ws.row_dimensions[2].height = 22
    ws.merge_cells(start_row=1, start_column=2, end_row=1, end_column=len(headers))
    ws.cell(1, 2, title).font = Font(size=18, bold=True, color="0044D8")
    ws.merge_cells(start_row=2, start_column=2, end_row=2, end_column=len(headers))
    ws.cell(2, 2, f"Kurdistan Innovation Institute · Generated {datetime.now():%Y-%m-%d %H:%M}").font = \
        Font(size=10, italic=True, color="7A7480")
    start = 4
    thin = Side(style="thin", color="D8E2EF")
    for c, h in enumerate(headers, 1):
        cell = ws.cell(start, c, h)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="0044D8")
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for r, row in enumerate(rows, start + 1):
        fill = PatternFill("solid", fgColor="FFFFFF" if (r - start) % 2 else "EFF4FB")
        for c, v in enumerate(row, 1):
            cell = ws.cell(r, c, _sheet_safe(v))
            cell.fill = fill
            cell.border = Border(top=thin, bottom=thin, left=thin, right=thin)
    if totals:
        r = start + len(rows) + 2
        for i, t in enumerate(totals):
            ws.cell(r + i, 2, _sheet_safe(t)).font = Font(bold=True, color="0044D8")
    for c, h in enumerate(headers, 1):
        width = max([len(str(h))] + [len(str(_sheet_safe(row[c - 1]))) for row in rows] or [10])
        ws.column_dimensions[ws.cell(start, c).column_letter].width = min(max(width + 3, 9), 48)
    ws.freeze_panes = ws.cell(start + 1, 1)
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def to_pdf(title: str, headers: list[str], rows: list[list], totals: list[str] | None = None) -> bytes:
    out = BytesIO()
    doc = SimpleDocTemplate(out, pagesize=landscape(A4), leftMargin=14 * mm, rightMargin=14 * mm,
                            topMargin=12 * mm, bottomMargin=14 * mm, title=title)
    cell = ParagraphStyle("cell", fontName="Helvetica", fontSize=8.5, leading=10.5)
    head = ParagraphStyle("head", fontName="Helvetica-Bold", fontSize=9, textColor=colors.white)
    story = []
    logo = _logo_path()
    title_par = Paragraph(f"<font size=20 color='{PLUM}'><b>{_pdf_text(title)}</b></font><br/>"
                          f"<font size=9 color='#7A7480'>Kurdistan Innovation Institute · Generated "
                          f"{datetime.now():%Y-%m-%d %H:%M}</font>", ParagraphStyle("t", leading=24))
    if logo:
        img = RLImage(str(logo))
        ratio = (20 * mm) / img.imageHeight
        img.drawHeight, img.drawWidth = 20 * mm, img.imageWidth * ratio
        hdr = Table([[img, title_par]], colWidths=[img.drawWidth + 6 * mm, None])
        hdr.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        story.append(hdr)
    else:
        story.append(title_par)
    story.append(Spacer(1, 6 * mm))
    data = [[Paragraph(_pdf_text(h), head) for h in headers]]
    data += [[Paragraph(_pdf_text(v), cell) for v in row] for row in rows]
    t = Table(data, repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(PLUM)),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#D8E2EF")),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    for i in range(1, len(data)):
        style.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor(ROW_A if i % 2 else ROW_B)))
    t.setStyle(TableStyle(style))
    story.append(t)
    if totals:
        story.append(Spacer(1, 5 * mm))
        for line in totals:
            story.append(Paragraph(f"<b><font color='{PLUM}'>{_pdf_text(line)}</font></b>",
                                   ParagraphStyle("tot", fontSize=10, leading=14)))

    def footer(canvas, _doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#9A93A0"))
        canvas.drawString(14 * mm, 8 * mm, COPYRIGHT)
        canvas.drawRightString(landscape(A4)[0] - 14 * mm, 8 * mm, f"Page {_doc.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()


def render(fmt: str, title: str, headers: list[str], rows: list[list], totals: list[str] | None = None):
    if fmt == "pdf":
        return to_pdf(title, headers, rows, totals), "application/pdf"
    if fmt == "xlsx":
        return to_xlsx(title, headers, rows, totals), \
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return to_csv(headers, rows), "text/csv"
