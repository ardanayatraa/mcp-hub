"""run_python: the assistant runs a short Python script in the code sandbox (when the app turned it on).

The sandbox has no network and no access to the app or the Hub; the script sees only the files attached to
the current message. It is offered to administrators' chats only, never to customers or public visitors.
"""

import base64
import binascii
import re

from mcp.types import Tool, ToolAnnotations

from app.errors import HubError
from app.privacy.pii_inspector import contains_pii, redact

NAME = "run_python"
MAX_CODE = 20_000
DEFAULT_TIMEOUT = 30
MAX_TIMEOUT = 60
# Runs per user per hour.
HOURLY_RUNS = 60
# Files a script may hand to the user, by extension.
OUTPUT_TYPES = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "pdf": "application/pdf", "csv": "text/csv", "txt": "text/plain", "md": "text/markdown",
    "json": "application/json", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
}
MAX_OUTPUTS = 5
MAX_OUTPUT_BYTES = 5 * 1024 * 1024
OUTPUT_NAME = re.compile(r"[^\w.\- ()]+", re.UNICODE)

TOOL = Tool(
    name=NAME,
    title="Run Python",
    description=(
        "Run a short Python 3.12 script in an isolated sandbox without internet. The files attached to the user's "
        "current message are in the working folder under the names shown in [Attached: ...]. pandas, openpyxl, "
        "pdfplumber, pypdf and pillow are installed. Only stdout and stderr come back (up to 40,000 characters), so "
        "print what you need, for example totals or the rows you will change. Use it to read, check, total or "
        "reshape attached spreadsheets, PDFs or images. To give the user a file, save it in the out/ folder, for "
        "example out/laporan-stok.docx: Word (python-docx), Excel (openpyxl), PowerPoint, PDF (reportlab), CSV or a "
        "chart image (matplotlib). Up to 5 files of 5 MB; each is shown to the user as a download button. Put in the "
        "data you already read with the app's tools. It cannot reach the app or change any data: prepare changes "
        "with the app's tools afterwards. Emails, phone numbers and ID numbers in the output are masked, so print "
        "totals, counts and other values instead."
    ),
    inputSchema={
        "type": "object",
        "properties": {
            "code": {"type": "string", "maxLength": MAX_CODE, "description": "The Python script to run."},
            "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": MAX_TIMEOUT,
                                "description": f"Time limit, {DEFAULT_TIMEOUT} seconds when left out."},
        },
        "required": ["code"],
        "additionalProperties": False,
    },
    annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False),
)


def arguments(value) -> tuple[str, int]:
    if not isinstance(value, dict) or set(value) - {"code", "timeout_seconds"}:
        raise HubError("INVALID_ARGUMENTS", "Send code and, optionally, timeout_seconds", 422)
    code, timeout = value.get("code"), value.get("timeout_seconds", DEFAULT_TIMEOUT)
    if not isinstance(code, str) or not code.strip() or len(code) > MAX_CODE:
        raise HubError("INVALID_ARGUMENTS", f"code must be Python of at most {MAX_CODE} characters", 422)
    if type(timeout) is not int or not 1 <= timeout <= MAX_TIMEOUT:
        raise HubError("INVALID_ARGUMENTS", f"timeout_seconds must be 1 to {MAX_TIMEOUT}", 422)
    return code, timeout


HIDDEN = ("(hidden: the output contained personal data such as emails, phone numbers or ID numbers. "
          "Print totals or other values without personal data.)")


def _masked(text: str) -> tuple[str, int]:
    text, count = redact(text)
    return (HIDDEN, count + 1) if contains_pii(text) else (text, count)


def outputs(result: dict) -> list[tuple[str, str, bytes]]:
    """The files the script saved for the user: (name, media type, bytes), checked again on the Hub's side."""

    kept = []
    for item in (result.get("files") or [])[:MAX_OUTPUTS] if isinstance(result.get("files"), list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not isinstance(item.get("data"), str):
            continue
        name = OUTPUT_NAME.sub("_", item["name"].replace("\\", "/").rsplit("/", 1)[-1]).strip(" .")[:100]
        extension = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if extension not in OUTPUT_TYPES:
            continue
        try:
            data = base64.b64decode(item["data"], validate=True)
        except (binascii.Error, ValueError):
            continue
        if data and len(data) <= MAX_OUTPUT_BYTES:
            kept.append((name, OUTPUT_TYPES[extension], data))
    return kept


def payload(result: dict) -> dict:
    """What the model reads back: the output, with emails, phone numbers and ID numbers masked."""

    stdout, hidden_out = _masked(str(result.get("stdout") or ""))
    stderr, hidden_err = _masked(str(result.get("stderr") or ""))
    return {"success": True,
            "data": {"exit_code": result.get("exit_code"), "stdout": stdout, "stderr": stderr,
                     "timed_out": bool(result.get("timed_out")), "truncated": bool(result.get("truncated")),
                     "masked": hidden_out + hidden_err,
                     "files_skipped": [str(item)[:160] for item in (result.get("files_skipped") or [])[:10]]
                     if isinstance(result.get("files_skipped"), list) else []},
            "meta": {"contains_personal_data": False}}
