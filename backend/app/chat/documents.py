"""PDF reports the chat assistant makes for the user.

The model never writes code or numbers into the file. It sends a title, its own short
narrative, and for each table the name and arguments of a read tool it may already call.
The Hub runs those tools under the same caller, permissions and audit as any other call,
draws the tables (and a simple chart) itself, stores the PDF for a day, and hands the
browser a secret download link. The model is told a download button is shown; it never
sees or writes the link.
"""

import hashlib
import io
import json
import re
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from mcp.types import Tool, ToolAnnotations
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import HubError
from app.ids import utcnow
from app.persistence.models import ChatFile

NAME = "create_pdf_report"
MEDIA_TYPE = "application/pdf"
LIFETIME = timedelta(hours=24)
MAX_SECTIONS = 8
MAX_DATA_SECTIONS = 6
MAX_ROWS = 200
MAX_COLUMNS = 8
MAX_CELL = 80
MAX_BYTES = 5 * 1024 * 1024
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{40,64}$")

TOOL = Tool(
    name=NAME,
    title="Create a PDF report",
    description=(
        "Make a downloadable PDF report for the user. Write the title, a short summary and each section's "
        "text yourself; for every table, name a read tool you can call (usually run_report) and its arguments. "
        "The Hub runs those tools and draws the tables and charts itself, so the numbers always come from the "
        "data. Call it once, when the user asks for a report, document, PDF or something to download or print. "
        "A download button appears under your answer: do not write a link."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["title", "sections"],
        "properties": {
            "title": {"type": "string", "minLength": 1, "maxLength": 120},
            "subtitle": {"type": "string", "maxLength": 200,
                         "description": "Period or scope, for example 'December 2026'."},
            "summary": {"type": "string", "maxLength": 3000,
                        "description": "A few sentences with the main findings, in the user's language."},
            "sections": {
                "type": "array", "minItems": 1, "maxItems": MAX_SECTIONS,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["heading"],
                    "properties": {
                        "heading": {"type": "string", "minLength": 1, "maxLength": 120},
                        "text": {"type": "string", "maxLength": 3000,
                                 "description": "Explanation shown above the table. Markdown bold and '- ' lists work."},
                        "tool": {"type": "string", "maxLength": 130,
                                 "description": "A read tool whose result becomes this section's table."},
                        "arguments": {"type": "object", "description": "Arguments for that tool."},
                        "chart": {"type": "string", "enum": ["none", "bar"],
                                  "description": "bar draws the first number column against the first label column."},
                    },
                },
            },
        },
    },
    annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=False,
                                open_world_hint=False),
)


@dataclass
class Table:
    columns: list[str]
    rows: list[list]
    note: str = ""


@dataclass
class Section:
    heading: str
    text: str = ""
    table: Table | None = None
    chart: bool = False
    error: str = ""


@dataclass
class Report:
    title: str
    subtitle: str = ""
    summary: str = ""
    sections: list[Section] = field(default_factory=list)


def parse(arguments: dict) -> tuple[Report, list[tuple[int, str, dict]]]:
    """The report outline and the tool calls its tables need: (section index, tool, arguments)."""

    def text(value, limit: int) -> str:
        return value.strip()[:limit] if isinstance(value, str) else ""

    title = text(arguments.get("title"), 120)
    sections = arguments.get("sections")
    if not title or not isinstance(sections, list) or not sections:
        raise HubError("VALIDATION_FAILED", "A report needs a title and at least one section", 422)
    report = Report(title=title, subtitle=text(arguments.get("subtitle"), 200), summary=text(arguments.get("summary"), 3000))
    calls = []
    for item in sections[:MAX_SECTIONS]:
        if not isinstance(item, dict) or not text(item.get("heading"), 120):
            raise HubError("VALIDATION_FAILED", "Every section needs a heading", 422)
        section = Section(heading=text(item["heading"], 120), text=text(item.get("text"), 3000),
                          chart=item.get("chart") == "bar")
        tool = item.get("tool")
        if isinstance(tool, str) and tool.strip():
            if len(calls) >= MAX_DATA_SECTIONS:
                raise HubError("VALIDATION_FAILED", f"A report can hold at most {MAX_DATA_SECTIONS} tables", 422)
            tool_arguments = item.get("arguments") or {}
            if not isinstance(tool_arguments, dict):
                raise HubError("VALIDATION_FAILED", "Section arguments must be an object", 422)
            calls.append((len(report.sections), tool.strip(), tool_arguments))
        report.sections.append(section)
    return report, calls


def written_text(report: Report) -> list[str]:
    """Everything the model wrote, for the personal-data check."""

    return [report.title, report.subtitle, report.summary] + [part for s in report.sections for part in (s.heading, s.text)]


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False, default=str)
    value = str(value)
    return value if len(value) <= MAX_CELL else value[: MAX_CELL - 1] + "…"


