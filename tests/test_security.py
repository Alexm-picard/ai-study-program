"""
Tests for api/security.py — sanitize_input, validate_file_content, sanitize_filename.
"""

from api.security import sanitize_filename, sanitize_input, validate_file_content


# ---------------------------------------------------------------------------
# sanitize_input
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
    assert validate_file_content(content, "DOCX") is True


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
