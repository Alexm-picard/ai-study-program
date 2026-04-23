"""
Tests for api/security.py — sanitize_input/sanitize_display_text (display contexts),
validate_prompt (LLM contexts), validate_file_content, sanitize_filename.
"""

from api.security import (
    sanitize_filename,
    sanitize_input,
    validate_file_content,
)

# ---------------------------------------------------------------------------
# sanitize_display_text / sanitize_input (display/storage contexts)
# ---------------------------------------------------------------------------


def test_sanitize_input_strips_html_tags():
    result = sanitize_input("<script>alert('xss')</script>Hello")
    assert "<script>" not in result
    assert "Hello" in result


def test_sanitize_input_returns_empty_when_given_empty_string():
    result = sanitize_input("")
    assert result == ""


def test_sanitize_input_truncates_when_max_length_specified():
    long_text = "a" * 200
    result = sanitize_input(long_text, max_length=50)
    assert len(result) == 50


def test_sanitize_input_does_not_truncate_when_within_max_length():
    text = "short text"
    result = sanitize_input(text, max_length=100)
    assert result == text


def test_sanitize_input_strips_nested_html():
    result = sanitize_input("<p><b>Bold</b> text</p>")
    assert "<p>" not in result
    assert "<b>" not in result
    assert "Bold" in result
    assert "text" in result


def test_sanitize_input_none_max_length_returns_full_text():
    text = "a" * 1000
    result = sanitize_input(text, max_length=None)
    assert len(result) == 1000


# ---------------------------------------------------------------------------
# validate_file_content
# ---------------------------------------------------------------------------


def test_validate_file_content_returns_false_for_empty_bytes():
    assert validate_file_content(b"", "TEXT") is False


def test_validate_file_content_returns_false_for_tiny_content():
    assert validate_file_content(b"tiny", "TEXT") is False


def test_validate_file_content_returns_true_for_valid_text():
    content = b"Hello world this is a text document with enough content"
    assert validate_file_content(content, "TEXT") is True


def test_validate_file_content_validates_pdf_magic_bytes():
    # Valid PDF starts with %PDF
    valid_pdf = b"%PDF-1.4 some content here that is long enough"
    assert validate_file_content(valid_pdf, "PDF") is True


def test_validate_file_content_rejects_pdf_with_wrong_magic():
    # Wrong magic bytes
    bad_pdf = b"NOTAPDF some random content that is long enough"
    assert validate_file_content(bad_pdf, "PDF") is False


def test_validate_file_content_validates_jpeg_magic_bytes():
    jpeg_magic = b"\xff\xd8\xff" + b"\x00" * 20
    assert validate_file_content(jpeg_magic, "IMAGE") is True


def test_validate_file_content_validates_png_magic_bytes():
    png_magic = b"\x89PNG" + b"\x00" * 20
    assert validate_file_content(png_magic, "IMAGE") is True


def test_validate_file_content_rejects_image_with_wrong_magic():
    bad_image = b"NOTANIMAGE random bytes long enough to pass length check here"
    assert validate_file_content(bad_image, "IMAGE") is False


def test_validate_file_content_validates_mp3_magic_bytes():
    mp3_magic = b"ID3" + b"\x00" * 20
    assert validate_file_content(mp3_magic, "AUDIO") is True


def test_validate_file_content_validates_wav_magic_bytes():
    wav_magic = b"RIFF" + b"\x00" * 20
    assert validate_file_content(wav_magic, "AUDIO") is True


def test_validate_file_content_unknown_file_type_returns_true_when_large_enough():
    # Unknown type — no magic number check, only length
    content = b"some unknown file type content that is long enough"
    assert validate_file_content(content, "UNKNOWN_TYPE") is True


def test_validate_file_content_validates_docx_zip_signature():
    # DOCX files are ZIP archives and must start with PK\x03\x04
    valid_docx = b"PK\x03\x04" + b"\x00" * 40
    assert validate_file_content(valid_docx, "DOCX") is True


def test_validate_file_content_rejects_docx_without_zip_signature():
    bad_docx = b"NOTAZIP random bytes long enough to pass length check here"
    assert validate_file_content(bad_docx, "DOCX") is False


def test_validate_file_content_rejects_binary_masquerading_as_text():
    # A binary blob (e.g. PE header) should not pass TEXT validation
    bad_text = b"MZ\x90\x00\x03\x00\x00\x00\x04\x00\x00\x00\xff\xff\x00\x00"
    assert validate_file_content(bad_text, "TEXT") is False


