"""PDF reports the chat assistant makes for the user.

The model never writes code or numbers into the file. It sends a title, its own short
narrative, and for each table the name and arguments of a read tool it may already call.
The Hub runs those tools under the same caller, permissions and audit as any other call,
draws the tables (and a simple chart) itself, stores the PDF for a day, and hands the
browser a secret download link. The model is told a download button is shown; it never
sees or writes the link.

The page reads like a business document, not a data export: KPI cards, totals and highlights
are computed here from the rows the tools returned (the model only names which column and how),
money, numbers and dates follow the user's language, and nothing technical is printed: no app,
connection or tool names, no raw field names such as count or sum, no True/False.
"""

import hashlib
import io
import json
import re
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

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
MAX_KEPT_ROWS = 5000
MAX_COLUMNS = 8
MAX_CELL = 80
MAX_METRICS = 4
MAX_INSIGHTS = 4
MAX_BYTES = 5 * 1024 * 1024
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{40,64}$")
FORMATS = ("text", "number", "currency", "percent", "date", "yes_no", "status")
OPERATIONS = ("count", "sum", "average", "min", "max")

TOOL = Tool(
    name=NAME,
    title="Create a PDF report",
    description=(
        "Make a downloadable PDF report for the user, laid out like a professional business document: a header, "
        "KPI cards, clean tables with totals, highlights and a conclusion. Write the title, a short summary, each "
        "section's text and the conclusion yourself, in the user's language; for every table, name a read tool you "
        "can call (usually run_report) and its arguments. The Hub runs those tools, draws the tables and charts, and "
        "computes every KPI card, total and highlight from the rows it read, so name the section, column and "
        "operation instead of writing those numbers. Give columns readable labels and formats (currency for money). "
        "Never put app, connection, tool, API or database names, raw field names or technical notes in any text. "
        "Call it once, when the user asks for a report, document, PDF or something to download or print. A download "
        "button appears under your answer: do not write a link."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["title", "sections"],
        "properties": {
            "title": {"type": "string", "minLength": 1, "maxLength": 120},
            "subtitle": {"type": "string", "maxLength": 200,
                         "description": "Period or scope, for example 'December 2026'."},
            "eyebrow": {"type": "string", "maxLength": 60,
                        "description": "A short category above the title, for example 'Product inventory'."},
            "organization": {"type": "string", "maxLength": 120,
                             "description": "The business the report is about, taken from the data (a store's name). "
                                            "Never the name of the app, system or connection."},
            "details": {"type": "array", "maxItems": 3, "items": {"type": "string", "maxLength": 60},
                        "description": "Up to three short facts for the header, from the data (a city, a rating)."},
            "currency": {"type": "string", "pattern": "^[A-Z]{3}$",
                         "description": "ISO code of the money columns. Default IDR."},
            "timezone": {"type": "string", "maxLength": 60,
                         "description": "IANA zone for dates, such as Asia/Jakarta. Default: the user's region."},
            "summary": {"type": "string", "maxLength": 3000,
                        "description": "A few sentences with the main findings, in the user's language."},
            "metrics": {
                "type": "array", "maxItems": MAX_METRICS,
                "description": "KPI cards at the top. The Hub computes each value from a section's table.",
                "items": {
                    "type": "object", "additionalProperties": False, "required": ["label", "op"],
                    "properties": {
                        "label": {"type": "string", "minLength": 1, "maxLength": 40},
                        "section": {"type": "integer", "minimum": 1, "maximum": MAX_SECTIONS,
                                    "description": "Which section's table, counted from 1. Default: the first table."},
                        "column": {"type": "string", "maxLength": 80,
                                   "description": "The column's key. Not needed to count rows."},
                        "op": {"type": "string", "enum": list(OPERATIONS)},
                        "format": {"type": "string", "enum": ["number", "currency", "percent"]},
                        "note": {"type": "string", "maxLength": 60,
                                 "description": "A few words under the value, such as 'units in stock'."},
                    },
                },
            },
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
                        "columns": {
                            "type": "array", "maxItems": MAX_COLUMNS,
                            "description": "Which columns to show, in order, with readable labels. Default: all.",
                            "items": {
                                "type": "object", "additionalProperties": False, "required": ["key"],
                                "properties": {
                                    "key": {"type": "string", "maxLength": 80},
                                    "label": {"type": "string", "maxLength": 40},
                                    "format": {"type": "string", "enum": list(FORMATS)},
                                    "total": {"type": "boolean",
                                              "description": "Add this column up in the total row (stock, money)."},
                                },
                            },
                        },
                        "total": {"type": "boolean", "description": "Add a total row for number and money columns."},
                        "count_label": {"type": "string", "maxLength": 30,
                                        "description": "What a row is, such as 'products': the heading shows '5 products'."},
                        "note": {"type": "string", "maxLength": 300,
                                 "description": "A short note under the table, such as how a value is worked out."},
                        "chart": {"type": "string", "enum": ["none", "bar"],
                                  "description": "bar draws the first number column against the first label column."},
                    },
                },
            },
            "insights": {
                "type": "array", "maxItems": MAX_INSIGHTS,
                "description": "Highlights. Either pick the highest or lowest row of a column (the Hub finds it and its "
                               "share of the total) or write a short text.",
                "items": {
                    "type": "object", "additionalProperties": False, "required": ["label"],
                    "properties": {
                        "label": {"type": "string", "minLength": 1, "maxLength": 60},
                        "section": {"type": "integer", "minimum": 1, "maximum": MAX_SECTIONS},
                        "column": {"type": "string", "maxLength": 80},
                        "pick": {"type": "string", "enum": ["highest", "lowest"]},
                        "name_column": {"type": "string", "maxLength": 80,
                                        "description": "The column that names the row. Default: the first text column."},
                        "unit": {"type": "string", "maxLength": 20, "description": "Shown after the value, such as 'units'."},
                        "text": {"type": "string", "maxLength": 240},
                    },
                },
            },
            "conclusion": {"type": "string", "maxLength": 800,
                           "description": "The takeaway and what to do next, from the data. Markdown bold works."},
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
    # Every row the tool returned (up to MAX_KEPT_ROWS), so KPI cards and totals count all of them.
    all_rows: list[list] | None = None
    total_rows: int = 0
    partial: bool = False
    single: bool = False
    timezone: str = ""

    def __post_init__(self) -> None:
        if self.all_rows is None:
            self.all_rows = self.rows
        if not self.total_rows:
            self.total_rows = len(self.all_rows)


