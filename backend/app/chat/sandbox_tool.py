"""run_python: the assistant runs a short Python script in the code sandbox (when the app turned it on).

The sandbox has no network and no access to the app or the Hub; the script sees only the files attached to
the current message. It is offered to administrators' chats only, never to customers or public visitors.
"""

from mcp.types import Tool, ToolAnnotations

from app.errors import HubError
from app.privacy.pii_inspector import contains_pii, redact

NAME = "run_python"
MAX_CODE = 20_000
DEFAULT_TIMEOUT = 30
MAX_TIMEOUT = 60
# Runs per user per hour.
HOURLY_RUNS = 60

TOOL = Tool(
    name=NAME,
    title="Run Python",
    description=(
        "Run a short Python 3.12 script in an isolated sandbox without internet. The files attached to the user's "
        "current message are in the working folder under the names shown in [Attached: ...]. pandas, openpyxl, "
        "pdfplumber, pypdf and pillow are installed. Only stdout and stderr come back (up to 40,000 characters), so "
        "print what you need, for example totals or the rows you will change. Use it to read, check, total or "
        "reshape attached spreadsheets, PDFs or images. It cannot reach the app or change any data: prepare changes "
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


def payload(result: dict) -> dict:
    """What the model reads back: the output, with emails, phone numbers and ID numbers masked."""

    stdout, hidden_out = _masked(str(result.get("stdout") or ""))
    stderr, hidden_err = _masked(str(result.get("stderr") or ""))
    return {"success": True,
            "data": {"exit_code": result.get("exit_code"), "stdout": stdout, "stderr": stderr,
                     "timed_out": bool(result.get("timed_out")), "truncated": bool(result.get("truncated")),
                     "masked": hidden_out + hidden_err},
            "meta": {"contains_personal_data": False}}
