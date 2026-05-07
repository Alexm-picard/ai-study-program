"""Tests for upload-content hazard scanning (PDF + DOCX)."""

import zipfile
from io import BytesIO

from api.security import scan_file_content


def _make_docx(members: dict[str, bytes]) -> bytes:
    """Assemble a minimal ZIP archive with the given member names/contents."""
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# PDF — active content detection
# ---------------------------------------------------------------------------


def test_pdf_with_javascript_is_rejected():
    content = b"%PDF-1.7\n" + b"A" * 100 + b"/JavaScript (alert(1))\n" + b"B" * 100
    ok, reason = scan_file_content(content, "PDF")
    assert ok is False
    assert "JavaScript" in reason or "active content" in reason


def test_pdf_with_launch_action_is_rejected():
    content = b"%PDF-1.7\n/Launch /F (payload.exe)\n"
    ok, _ = scan_file_content(content, "PDF")
    assert ok is False


def test_pdf_with_openaction_is_rejected():
    content = b"%PDF-1.7\n/OpenAction << /S /JavaScript /JS (1) >>\n"
    ok, _ = scan_file_content(content, "PDF")
    assert ok is False


def test_pdf_with_embedded_file_is_rejected():
    content = b"%PDF-1.7\n/EmbeddedFile 42 0 R\n"
    ok, reason = scan_file_content(content, "PDF")
    assert ok is False
    assert "EmbeddedFile" in reason


def test_benign_pdf_passes():
    content = b"%PDF-1.7\nlots of normal text about photosynthesis\n%%EOF"
    ok, reason = scan_file_content(content, "PDF")
    assert ok is True
    assert reason == "ok"


# ---------------------------------------------------------------------------
# DOCX — macro / ActiveX / embedded-executable detection
# ---------------------------------------------------------------------------


def test_docx_with_vba_macros_is_rejected():
    content = _make_docx(
        {
            "word/document.xml": b"<doc/>",
            "word/vbaProject.bin": b"fake-macro-bytes",
        }
    )
    ok, reason = scan_file_content(content, "DOCX")
    assert ok is False
    assert "macros" in reason.lower()


def test_docx_with_vba_data_xml_is_rejected():
    content = _make_docx({"word/vbaData.xml": b"<vba/>"})
    ok, _ = scan_file_content(content, "DOCX")
    assert ok is False


def test_docx_with_activex_is_rejected():
    content = _make_docx(
        {
            "word/document.xml": b"<doc/>",
            "word/activeX/activeX1.xml": b"<ax/>",
        }
    )
    ok, reason = scan_file_content(content, "DOCX")
    assert ok is False
    assert "ActiveX" in reason


def test_docx_with_embedded_executable_is_rejected():
    content = _make_docx(
        {
            "word/document.xml": b"<doc/>",
            "word/embeddings/payload.exe": b"MZ fake pe",
        }
    )
    ok, reason = scan_file_content(content, "DOCX")
    assert ok is False
    assert ".exe" in reason or "disallowed" in reason.lower()


def test_benign_docx_passes():
    content = _make_docx(
        {
            "word/document.xml": b"<doc>hello world</doc>",
            "[Content_Types].xml": b"<ct/>",
        }
    )
    ok, reason = scan_file_content(content, "DOCX")
    assert ok is True
    assert reason == "ok"


def test_docx_with_malformed_zip_is_rejected():
    ok, reason = scan_file_content(b"PK\x03\x04garbage", "DOCX")
    assert ok is False
    assert "ZIP" in reason or "valid" in reason.lower()


# ---------------------------------------------------------------------------
# Non-applicable types
# ---------------------------------------------------------------------------


def test_text_files_pass_scan():
    ok, reason = scan_file_content(b"plain content", "TEXT")
    assert ok is True
    assert reason == "ok"


def test_image_files_pass_scan():
    ok, reason = scan_file_content(b"\x89PNG\r\n\x1a\n...", "IMAGE")
    assert ok is True


def test_empty_content_is_rejected():
    ok, reason = scan_file_content(b"", "PDF")
    assert ok is False
    assert "empty" in reason.lower()
