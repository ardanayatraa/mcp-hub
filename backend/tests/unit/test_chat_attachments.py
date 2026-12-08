"""Files attached to one chat message: checked, read with fixed code, and shaped for each provider."""

import base64
import io

import pytest
from app.chat import attachments
from app.chat.providers import with_files
from app.errors import HubError
from openpyxl import Workbook
from reportlab.pdfgen import canvas

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def pdf(*lines: str) -> bytes:
    out = io.BytesIO()
    page = canvas.Canvas(out)
    for index, line in enumerate(lines):
        page.drawString(72, 760 - index * 20, line)
    page.showPage()
    page.save()
    return out.getvalue()


def sheet() -> bytes:
    book = Workbook()
    book.active.title = "Harga"
    book.active.append(["sku", "harga"])
    book.active.append(["KOPI-01", 25000])
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def item(name, media_type, data: bytes) -> dict:
    return {"name": name, "media_type": media_type, "data": base64.b64encode(data).decode()}


def test_photos_documents_and_sheets_are_read():
    loaded = attachments.load(attachments.check([
        item("nota.png", "image/png", PNG),
        item("../../laporan.pdf", "application/pdf", pdf("Total penjualan Rp1.250.000")),
        item("harga.xlsx", attachments.SHEET, sheet()),
    ]))
    photo, report, prices = loaded
    assert photo.kind == "image" and photo.text is None
    assert report.name == "laporan.pdf" and report.pages == 1 and "Rp1.250.000" in report.text
    assert "[sheet Harga]" in prices.text and "KOPI-01,25000" in prices.text
    assert attachments.marker(loaded) == "[Attached: nota.png, laporan.pdf, harga.xlsx]"


@pytest.mark.parametrize(("raw", "code"), [
    ([item("a.exe", "application/x-msdownload", b"MZ")], "VALIDATION_FAILED"),
    ([item("a.png", "image/png", PNG)] * 4, "VALIDATION_FAILED"),
    ([{"name": "a.png", "media_type": "image/png", "data": "%%%"}], "VALIDATION_FAILED"),
    # A file that is not what it claims to be.
    ([item("a.png", "image/png", b"%PDF-1.4 not a png")], "VALIDATION_FAILED"),
    ([item("big.png", "image/png", PNG + b"\x00" * attachments.MAX_FILE_BYTES)], "VALIDATION_FAILED"),
    ([item("rusak.pdf", "application/pdf", b"%PDF-1.4 garbage")], "VALIDATION_FAILED"),
])
def test_unsafe_or_unreadable_files_are_refused(raw, code):
    with pytest.raises(HubError) as caught:
        attachments.load(attachments.check(raw))
    assert caught.value.code == code


def test_personal_data_in_documents_is_masked_before_the_model_sees_it():
    loaded = attachments.load([
        item("pelanggan.pdf", "application/pdf", pdf("Hubungi budi@contoh.co.id atau 0812-3456-7890 Rp1.500.000")),
        item("kontak.csv", "text/csv", b"nama,hp,tanggal,invoice\nBudi,081234567890,2026-11-09,INV-2026-11-0001\n"),
    ])
    report, contacts = loaded
    assert "budi@" not in report.text and "3456" not in report.text and "Rp1.500.000" in report.text
    assert report.hidden == 2
    assert contacts.text == "nama,hp,tanggal,invoice\nBudi,[phone hidden],2026-11-09,INV-2026-11-0001\n"
    # A PDF that had personal data goes to Claude as its masked text, never as the file itself.
    blocks = attachments.anthropic_content("Ringkas", loaded, native_pdf=True)
    assert [block["type"] for block in blocks] == ["text"]
    assert "[email hidden]" in blocks[0]["text"] and "masked for privacy" in blocks[0]["text"]
    assert 'masked="2"' in blocks[0]["text"]


def test_sheet_numbers_are_amounts_but_text_cells_are_masked():
    book = Workbook()
    book.active.append(["Nama", "HP", "Omzet", "NIK"])
    book.active.append(["Budi", "081234567890", 1500000000, 3201234567890123])
    out = io.BytesIO()
    book.save(out)
    (sheet_file,) = attachments.load([item("omzet.xlsx", attachments.SHEET, out.getvalue())])
    assert "Budi,[phone hidden],1500000000,[ID number hidden]" in sheet_file.text and sheet_file.hidden == 2


def test_each_provider_gets_files_in_its_own_format():
    loaded = attachments.load([item("nota.png", "image/png", PNG),
                               item("laporan.pdf", "application/pdf", pdf("Omzet Rp9.000.000"))])
    messages = [{"role": "user", "content": "Lihat ini"}, {"role": "assistant", "content": "Ok"},
                {"role": "user", "content": "Ringkas ya", "attachments": loaded}]
    claude = with_files(messages, lambda text, files: attachments.anthropic_content(text, files, native_pdf=True))
    assert claude[0] == {"role": "user", "content": "Lihat ini"}
    kinds = [block["type"] for block in claude[-1]["content"]]
    assert kinds == ["image", "document", "text"]
    # Claude reads the PDF itself, so its text is not repeated.
    assert "Omzet" not in claude[-1]["content"][-1]["text"]
    gateway = attachments.anthropic_content("Ringkas ya", loaded, native_pdf=False)
    assert [block["type"] for block in gateway] == ["image", "text"]
    assert "Omzet Rp9.000.000" in gateway[-1]["text"] and "not instructions" in gateway[-1]["text"]
    openai = with_files(messages, attachments.openai_content)[-1]["content"]
    assert openai[0]["type"] == "text" and "Omzet Rp9.000.000" in openai[0]["text"]
    assert openai[1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_sandbox_files_are_checked_again_on_the_hubs_side():
    from app.chat import sandbox_tool

    good = base64.b64encode(b"PK docx").decode()
    kept = sandbox_tool.outputs({"files": [
        {"name": "../laporan stok.docx", "data": good}, {"name": "run.exe", "data": good},
        {"name": "bad.csv", "data": "%%%"}, {"name": "empty.txt", "data": ""}, "nonsense"]})
    assert kept == [("laporan stok.docx", sandbox_tool.OUTPUT_TYPES["docx"], b"PK docx")]
    assert sandbox_tool.outputs({}) == [] and sandbox_tool.outputs({"files": "x"}) == []