@dataclass
class Column:
    key: str
    label: str = ""
    format: str = ""
    total: bool | None = None


@dataclass
class Section:
    heading: str
    text: str = ""
    table: Table | None = None
    chart: bool = False
    error: str = ""
    columns: list[Column] = field(default_factory=list)
    total: bool = False
    count_label: str = ""
    note: str = ""


@dataclass
class Metric:
    label: str
    op: str
    section: int | None = None
    column: str = ""
    format: str = ""
    note: str = ""


@dataclass
class Insight:
    label: str
    section: int | None = None
    column: str = ""
    pick: str = ""
    name_column: str = ""
    unit: str = ""
    text: str = ""


@dataclass
class Report:
    title: str
    subtitle: str = ""
    summary: str = ""
    sections: list[Section] = field(default_factory=list)
    eyebrow: str = ""
    organization: str = ""
    details: list[str] = field(default_factory=list)
    currency: str = "IDR"
    timezone: str = ""
    metrics: list[Metric] = field(default_factory=list)
    insights: list[Insight] = field(default_factory=list)
    conclusion: str = ""


def parse(arguments: dict) -> tuple[Report, list[tuple[int, str, dict]]]:
    """The report outline and the tool calls its tables need: (section index, tool, arguments)."""

    def text(value, limit: int) -> str:
        return value.strip()[:limit] if isinstance(value, str) else ""

    def number(value, low: int, high: int) -> int | None:
        return value if isinstance(value, int) and not isinstance(value, bool) and low <= value <= high else None

    def items(value, limit: int) -> list[dict]:
        return [item for item in value[:limit] if isinstance(item, dict)] if isinstance(value, list) else []

    title = text(arguments.get("title"), 120)
    sections = arguments.get("sections")
    if not title or not isinstance(sections, list) or not sections:
        raise HubError("VALIDATION_FAILED", "A report needs a title and at least one section", 422)
    currency = text(arguments.get("currency"), 3).upper()
    report = Report(title=title, subtitle=text(arguments.get("subtitle"), 200), summary=text(arguments.get("summary"), 3000),
                    eyebrow=text(arguments.get("eyebrow"), 60), organization=text(arguments.get("organization"), 120),
                    details=[text(item, 60) for item in (arguments.get("details") or [])[:3] if text(item, 60)]
                    if isinstance(arguments.get("details"), list) else [],
                    currency=currency if re.fullmatch(r"[A-Z]{3}", currency) else "IDR",
                    timezone=text(arguments.get("timezone"), 60), conclusion=text(arguments.get("conclusion"), 800))
    calls = []
    for item in sections[:MAX_SECTIONS]:
        if not isinstance(item, dict) or not text(item.get("heading"), 120):
            raise HubError("VALIDATION_FAILED", "Every section needs a heading", 422)
        columns = [Column(key=text(column.get("key"), 80), label=text(column.get("label"), 40),
                          format=column.get("format") if column.get("format") in FORMATS else "",
                          total=column["total"] if isinstance(column.get("total"), bool) else None)
                   for column in items(item.get("columns"), MAX_COLUMNS) if text(column.get("key"), 80)]
        section = Section(heading=text(item["heading"], 120), text=text(item.get("text"), 3000),
                          chart=item.get("chart") == "bar", columns=columns, total=item.get("total") is True,
                          count_label=text(item.get("count_label"), 30), note=text(item.get("note"), 300))
        tool = item.get("tool")
        if isinstance(tool, str) and tool.strip():
            if len(calls) >= MAX_DATA_SECTIONS:
                raise HubError("VALIDATION_FAILED", f"A report can hold at most {MAX_DATA_SECTIONS} tables", 422)
            tool_arguments = item.get("arguments") or {}
            if not isinstance(tool_arguments, dict):
                raise HubError("VALIDATION_FAILED", "Section arguments must be an object", 422)
            calls.append((len(report.sections), tool.strip(), tool_arguments))
        report.sections.append(section)
    for item in items(arguments.get("metrics"), MAX_METRICS):
        if text(item.get("label"), 40) and item.get("op") in OPERATIONS:
            report.metrics.append(Metric(label=text(item["label"], 40), op=item["op"],
                                         section=number(item.get("section"), 1, MAX_SECTIONS),
                                         column=text(item.get("column"), 80),
                                         format=item.get("format") if item.get("format") in ("number", "currency", "percent") else "",
                                         note=text(item.get("note"), 60)))
    for item in items(arguments.get("insights"), MAX_INSIGHTS):
        if text(item.get("label"), 60):
            report.insights.append(Insight(label=text(item["label"], 60), section=number(item.get("section"), 1, MAX_SECTIONS),
                                           column=text(item.get("column"), 80),
                                           pick=item.get("pick") if item.get("pick") in ("highest", "lowest") else "",
                                           name_column=text(item.get("name_column"), 80), unit=text(item.get("unit"), 20),
                                           text=text(item.get("text"), 240)))
    return report, calls


