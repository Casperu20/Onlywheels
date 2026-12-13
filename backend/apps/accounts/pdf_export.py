import json
import unicodedata
from collections.abc import Iterator
from io import BytesIO
from xml.sax.saxutils import escape

from django.core.serializers.json import DjangoJSONEncoder
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


def _pdf_text(value: object) -> str:
    decomposed = unicodedata.normalize("NFKD", str(value))
    return "".join(char for char in decomposed if not unicodedata.combining(char)).encode("ascii", "replace").decode()


def _flatten(value: object, path: str = "") -> Iterator[tuple[str, str]]:
    if isinstance(value, dict):
        if not value:
            yield path or "Details", "No data"
        for key, child in value.items():
            yield from _flatten(child, f"{path}.{key}" if path else str(key))
    elif isinstance(value, list):
        if not value:
            yield path or "Records", "No records"
        for index, child in enumerate(value, start=1):
            yield from _flatten(child, f"{path}[{index}]")
    else:
        yield path, _pdf_text(value)


def _paragraph_text(value: str) -> str:
    return "<br/>".join(escape(line) for line in value.splitlines()) or " "


def _draw_page_number(canvas, document) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.grey)
    canvas.drawRightString(document.pagesize[0] - document.rightMargin, 18, f"Page {document.page}")
    canvas.restoreState()


def personal_data_pdf(data: dict) -> bytes:
    normalized = json.loads(json.dumps(data, cls=DjangoJSONEncoder, ensure_ascii=False))
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        title="OnlyWheels Personal Data Export",
        leftMargin=42,
        rightMargin=42,
        topMargin=42,
        bottomMargin=36,
    )
    base_styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ExportTitle",
        parent=base_styles["Title"],
        alignment=TA_CENTER,
        textColor=colors.HexColor("#d94f26"),
        spaceAfter=8,
    )
    section_style = ParagraphStyle("ExportSection", parent=base_styles["Heading2"], spaceBefore=12, spaceAfter=5)
    body_style = ParagraphStyle(
        "ExportData",
        parent=base_styles["BodyText"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11,
        spaceAfter=4,
        splitLongWords=True,
    )
    note_style = ParagraphStyle(
        "ExportNote",
        parent=base_styles["BodyText"],
        fontSize=8,
        textColor=colors.grey,
        spaceAfter=12,
    )
    story = [
        Paragraph("OnlyWheels Personal Data Export", title_style),
        Paragraph(
            "Readable PDF copy. The JSON export preserves the original structured values.",
            note_style,
        ),
    ]

    for section, value in normalized.items():
        story.append(Paragraph(escape(_pdf_text(section.replace("_", " ").title())), section_style))
        for label, item in _flatten(value):
            story.append(Paragraph(f"<b>{_paragraph_text(_pdf_text(label))}:</b> {_paragraph_text(item)}", body_style))
        story.append(Spacer(1, 4))

    document.build(story, onFirstPage=_draw_page_number, onLaterPages=_draw_page_number)
    return buffer.getvalue()