def table_from(payload) -> Table | None:
    """A table from a tool's answer: run_report's columns and rows, a list of records, or one record."""

    if not isinstance(payload, dict):
        return None
    data = payload.get("data")
    summary = payload.get("summary") if isinstance(payload.get("summary"), str) else ""
    if isinstance(data, dict) and isinstance(data.get("rows"), list):
        records = [row for row in data["rows"] if isinstance(row, dict)]
        columns = [c for c in data.get("columns") or [] if isinstance(c, str)] or _keys(records)
    elif isinstance(data, list):
        records = [row for row in data if isinstance(row, dict)]
        columns = _keys(records)
    elif isinstance(data, dict):
        return Table(columns=["Field", "Value"], rows=[[key, value] for key, value in list(data.items())[:MAX_ROWS]],
                     note=summary)
    else:
        return None
    columns = columns[:MAX_COLUMNS]
    rows = [[record.get(column) for column in columns] for record in records[:MAX_ROWS]]
    notes = [summary] if summary else []
    if len(records) > MAX_ROWS:
        notes.append(f"First {MAX_ROWS} of {len(records)} rows.")
    meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
    if meta.get("coverage") == "partial":
        notes.append("Based on incomplete data.")
    return Table(columns=columns, rows=rows, note=" ".join(notes))


def _keys(records: list[dict]) -> list[str]:
    keys: list[str] = []
    for record in records[:50]:
        for key in record:
            if isinstance(key, str) and key not in keys:
                keys.append(key)
    return keys


# Rendering ------------------------------------------------------------------------------

def _plain(value: str) -> str:
    # The built-in PDF fonts cover Latin-1/Windows-1252; anything else would print as boxes.
    return value.encode("cp1252", "ignore").decode("cp1252")