def test_validate_file_content_rejects_audio_with_wrong_magic():
    bad_audio = b"NOTAUDIO random bytes long enough to pass length check here"
    assert validate_file_content(bad_audio, "AUDIO") is False


# ---------------------------------------------------------------------------
# sanitize_filename
# ---------------------------------------------------------------------------


def test_sanitize_filename_removes_path_separators():
    result = sanitize_filename("../../etc/passwd")
    assert "/" not in result
    assert ".." not in result


def test_sanitize_filename_removes_backslashes():
    result = sanitize_filename("path\\to\\file.txt")
    assert "\\" not in result


def test_sanitize_filename_replaces_dotdot():
    result = sanitize_filename("file..name.txt")
    assert ".." not in result


def test_sanitize_filename_removes_null_bytes():
    result = sanitize_filename("file\x00name.txt")
    assert "\x00" not in result


def test_sanitize_filename_returns_unnamed_for_empty_string():
    result = sanitize_filename("")
    assert result == "unnamed"


def test_sanitize_filename_truncates_long_names_preserving_extension():
    long_name = "a" * 300 + ".pdf"
    result = sanitize_filename(long_name)
    assert len(result) <= 255
    assert result.endswith(".pdf")


def test_sanitize_filename_truncates_long_names_without_extension():
    long_name = "a" * 300
    result = sanitize_filename(long_name)
    assert len(result) <= 255


def test_sanitize_filename_returns_valid_normal_filename():
    result = sanitize_filename("lecture_notes.pdf")
    assert result == "lecture_notes.pdf"


# ---------------------------------------------------------------------------
# EncryptionService — encrypt / decrypt (services/encryption.py lines 32, 44)
# ---------------------------------------------------------------------------


def test_encryption_service_encrypt_returns_bytes():
    """encrypt() returns bytes (line 32)."""
    from services.encryption import EncryptionService

    svc = EncryptionService()
    result = svc.encrypt("hello world")
    assert isinstance(result, bytes)
    assert len(result) > 0


def test_encryption_service_decrypt_returns_original_string():
    """decrypt() reverses encrypt() (line 44)."""
    from services.encryption import EncryptionService

    svc = EncryptionService()
    plaintext = "test token value"
    ciphertext = svc.encrypt(plaintext)
    decrypted = svc.decrypt(ciphertext)
    assert decrypted == plaintext


# ---------------------------------------------------------------------------
# validate_prompt (LLM input — must NOT strip HTML/special chars)
# ---------------------------------------------------------------------------


def test_validate_prompt_returns_text_unchanged():
    from api.security import validate_prompt

    assert validate_prompt("What is photosynthesis?") == "What is photosynthesis?"


def test_validate_prompt_preserves_angle_brackets():
    """Angle brackets in scientific/code queries must survive (not bleach-stripped)."""
    from api.security import validate_prompt

    result = validate_prompt("<protein> binding to <receptor>", max_length=200)
    assert "<protein>" in result
    assert "<receptor>" in result


def test_validate_prompt_strips_leading_trailing_whitespace():
    from api.security import validate_prompt

    assert validate_prompt("  hello  ") == "hello"


def test_validate_prompt_raises_on_empty_string():
    import pytest

    from api.security import validate_prompt

    with pytest.raises(ValueError):
        validate_prompt("")


def test_validate_prompt_raises_on_whitespace_only():
    import pytest

    from api.security import validate_prompt

    with pytest.raises(ValueError):
        validate_prompt("   ")


def test_validate_prompt_truncates_at_max_length():
    from api.security import validate_prompt

    long_text = "x" * 2000
    result = validate_prompt(long_text, max_length=500)
    assert len(result) == 500


def test_validate_prompt_does_not_raise_on_html_only_text():
    """<b></b> is non-empty content — no longer treated as empty after validate_prompt."""
    from api.security import validate_prompt

    result = validate_prompt("<b></b>")
    assert result == "<b></b>"


def test_sanitize_display_text_strips_html():
    """sanitize_display_text still strips HTML for UI-rendered contexts."""
    from api.security import sanitize_display_text

    result = sanitize_display_text("<script>xss</script>Hello")
    assert "<script>" not in result
    assert "Hello" in result