def written_text(report: Report) -> list[str]:
    """Everything the model wrote, for the personal-data check."""

    return ([report.title, report.subtitle, report.summary, report.eyebrow, report.organization, report.conclusion,
             *report.details]
            + [part for s in report.sections for part in (s.heading, s.text, s.note, s.count_label)]
            + [part for m in report.metrics for part in (m.label, m.note)]
            + [part for i in report.insights for part in (i.label, i.text, i.unit)])


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False, default=str)
    value = str(value)
    return value if len(value) <= MAX_CELL else value[: MAX_CELL - 1] + "…"


def table_from(payload) -> Table | None:
    """A table from a tool's answer: run_report's columns and rows, a list of records, or one record.

    The tool's own summary sentence is for the model, not the reader, so it is not printed.
    """

    if not isinstance(payload, dict):
        return None
    data = payload.get("data")
    meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
    partial = meta.get("coverage") == "partial"
    zone = meta.get("timezone") if isinstance(meta.get("timezone"), str) else ""
    if isinstance(data, dict) and isinstance(data.get("rows"), list):
        records = [row for row in data["rows"] if isinstance(row, dict)]
        columns = [c for c in data.get("columns") or [] if isinstance(c, str)] or _keys(records)
    elif isinstance(data, list):
        records = [row for row in data if isinstance(row, dict)]
        columns = _keys(records)
    elif isinstance(data, dict):
        rows = [[key, value] for key, value in list(data.items())[:MAX_ROWS]]
        return Table(columns=["Field", "Value"], rows=rows, partial=partial, single=True, timezone=zone)
    else:
        return None
    columns = columns[:MAX_COLUMNS]
    kept = [[record.get(column) for column in columns] for record in records[:MAX_KEPT_ROWS]]
    return Table(columns=columns, rows=kept[:MAX_ROWS], all_rows=kept, total_rows=len(records), partial=partial,
                 timezone=zone)


def _keys(records: list[dict]) -> list[str]:
    keys: list[str] = []
    for record in records[:50]:
        for key in record:
            if isinstance(key, str) and key not in keys:
                keys.append(key)
    return keys


# Words and formats ------------------------------------------------------------------------

WORDS = {
    "id": {"summary": "Ringkasan", "highlights": "Sorotan", "conclusion": "Kesimpulan", "page": "Halaman",
           "empty": "Tidak ada data untuk bagian ini.", "total": "Total", "yes": "Ya", "no": "Tidak",
           "active": "Aktif", "inactive": "Nonaktif", "field": "Keterangan", "value": "Nilai",
           "count": "Jumlah", "sum": "Total", "avg": "Rata-rata", "min": "Terendah", "max": "Tertinggi",
           "period": "Periode", "of_total": "dari total", "first_rows": "Tabel ini memuat {shown} dari {total} data.",
           "partial": "Berdasarkan data yang belum lengkap.", "failed": "Data untuk bagian ini belum bisa ditampilkan.",
           "week": "Minggu {week}, {year}", "generated": "Dibuat {date}",
           "months": ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September",
                      "Oktober", "November", "Desember"]},
    "en": {"summary": "Summary", "highlights": "Highlights", "conclusion": "Conclusion", "page": "Page",
           "empty": "No data for this section.", "total": "Total", "yes": "Yes", "no": "No",
           "active": "Active", "inactive": "Inactive", "field": "Item", "value": "Value",
           "count": "Number", "sum": "Total", "avg": "Average", "min": "Lowest", "max": "Highest",
           "period": "Period", "of_total": "of the total", "first_rows": "This table lists {shown} of {total} entries.",
           "partial": "Based on incomplete data.", "failed": "The data for this section could not be shown.",
           "week": "Week {week}, {year}", "generated": "Generated {date}",
           "months": ["January", "February", "March", "April", "May", "June", "July", "August", "September",
                      "October", "November", "December"]},
}
SYMBOLS = {"IDR": "Rp", "USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥", "SGD": "S$", "MYR": "RM", "AUD": "A$"}
MONEY_KEY = re.compile(r"(price|harga|amount|revenue|omzet|omset|sales|penjualan|income|pendapatan|subtotal|"
                       r"grand_?total|nilai|value|biaya|cost|ongkir|shipping_fee|fee|tarif|modal|profit|laba|paid|bayar|^total$)",
                       re.IGNORECASE)
DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::\d{2}(?:\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?)?$")
MONTH_RE = re.compile(r"^(\d{4})-(\d{2})$")
WEEK_RE = re.compile(r"^(\d{4})-W(\d{2})$")


def _plain(value: str) -> str:
    # The built-in PDF fonts cover Latin-1/Windows-1252; anything else would print as boxes.
    return value.encode("cp1252", "ignore").decode("cp1252")