def _inline(value: str) -> str:
    value = _plain(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    value = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", value)
    return re.sub(r"(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"<i>\1</i>", value)


def _number(value, locale: str, decimals: bool | None = None) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return _cell(value)
    if decimals is None:
        decimals = not float(value).is_integer()
    text = f"{value:,.2f}" if decimals else f"{value:,.0f}"
    return text.translate(str.maketrans(",.", ".,")) if locale == "id" else text


def _label(column: str) -> str:
    return column.replace("_", " ").strip().capitalize() or column


def render(report: Report, *, app_name: str, locale: str, generated: datetime) -> bytes:
    from reportlab.graphics.charts.barcharts import VerticalBarChart
    from reportlab.graphics.shapes import Drawing
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        KeepTogether,
        ListFlowable,
        ListItem,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        TableStyle,
    )
    from reportlab.platypus import (
        Table as PdfTable,
    )

    ink, muted, accent, line = (colors.HexColor(c) for c in ("#1f2933", "#6b7280", "#2563eb", "#e5e7eb"))
    base = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=base["BodyText"], fontName="Helvetica", fontSize=10, leading=14, textColor=ink)
    styles = {
        "title": ParagraphStyle("title", parent=body, fontName="Helvetica-Bold", fontSize=20, leading=24, spaceAfter=4),
        "subtitle": ParagraphStyle("subtitle", parent=body, textColor=muted, fontSize=11, spaceAfter=10),
        "heading": ParagraphStyle("heading", parent=body, fontName="Helvetica-Bold", fontSize=13, leading=17,
                                  spaceBefore=14, spaceAfter=6, textColor=accent),
        "note": ParagraphStyle("note", parent=body, fontSize=8.5, leading=11, textColor=muted, spaceBefore=4),
        "cell": ParagraphStyle("cell", parent=body, fontSize=8.5, leading=11),
        "head": ParagraphStyle("head", parent=body, fontName="Helvetica-Bold", fontSize=8.5, leading=11,
                               textColor=colors.white),
    }
    styles["number"] = ParagraphStyle("number", parent=styles["cell"], alignment=TA_RIGHT)
    styles["head_number"] = ParagraphStyle("head_number", parent=styles["head"], alignment=TA_RIGHT)
    width = A4[0] - 36 * mm
    labels = {"id": ("Ringkasan", "Dibuat", "Halaman", "Tidak ada data untuk bagian ini.")}.get(
        locale, ("Summary", "Generated", "Page", "No data for this section."))

    def paragraphs(text: str) -> list:
        flow, bullets = [], []

        def flush() -> None:
            if bullets:
                flow.append(ListFlowable([ListItem(Paragraph(b, body), leftIndent=10) for b in bullets],
                                         bulletType="bullet", start="•", leftIndent=12))
                bullets.clear()

        for block in re.split(r"\n\s*\n", text):
            for raw in block.splitlines():
                item = re.match(r"^\s*(?:[-*•]|\d+[.)])\s+(.*)$", raw)
                if item:
                    bullets.append(_inline(item.group(1)))
                    continue
                flush()
                if raw.strip():
                    flow.append(Paragraph(_inline(raw.strip().lstrip("#").strip()), body))
            flush()
            flow.append(Spacer(1, 4))
        return flow

    def grid(table: Table) -> list:
        numeric = [all(isinstance(row[i], (int, float)) and not isinstance(row[i], bool)
                       for row in table.rows if row[i] is not None) and any(row[i] is not None for row in table.rows)
                   for i in range(len(table.columns))]
        # One number format per column: two decimals for all of it when any value has a fraction.
        decimals = [numeric[i] and any(isinstance(row[i], float) and not row[i].is_integer() for row in table.rows)
                    for i in range(len(table.columns))]
        cells = [[Paragraph(_inline(_label(c)), styles["head_number"] if numeric[i] else styles["head"])
                  for i, c in enumerate(table.columns)]]
        for row in table.rows:
            cells.append([Paragraph(_inline(_number(value, locale, decimals[i]) if numeric[i] else _cell(value)),
                                    styles["number"] if numeric[i] else styles["cell"]) for i, value in enumerate(row)])
        drawn = PdfTable(cells, colWidths=[width / len(table.columns)] * len(table.columns), repeatRows=1)
        drawn.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), accent),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f7fb")]),
            ("LINEBELOW", (0, 0), (-1, -1), 0.4, line),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        return [drawn, *([Paragraph(_inline(table.note), styles["note"])] if table.note else [])], numeric

    def chart(table: Table, numeric: list[bool]):
        value_index = next((i for i, n in enumerate(numeric) if n), None)
        label_index = next((i for i, n in enumerate(numeric) if not n), None)
        if value_index is None or label_index is None or not 2 <= len(table.rows) <= 24:
            return None
        values = [float(row[value_index] or 0) for row in table.rows]
        drawing = Drawing(width, 60 * mm)
        bars = VerticalBarChart()
        bars.x, bars.y, bars.width, bars.height = 30, 28, width - 40, 60 * mm - 40
        bars.data = [values]
        bars.categoryAxis.categoryNames = [_plain(_cell(row[label_index]))[:14] for row in table.rows]
        bars.categoryAxis.labels.fontName = bars.valueAxis.labels.fontName = "Helvetica"
        bars.categoryAxis.labels.fontSize = 7
        bars.categoryAxis.labels.angle = 30 if len(table.rows) > 6 else 0
        bars.categoryAxis.labels.boxAnchor = "ne" if len(table.rows) > 6 else "n"
        bars.valueAxis.valueMin = min(0, min(values))
        bars.valueAxis.labels.fontSize = 7
        bars.valueAxis.labelTextFormat = lambda v: _number(int(v) if float(v).is_integer() else v, locale)
        bars.bars[0].fillColor = accent
        bars.bars[0].strokeColor = None
        drawing.add(bars)
        return drawing

    story = [Paragraph(_inline(report.title), styles["title"])]
    if report.subtitle:
        story.append(Paragraph(_inline(report.subtitle), styles["subtitle"]))
    if report.summary:
        story += [Paragraph(labels[0], styles["heading"]), *paragraphs(report.summary)]
    for section in report.sections:
        block = [Paragraph(_inline(section.heading), styles["heading"])]
        if section.text:
            block += paragraphs(section.text)
        if section.table is not None and section.table.rows:
            drawn, numeric = grid(section.table)
            picture = chart(section.table, numeric) if section.chart else None
            if picture is not None:
                block += [picture, Spacer(1, 6)]
            block += drawn
        elif section.error or section.table is not None:
            block.append(Paragraph(_inline(section.error or labels[3]), styles["note"]))
        story.append(KeepTogether(block[:2]))
        story += block[2:]

    stamp = generated.strftime("%Y-%m-%d %H:%M UTC")

    def footer(canvas, doc) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(muted)
        canvas.drawString(18 * mm, 10 * mm, _plain(f"{app_name} · {labels[1]} {stamp}"))
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"{labels[2]} {doc.page}")
        canvas.restoreState()

    buffer = io.BytesIO()
    document = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm,
                                 bottomMargin=18 * mm, title=_plain(report.title), author=_plain(app_name),
                                 creator="MCP Hub")
    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


# Storage --------------------------------------------------------------------------------

def filename_for(title: str, generated: datetime) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower().encode("ascii", "ignore").decode()).strip("-")[:60] or "report"
    return f"{slug}-{generated.strftime('%Y%m%d-%H%M')}.pdf"


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def store(db: Session, app_id: str, filename: str, content: bytes, trace: str) -> tuple[str, ChatFile]:
    if len(content) > MAX_BYTES:
        raise HubError("FILE_TOO_LARGE", "The report is too large. Ask for fewer rows or sections.", 422)
    token = secrets.token_urlsafe(32)
    row = ChatFile(token_hash=_hash(token), app_id=app_id, filename=filename, media_type=MEDIA_TYPE, content=content,
                   size=len(content), trace_id=trace, expires_at=utcnow() + LIFETIME)
    db.add(row)
    db.flush()
    return token, row


def public_base(settings: Settings) -> str:
    url = settings.mcp_public_url.rstrip("/")
    return url[: -len("/mcp")] if url.endswith("/mcp") else url


def download_url(settings: Settings, token: str) -> str:
    return f"{public_base(settings)}/api/files/v1/{token}"


def find(db: Session, token: str) -> ChatFile | None:
    if not TOKEN_RE.match(token):
        return None
    row = db.scalar(select(ChatFile).where(ChatFile.token_hash == _hash(token)))
    if row is None:
        return None
    expires = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=utcnow().tzinfo)
    return row if expires > utcnow() else None