def _inline(value: str) -> str:
    value = _plain(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    value = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", value)
    return re.sub(r"(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"<i>\1</i>", value)


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _number(value, locale: str, decimals: bool | None = None) -> str:
    if not _is_number(value):
        return _cell(value)
    if decimals is None:
        decimals = not float(value).is_integer()
    text = f"{value:,.2f}" if decimals else f"{value:,.0f}"
    return text.translate(str.maketrans(",.", ".,")) if locale == "id" else text


def _short(value: float, locale: str) -> str:
    """A number with at most one decimal and no trailing zero: 30.2, 12.5, 40."""

    text = f"{value:,.1f}".rstrip("0").rstrip(".")
    return text.translate(str.maketrans(",.", ".,")) if locale == "id" else text


def _humanize(key: str) -> str:
    text = re.sub(r"[_\-.]+", " ", key).strip()
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    return (text[:1].upper() + text[1:].lower()) if text else key


class Formatter:
    """Money, numbers, dates and labels in the reader's language."""

    def __init__(self, locale: str, currency: str, zone: ZoneInfo) -> None:
        self.locale = "id" if locale == "id" else "en"
        self.words = WORDS[self.locale]
        self.currency = currency
        self.zone = zone

    def label(self, key: str) -> str:
        words = self.words
        if key == "count":
            return words["count"]
        if key == "period":
            return words["period"]
        match = re.match(r"^(sum|avg|min|max)_(.+)$", key)
        if match:
            word, base = words[match.group(1)], _humanize(match.group(2)).lower()
            return word if base == word.lower() else f"{word} {base}"
        return _humanize(key)

    def guess(self, key: str, values: list) -> str:
        present = [value for value in values if value is not None and value != ""]
        if not present:
            return "text"
        if all(isinstance(value, bool) for value in present):
            return "yes_no"
        if all(_is_number(value) for value in present):
            base = re.sub(r"^(sum|avg|min|max)_", "", key)
            return "currency" if key != "count" and MONEY_KEY.search(base) else "number"
        if all(isinstance(value, str) and (DATE_RE.match(value) or MONTH_RE.match(value) or WEEK_RE.match(value))
               for value in present):
            return "date"
        return "text"

    def money(self, value: float) -> str:
        symbol = SYMBOLS.get(self.currency)
        decimals = self.currency not in ("IDR", "JPY") and not float(value).is_integer()
        amount = _number(abs(round(value)) if not decimals else abs(value), self.locale, decimals)
        text = f"{symbol}{amount}" if symbol else f"{self.currency} {amount}"
        return f"-{text}" if value < 0 else text

    def date(self, value: str, short: bool = True) -> str:
        months = self.words["months"]
        name = (lambda m: months[m - 1][:3]) if short else (lambda m: months[m - 1])
        match = DATE_RE.match(value)
        if match:
            year, month, day, hour, minute, offset = match.groups()
            if hour is not None and offset:
                moment = datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(self.zone)
                year, month, day, hour, minute = moment.year, moment.month, moment.day, moment.hour, moment.minute
            if not 1 <= int(month) <= 12:
                return value
            text = f"{int(day)} {name(int(month))} {year}"
            if hour is not None:
                separator = "." if self.locale == "id" else ":"
                text += f", {int(hour):02d}{separator}{int(minute):02d}"
            return text
        match = MONTH_RE.match(value)
        if match and 1 <= int(match.group(2)) <= 12:
            return f"{name(int(match.group(2)))} {match.group(1)}"
        match = WEEK_RE.match(value)
        if match:
            return self.words["week"].format(week=int(match.group(2)), year=match.group(1))
        return value

    def today(self, moment: datetime) -> str:
        local = moment.astimezone(self.zone)
        return f"{local.day} {self.words['months'][local.month - 1]} {local.year}"

    def value(self, value, kind: str, decimals: bool = False) -> str:
        if value is None or value == "":
            return "–"
        if isinstance(value, bool):
            if kind == "status":
                return self.words["active"] if value else self.words["inactive"]
            return self.words["yes"] if value else self.words["no"]
        if _is_number(value):
            if kind == "currency":
                return self.money(value)
            if kind == "percent":
                return _short(value, self.locale) + "%"
            return _number(value, self.locale, decimals)
        if isinstance(value, str):
            if kind == "date" or DATE_RE.match(value):
                return self.date(value)
            if kind == "status" and value.lower() in ("true", "false", "1", "0", "active", "inactive"):
                return self.words["active"] if value.lower() in ("true", "1", "active") else self.words["inactive"]
            if value.lower() in ("true", "false"):
                return self.words["yes"] if value.lower() == "true" else self.words["no"]
        return _cell(value)


@dataclass
class View:
    """A section's table as printed: chosen columns, labels, formats and the rows behind them."""

    keys: list[str]
    labels: list[str]
    formats: list[str]
    decimals: list[bool]
    rows: list[list]
    all_rows: list[list]
    totals: list[bool | None] = field(default_factory=list)


def view_of(section: Section, fmt: Formatter) -> View | None:
    table = section.table
    if table is None:
        return None
    if table.single:
        return View(keys=["field", "value"], labels=[fmt.words["field"], fmt.words["value"]], formats=["text", "text"],
                    decimals=[False, False], rows=[[fmt.label(str(k)), v] for k, v in table.rows],
                    all_rows=[[fmt.label(str(k)), v] for k, v in table.all_rows])
    index = {column: i for i, column in enumerate(table.columns)}
    lowered = {column.lower(): i for i, column in enumerate(table.columns)}
    chosen = []
    for column in section.columns:
        position = index.get(column.key, lowered.get(column.key.lower()))
        if position is not None and position not in [c[0] for c in chosen]:
            chosen.append((position, column))
    if not chosen:
        chosen = [(i, Column(key=key)) for i, key in enumerate(table.columns)]
    keys, labels, formats, decimals, totals = [], [], [], [], []
    for position, column in chosen:
        totals.append(column.total)
        values = [row[position] for row in table.all_rows]
        kind = column.format or fmt.guess(table.columns[position], values)
        keys.append(table.columns[position])
        labels.append(column.label or fmt.label(table.columns[position]))
        formats.append(kind)
        decimals.append(kind == "number" and any(isinstance(v, float) and not v.is_integer() for v in values))
    positions = [position for position, _ in chosen]
    return View(keys=keys, labels=labels, formats=formats, decimals=decimals,
                rows=[[row[p] for p in positions] for row in table.rows],
                all_rows=[[row[p] for p in positions] for row in table.all_rows], totals=totals)


NOT_ADDED = re.compile(r"(^(avg|min|max)_|(^|_)(id|year|tahun|age|umur)$|price|harga|rating|rate|score|skor|percent|"
                       r"persen|discount|diskon|weight|berat)", re.IGNORECASE)


def _summable(view: View, i: int) -> bool:
    """Whether a column belongs in the total row: the model's choice, else stock-like numbers and money totals."""

    if view.formats[i] not in ("number", "currency"):
        return False
    chosen = view.totals[i] if i < len(view.totals) else None
    if chosen is not None:
        return chosen
    if any(flag is True for flag in view.totals):
        return False
    return not NOT_ADDED.search(view.keys[i])


def _column_index(view: View, key: str) -> int | None:
    if not key:
        return None
    for i, name in enumerate(view.keys):
        if name == key or name.lower() == key.lower() or view.labels[i].lower() == key.lower():
            return i
    return None


def _data_section(report: Report, views: dict[int, View], wanted: int | None) -> View | None:
    if wanted is not None:
        return views.get(wanted - 1)
    return next((views[i] for i in sorted(views)), None)


def metric_value(metric: Metric, view: View, fmt: Formatter) -> str | None:
    """A KPI card's value, computed from every row the section's tool returned."""

    i = _column_index(view, metric.column)
    if metric.op == "count":
        count = len(view.all_rows) if i is None else sum(1 for row in view.all_rows if row[i] not in (None, ""))
        return fmt.value(count, "number")
    if i is None:
        return None
    numbers = [row[i] for row in view.all_rows if _is_number(row[i])]
    if not numbers:
        return None
    result = {"sum": sum(numbers), "average": sum(numbers) / len(numbers), "min": min(numbers), "max": max(numbers)}[metric.op]
    kind = metric.format or (view.formats[i] if view.formats[i] in ("currency", "percent") else "number")
    return fmt.value(result, kind, decimals=kind == "number" and not float(result).is_integer())


def insight_lines(insight: Insight, view: View | None, fmt: Formatter) -> tuple[str, str] | None:
    """(value, detail) for a highlight: the highest or lowest row of a column and its share, or the model's text."""

    if insight.pick and view is not None:
        i = _column_index(view, insight.column)
        rows = [row for row in view.all_rows if i is not None and _is_number(row[i])]
        if rows:
            row = (max if insight.pick == "highest" else min)(rows, key=lambda r: r[i])
            name_i = _column_index(view, insight.name_column)
            if name_i is None:
                name_i = next((j for j, kind in enumerate(view.formats) if kind == "text" and j != i), None)
            name = fmt.value(row[name_i], view.formats[name_i]) if name_i is not None else ""
            detail = fmt.value(row[i], view.formats[i], view.decimals[i]) + (f" {insight.unit}" if insight.unit else "")
            total = sum(r[i] for r in rows)
            if _summable(view, i) and total > 0 and row[i] >= 0 and len(rows) > 1:
                share = _short(row[i] / total * 100, fmt.locale)
                detail += f" · {share}% {fmt.words['of_total']}"
            return (name or detail, detail if name else "")
    if insight.text:
        return insight.text, ""
    return None


def zone_for(report: Report, locale: str) -> ZoneInfo:
    for name in (report.timezone, *(s.table.timezone for s in report.sections if s.table and s.table.timezone not in ("", "UTC")),
                 "Asia/Jakarta" if locale == "id" else "UTC"):
        if name:
            try:
                return ZoneInfo(name)
            except (ZoneInfoNotFoundError, ValueError):
                continue
    return ZoneInfo("UTC")


# Rendering ------------------------------------------------------------------------------

def render(report: Report, *, app_name: str = "", locale: str, generated: datetime) -> bytes:
    """The PDF. app_name is accepted for callers but never printed: the reader sees the business, not the system."""

    from reportlab.graphics.charts.barcharts import VerticalBarChart
    from reportlab.graphics.shapes import Drawing
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.platypus import (
        CondPageBreak,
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

    del app_name
    fmt = Formatter(locale, report.currency, zone_for(report, locale))
    words = fmt.words
    hex_ = colors.HexColor
    ink, muted, accent, line, soft = hex_("#172b35"), hex_("#61717a"), hex_("#245c50"), hex_("#dce4e1"), hex_("#f2f7f4")
    key_line, head_ink, body_ink = hex_("#cadfd4"), hex_("#415950"), hex_("#42545b")
    regular, bold = "Helvetica", "Helvetica-Bold"
    left_margin = right_margin = 16 * mm
    frame_padding = 6  # SimpleDocTemplate's frame keeps 6pt on each side
    width = A4[0] - left_margin - right_margin - 2 * frame_padding

    def style(name: str, **values) -> ParagraphStyle:
        values.setdefault("fontName", regular)
        values.setdefault("textColor", ink)
        return ParagraphStyle(name, **values)

    body = style("body", fontSize=9.5, leading=14)
    s = {
        "eyebrow": style("eyebrow", fontName=bold, fontSize=7.5, leading=10, textColor=accent, spaceAfter=5),
        "title": style("title", fontName=bold, fontSize=24, leading=28),
        "org": style("org", fontSize=13, leading=17, spaceBefore=3),
        "subtitle": style("subtitle", fontSize=9.5, leading=13, textColor=muted, spaceBefore=3),
        "meta_strong": style("meta_strong", fontName=bold, fontSize=9.5, leading=13, alignment=TA_RIGHT, spaceAfter=2),
        "meta": style("meta", fontSize=8.5, leading=12, textColor=muted, alignment=TA_RIGHT),
        "h2": style("h2", fontName=bold, fontSize=12.5, leading=16),
        "subtle": style("subtle", fontSize=8, leading=16, textColor=muted, alignment=TA_RIGHT),
        "overview": style("overview", fontSize=9.5, leading=15, textColor=body_ink),
        "cell": style("cell", fontSize=8.5, leading=11.5),
        "cell_bold": style("cell_bold", fontName=bold, fontSize=8.5, leading=11.5),
        "head": style("head", fontName=bold, fontSize=7.5, leading=10, textColor=head_ink),
        "note": style("note", fontSize=7.5, leading=10, textColor=muted, spaceBefore=5),
        "metric_label": style("metric_label", fontName=bold, fontSize=7.5, leading=10, textColor=muted),
        "metric_note": style("metric_note", fontSize=7.5, leading=10, textColor=muted),
        "insight_label": style("insight_label", fontSize=8, leading=11, textColor=muted),
        "insight_value": style("insight_value", fontName=bold, fontSize=10, leading=13.5, spaceBefore=2),
        "insight_detail": style("insight_detail", fontSize=8, leading=11, textColor=muted, spaceBefore=1),
        "box": style("box", fontSize=9, leading=13.5),
    }
    for name in ("cell", "cell_bold", "head"):
        s[name + "_right"] = ParagraphStyle(name + "_right", parent=s[name], alignment=TA_RIGHT)

    def paragraphs(text: str, base: ParagraphStyle) -> list:
        flow, bullets = [], []

        def flush() -> None:
            if bullets:
                flow.append(ListFlowable([ListItem(Paragraph(b, base), leftIndent=10) for b in bullets],
                                         bulletType="bullet", start="•", leftIndent=12, bulletFontSize=7))
                bullets.clear()

        for block in re.split(r"\n\s*\n", text):
            for raw in block.splitlines():
                item = re.match(r"^\s*(?:[-*•]|\d+[.)])\s+(.*)$", raw)
                if item:
                    bullets.append(_inline(item.group(1)))
                    continue
                flush()
                if raw.strip():
                    flow.append(Paragraph(_inline(raw.strip().lstrip("#").strip()), base))
            flush()
            flow.append(Spacer(1, 4))
        return flow[:-1] if flow and isinstance(flow[-1], Spacer) else flow

    def heading(text: str, aside: str = "") -> PdfTable:
        drawn = PdfTable([[Paragraph(_inline(text), s["h2"]), Paragraph(_inline(aside), s["subtle"])]],
                         colWidths=[width * 0.72, width * 0.28])
        drawn.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                                   ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                                   ("VALIGN", (0, 0), (-1, -1), "BOTTOM")]))
        return drawn

    def header() -> PdfTable:
        left = ([Paragraph(_inline(report.eyebrow.upper()), s["eyebrow"])] if report.eyebrow else []) + \
            [Paragraph(_inline(report.title), s["title"])]
        if report.organization:
            left.append(Paragraph(_inline(report.organization), s["org"]))
        if report.subtitle:
            left.append(Paragraph(_inline(report.subtitle), s["subtitle"]))
        right = [Paragraph(_inline(fmt.today(generated)), s["meta_strong"])] + \
            [Paragraph(_inline(item), s["meta"]) for item in report.details]
        drawn = PdfTable([[left, right]], colWidths=[width * 0.66, width * 0.34])
        drawn.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                   ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                                   ("BOTTOMPADDING", (0, 0), (-1, -1), 12), ("LINEBELOW", (0, 0), (-1, 0), 1.6, accent)]))
        return drawn

    def fitted(text: str, room: float, start: float, smallest: float) -> float:
        size = start
        while size > smallest and stringWidth(text, bold, size) > room:
            size -= 0.5
        return size

    def cards(views: dict[int, View]):
        made = []
        for metric in report.metrics:
            view = _data_section(report, views, metric.section)
            value = metric_value(metric, view, fmt) if view is not None else None
            if value is not None:
                i = _column_index(view, metric.column)
                money = (metric.format or (view.formats[i] if i is not None else "")) == "currency"
                made.append((metric, _plain(value), money))
        if not made:
            return None
        weights = [1.45 if money else 0.85 for _, _, money in made]
        gap = 7
        room = width - gap * (len(made) - 1)
        widths = [room * w / sum(weights) for w in weights]
        key_index = next((i for i, (_, _, money) in enumerate(made) if money), None)
        boxes = []
        for i, (metric, value, money) in enumerate(made):
            size = fitted(value, widths[i] - 20, 17, 9)
            content = [[Paragraph(_inline(metric.label), s["metric_label"])],
                       [Paragraph(value.replace("&", "&amp;"),
                                  style(f"v{i}", fontName=bold, fontSize=size, leading=size * 1.3,
                                        textColor=accent if i == key_index else ink))]]
            if metric.note:
                content.append([Paragraph(_inline(metric.note), s["metric_note"])])
            box = PdfTable(content, colWidths=[widths[i]], cornerRadii=[6, 6, 6, 6])
            box.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.7, key_line if i == key_index else line),
                                     ("BACKGROUND", (0, 0), (-1, -1), soft if i == key_index else colors.white),
                                     ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                                     ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                                     ("TOPPADDING", (0, 0), (-1, 0), 9), ("BOTTOMPADDING", (0, -1), (-1, -1), 9)]))
            boxes.append(box)
        row, column_widths = [], []
        for i, box in enumerate(boxes):
            row.append(box)
            column_widths.append(widths[i])
            if i < len(boxes) - 1:
                row.append("")
                column_widths.append(gap)
        outer = PdfTable([row], colWidths=column_widths)
        outer.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                                   ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        return outer

    def grid(section: Section, view: View) -> list:
        count = len(view.keys)
        right = [kind in ("number", "currency", "percent") for kind in view.formats]
        texts = [[_plain(fmt.value(value, view.formats[i], view.decimals[i])) for i, value in enumerate(row)]
                 for row in view.rows]
        totals = None
        if section.total and any(_summable(view, i) for i in range(count)):
            totals = []
            for i in range(count):
                if _summable(view, i):
                    numbers = [row[i] for row in view.all_rows if _is_number(row[i])]
                    totals.append(_plain(fmt.value(sum(numbers), view.formats[i], view.decimals[i])))
                else:
                    totals.append("")
            label_at = next((i for i in range(count) if not _summable(view, i)), None)
            if label_at is not None:
                totals[label_at] = words["total"]
        # Column widths from their content: numbers keep their width, text shares what is left.
        natural = []
        for i in range(count):
            # Names in the first column and the total row are bold, so they are measured bold.
            face = bold if i == 0 and not right[0] and count > 2 else regular
            widest = max([stringWidth(_plain(view.labels[i]), bold, 7.5)]
                         + [stringWidth(row[i], face, 8.5) for row in texts[:80]]
                         + ([stringWidth(totals[i], bold, 8.5)] if totals else []))
            natural.append(min(widest, 220) + 24)
        if sum(natural) <= width:
            spare = width - sum(natural)
            # Spare room goes to the text columns in proportion to their content, so names get it, not a status.
            grow = [i for i in range(count) if not right[i]] or list(range(count))
            weight = sum(natural[i] for i in grow) or 1
            widths = [natural[i] + (spare * natural[i] / weight if i in grow else 0) for i in range(count)]
        else:
            fixed = sum(natural[i] for i in range(count) if right[i])
            flexible = [i for i in range(count) if not right[i]]
            room = max(width - fixed, 40 * max(1, len(flexible)))
            share = sum(natural[i] for i in flexible) or 1
            widths = [natural[i] if right[i] else max(40, room * natural[i] / share) for i in range(count)]
            scale = width / sum(widths)
            widths = [w * scale for w in widths]
        cells = [[Paragraph(_inline(view.labels[i]), s["head_right"] if right[i] else s["head"]) for i in range(count)]]
        for row in texts:
            cells.append([Paragraph(_inline(value), s["cell_right"] if right[i] else
                                    (s["cell_bold"] if i == 0 and not right[0] and count > 2 else s["cell"]))
                          for i, value in enumerate(row)])
        if totals:
            cells.append([Paragraph(_inline(value), s["cell_bold_right"] if right[i] else s["cell_bold"])
                          for i, value in enumerate(totals)])
        drawn = PdfTable(cells, colWidths=widths, repeatRows=1, cornerRadii=[5, 5, 5, 5])
        commands = [("BACKGROUND", (0, 0), (-1, 0), soft), ("BOX", (0, 0), (-1, -1), 0.6, line),
                    ("LINEBELOW", (0, 0), (-1, -2), 0.5, line), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5.5),
                    ("LEFTPADDING", (0, 0), (-1, -1), 7), ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                    ("LEFTPADDING", (0, 0), (0, -1), 10), ("RIGHTPADDING", (-1, 0), (-1, -1), 10),
                    ("TOPPADDING", (0, 0), (-1, 0), 7), ("BOTTOMPADDING", (0, 0), (-1, 0), 7)]
        if totals:
            commands += [("BACKGROUND", (0, -1), (-1, -1), soft), ("LINEABOVE", (0, -1), (-1, -1), 0.8, hex_("#cddbd3"))]
        drawn.setStyle(TableStyle(commands))
        notes = [section.note] if section.note else []
        if section.table.total_rows > len(view.rows):
            notes.append(words["first_rows"].format(shown=fmt.value(len(view.rows), "number"),
                                                    total=fmt.value(section.table.total_rows, "number")))
        if section.table.partial:
            notes.append(words["partial"])
        return [drawn, *([Paragraph(_inline(" ".join(notes)), s["note"])] if notes else [])]

    def chart(view: View):
        value_index = next((i for i, kind in enumerate(view.formats) if kind in ("number", "currency")), None)
        label_index = next((i for i, kind in enumerate(view.formats) if kind in ("text", "date")), None)
        if value_index is None or label_index is None or not 2 <= len(view.rows) <= 24:
            return None
        values = [float(row[value_index]) if _is_number(row[value_index]) else 0.0 for row in view.rows]
        drawing = Drawing(width, 58 * mm)
        bars = VerticalBarChart()
        bars.x, bars.y, bars.width, bars.height = 42, 30, width - 50, 58 * mm - 42
        bars.data = [values]
        bars.categoryAxis.categoryNames = [_plain(fmt.value(row[label_index], view.formats[label_index]))[:16]
                                           for row in view.rows]
        for axis in (bars.categoryAxis, bars.valueAxis):
            axis.labels.fontName = regular
            axis.labels.fontSize = 7
            axis.labels.fillColor = muted
            axis.strokeColor = line
        bars.categoryAxis.labels.angle = 30 if len(view.rows) > 6 else 0
        bars.categoryAxis.labels.boxAnchor = "ne" if len(view.rows) > 6 else "n"
        bars.valueAxis.valueMin = min(0, min(values))
        bars.valueAxis.visibleGrid = True
        bars.valueAxis.gridStrokeColor = line
        bars.valueAxis.gridStrokeWidth = 0.4
        bars.valueAxis.labelTextFormat = lambda v: _plain(fmt.value(int(v) if float(v).is_integer() else v,
                                                                  view.formats[value_index]))
        bars.bars[0].fillColor = accent
        bars.bars[0].strokeColor = None
        bars.barWidth = 10
        drawing.add(bars)
        return drawing

    views = {i: view for i, section in enumerate(report.sections) if section.table is not None and section.table.rows
             and (view := view_of(section, fmt)) is not None}

    story = [header(), Spacer(1, 16)]
    summary_block = []
    picture = cards(views)
    if picture is not None:
        summary_block += [picture, Spacer(1, 10)]
    if report.summary:
        summary_block += paragraphs(report.summary, s["overview"])
    if summary_block:
        story += [KeepTogether([heading(words["summary"]), *summary_block]), Spacer(1, 16)]
    for index, section in enumerate(report.sections):
        view = views.get(index)
        aside = f"{fmt.value(section.table.total_rows, 'number')} {section.count_label}" \
            if view is not None and section.count_label else ""
        # A heading never ends a page alone; a long table then runs on, its header row repeated on each page.
        intro = paragraphs(section.text, body) + [Spacer(1, 8)] if section.text else []
        if view is not None:
            drawing = chart(view) if section.chart else None
            pieces = intro + ([drawing, Spacer(1, 6)] if drawing is not None else []) + grid(section, view)
        elif section.error or section.table is not None:
            pieces = intro + [Paragraph(_inline(words["failed"] if section.error else words["empty"]), s["note"])]
        else:
            pieces = paragraphs(section.text, body) if section.text else []
        story += [CondPageBreak(60 * mm), heading(section.heading, aside), *pieces, Spacer(1, 16)]
    highlights = []
    for insight in report.insights:
        lines = insight_lines(insight, _data_section(report, views, insight.section) if insight.pick else None, fmt)
        if lines is not None:
            cell = [Paragraph(_inline(insight.label), s["insight_label"]), Paragraph(_inline(lines[0]), s["insight_value"])]
            if lines[1]:
                cell.append(Paragraph(_inline(lines[1]), s["insight_detail"]))
            highlights.append(cell)
    if highlights:
        rows = [highlights[i:i + 2] + ([""] if len(highlights[i:i + 2]) == 1 else []) for i in range(0, len(highlights), 2)]
        grid_ = PdfTable(rows, colWidths=[width / 2] * 2)
        commands = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 14), ("TOPPADDING", (0, 0), (-1, -1), 8),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 10)]
        for r, row in enumerate(rows):
            for c, cell in enumerate(row):
                if cell:
                    commands.append(("LINEABOVE", (c, r), (c, r), 0.6, line))
        grid_.setStyle(TableStyle(commands))
        story += [KeepTogether([heading(words["highlights"]), grid_]), Spacer(1, 10)]
    if report.conclusion:
        box = PdfTable([[paragraphs(report.conclusion, s["box"])]], colWidths=[width], cornerRadii=[6, 6, 6, 6])
        box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), soft), ("BOX", (0, 0), (-1, -1), 0.6, line),
                                 ("LEFTPADDING", (0, 0), (-1, -1), 12), ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                                 ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 10)]))
        story.append(KeepTogether([heading(words["conclusion"]), box]))

    footer_name = _plain(report.organization or report.title)
    stamp = _plain(words["generated"].format(date=fmt.today(generated)))

    def footer(canvas, doc) -> None:
        canvas.saveState()
        canvas.setStrokeColor(line)
        canvas.setLineWidth(0.6)
        canvas.line(left_margin + frame_padding, 13 * mm, A4[0] - right_margin - frame_padding, 13 * mm)
        canvas.setFont(bold, 7.5)
        canvas.setFillColor(ink)
        canvas.drawString(left_margin + frame_padding, 9 * mm, footer_name[:90])
        canvas.setFont(regular, 7.5)
        canvas.setFillColor(muted)
        canvas.drawRightString(A4[0] - right_margin - frame_padding, 9 * mm, f"{stamp} · {words['page']} {doc.page}")
        canvas.restoreState()

    buffer = io.BytesIO()
    document = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=left_margin, rightMargin=right_margin, topMargin=15 * mm,
                                 bottomMargin=20 * mm, title=_plain(report.title), author=_plain(report.organization),
                                 creator=_plain(report.organization), producer=_plain(report.organization) or " ",
                                 subject=_plain(report.subtitle))
    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


# Storage --------------------------------------------------------------------------------

def filename_for(title: str, generated: datetime) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower().encode("ascii", "ignore").decode()).strip("-")[:60] or "report"
    return f"{slug}-{generated.strftime('%Y%m%d-%H%M')}.pdf"


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def store(db: Session, app_id: str, filename: str, content: bytes, trace: str,
          media_type: str = MEDIA_TYPE) -> tuple[str, ChatFile]:
    if len(content) > MAX_BYTES:
        raise HubError("FILE_TOO_LARGE", "The report is too large. Ask for fewer rows or sections.", 422)
    token = secrets.token_urlsafe(32)
    row = ChatFile(token_hash=_hash(token), app_id=app_id, filename=filename, media_type=media_type, content=content,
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
