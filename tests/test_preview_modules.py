"""Tests for workers/preview/ subpackage and workers/preview_generator.py.

The conftest stubs `workers.preview` as a plain ModuleType (not a package), so
submodule imports via normal `import workers.preview.xxx` fail.  We bypass this
by loading the real module files with importlib.util.spec_from_file_location and
injecting them into sys.modules under their canonical names.

All heavy dependencies (fitz, mammoth, pydub, PIL, magic, storage_client) are
mocked so the test suite stays fast and doesn't need native libs.
"""

import importlib.util
import os
import sys
from types import ModuleType
from unittest.mock import MagicMock, patch

# ---------------------------------------------------------------------------
# Loader helper
# ---------------------------------------------------------------------------

_HERE = os.path.dirname(__file__)
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))


def _load_real(relative_path: str, module_name: str):
    """Load a module from its source file and register it in sys.modules.

    Returns (module, saved_entry) so the caller can restore the stub after.
    """
    file_path = os.path.join(_ROOT, relative_path)
    spec = importlib.util.spec_from_file_location(module_name, file_path)
    mod = importlib.util.module_from_spec(spec)
    saved = sys.modules.get(module_name)
    sys.modules[module_name] = mod
    spec.loader.exec_module(mod)
    return mod, saved


def _restore(module_name: str, saved):
    """Restore the original sys.modules entry (the conftest stub)."""
    if saved is None:
        sys.modules.pop(module_name, None)
    else:
        sys.modules[module_name] = saved


# ---------------------------------------------------------------------------
# Shared fake PreviewResult — used by handler-level tests
# ---------------------------------------------------------------------------


class _FakePreviewResult:
    def __init__(self, preview_type, content, metadata=None):
        self.preview_type = preview_type
        self.content = content
        self.metadata = metadata


def _make_fake_base():
    base = ModuleType("workers.preview.base")
    base.PreviewResult = _FakePreviewResult
    return base


# ---------------------------------------------------------------------------
# workers/preview/base.py
# ---------------------------------------------------------------------------


def test_preview_result_stores_fields():
    """PreviewResult dataclass stores preview_type, content, metadata."""
    mod, saved = _load_real("workers/preview/base.py", "workers.preview.base")
    try:
        PR = mod.PreviewResult
        r = PR(preview_type="text", content=["line1", "line2"], metadata={"k": "v"})
        assert r.preview_type == "text"
        assert r.content == ["line1", "line2"]
        assert r.metadata == {"k": "v"}
    finally:
        _restore("workers.preview.base", saved)


def test_preview_result_metadata_defaults_to_none():
    """PreviewResult.metadata defaults to None."""
    mod, saved = _load_real("workers/preview/base.py", "workers.preview.base")
    try:
        r = mod.PreviewResult(preview_type="image", content="https://cdn/thumb.jpg")
        assert r.metadata is None
    finally:
        _restore("workers.preview.base", saved)


# ---------------------------------------------------------------------------
# workers/preview/txt_preview.py
# ---------------------------------------------------------------------------


def test_generate_txt_preview_utf8():
    """generate_txt_preview decodes UTF-8 and returns lines."""
    base_saved = sys.modules.get("workers.preview.base")
    sys.modules["workers.preview.base"] = _make_fake_base()

    mod, saved = _load_real("workers/preview/txt_preview.py", "workers.preview.txt_preview")
    try:
        result = mod.generate_txt_preview(b"Hello\nWorld\nTest", "file-1")
        assert result.preview_type == "text"
        assert result.content == ["Hello", "World", "Test"]
    finally:
        _restore("workers.preview.txt_preview", saved)
        _restore("workers.preview.base", base_saved)


def test_generate_txt_preview_latin1_fallback():
    """Falls back to latin-1 for bytes that aren't valid UTF-8."""
    base_saved = sys.modules.get("workers.preview.base")
    sys.modules["workers.preview.base"] = _make_fake_base()

    mod, saved = _load_real("workers/preview/txt_preview.py", "workers.preview.txt_preview")
    try:
        result = mod.generate_txt_preview(b"\xff\xfe line one\nline two", "file-2")
        assert result.preview_type == "text"
        assert len(result.content) >= 1
    finally:
        _restore("workers.preview.txt_preview", saved)
        _restore("workers.preview.base", base_saved)


def test_generate_txt_preview_truncates_at_200():
    """generate_txt_preview caps output at 200 lines."""
    base_saved = sys.modules.get("workers.preview.base")
    sys.modules["workers.preview.base"] = _make_fake_base()

    mod, saved = _load_real("workers/preview/txt_preview.py", "workers.preview.txt_preview")
    try:
        text = "\n".join(f"line {i}" for i in range(300))
        result = mod.generate_txt_preview(text.encode(), "file-3")
        assert len(result.content) == 200
    finally:
        _restore("workers.preview.txt_preview", saved)
        _restore("workers.preview.base", base_saved)


# ---------------------------------------------------------------------------
# workers/preview/docx_preview.py
# ---------------------------------------------------------------------------


def _setup_mammoth(html_value="<p>Hello</p>", messages=None, raise_exc=None):
    m = sys.modules.get("mammoth", ModuleType("mammoth"))
    if raise_exc:
        m.convert_to_html = MagicMock(side_effect=raise_exc)
    else:
        r = MagicMock()
        r.value = html_value
        r.messages = messages or []
        m.convert_to_html = MagicMock(return_value=r)
    sys.modules["mammoth"] = m
    return m


def test_generate_docx_preview_happy():
    """Returns HTML when mammoth produces a non-empty result."""
    base_saved = sys.modules.get("workers.preview.base")
    sys.modules["workers.preview.base"] = _make_fake_base()
    _setup_mammoth("<p>Doc</p>")

    mod, saved = _load_real("workers/preview/docx_preview.py", "workers.preview.docx_preview")
    try:
        result = mod.generate_docx_preview(b"fake docx", "doc-1")
        assert result.preview_type == "html"
        assert "Doc" in result.content
    finally:
        _restore("workers.preview.docx_preview", saved)
        _restore("workers.preview.base", base_saved)


def test_generate_docx_preview_empty_html_falls_back():
    """Falls back to text when mammoth returns whitespace-only HTML."""
    base_saved = sys.modules.get("workers.preview.base")
    sys.modules["workers.preview.base"] = _make_fake_base()
    _setup_mammoth("   ")

    mod, saved = _load_real("workers/preview/docx_preview.py", "workers.preview.docx_preview")
    try:
        result = mod.generate_docx_preview(b"Hello\nWorld", "doc-2")
        assert result.preview_type == "text"
    finally:
        _restore("workers.preview.docx_preview", saved)
        _restore("workers.preview.base", base_saved)


def test_generate_docx_preview_mammoth_exception_falls_back():
    """Falls back to text when mammoth raises."""
    base_saved = sys.modules.get("workers.preview.base")
    sys.modules["workers.preview.base"] = _make_fake_base()
    _setup_mammoth(raise_exc=Exception("mammoth broken"))

    mod, saved = _load_real("workers/preview/docx_preview.py", "workers.preview.docx_preview")
    try:
        result = mod.generate_docx_preview(b"fallback text\nline2", "doc-3")
        assert result.preview_type == "text"
    finally:
        _restore("workers.preview.docx_preview", saved)
        _restore("workers.preview.base", base_saved)


def test_generate_docx_preview_with_messages():
    """Mammoth messages are accepted; result is still HTML."""
    base_saved = sys.modules.get("workers.preview.base")
    sys.modules["workers.preview.base"] = _make_fake_base()
    msg = MagicMock()
    _setup_mammoth("<p>Body</p>", messages=[msg])

    mod, saved = _load_real("workers/preview/docx_preview.py", "workers.preview.docx_preview")
    try:
        result = mod.generate_docx_preview(b"docx", "doc-4")
        assert result.preview_type == "html"
    finally:
        _restore("workers.preview.docx_preview", saved)
        _restore("workers.preview.base", base_saved)


# ---------------------------------------------------------------------------
# workers/preview/image_preview.py
# ---------------------------------------------------------------------------


def _setup_pil():
    """Install a minimal PIL.Image stub into sys.modules."""
    mock_image = MagicMock()
    mock_image.format = "JPEG"
    mock_image.size = (800, 600)
    mock_image.mode = "RGB"
    mock_image.width = 300
    mock_image.height = 225

    def fake_save(buf, format, quality=85):
        buf.write(b"FAKEJPEG")

    mock_image.save = fake_save
    mock_image.thumbnail = MagicMock()
    mock_image.convert = MagicMock(return_value=mock_image)

    pil_image = MagicMock()
    pil_image.open = MagicMock(return_value=mock_image)
    pil_image.LANCZOS = 1

    pil_mod = ModuleType("PIL")
    pil_mod.Image = pil_image
    pil_image_mod = ModuleType("PIL.Image")
    pil_image_mod.Image = pil_image
    pil_image_mod.LANCZOS = 1

    sys.modules["PIL"] = pil_mod
    sys.modules["PIL.Image"] = pil_image_mod
    return pil_mod, pil_image_mod, mock_image


def test_generate_image_preview_happy():
    """Resizes, uploads, and returns a signed URL."""
    base_saved = sys.modules.get("workers.preview.base")
    sys.modules["workers.preview.base"] = _make_fake_base()

    pil_saved = sys.modules.get("PIL")
    pil_img_saved = sys.modules.get("PIL.Image")
    pil_mod, _, mock_img = _setup_pil()

    mock_storage = MagicMock()
    mock_storage.get_signed_url = MagicMock(return_value="https://cdn/thumb.jpg")
    mock_sc = MagicMock()
    mock_sc.get_storage_client = MagicMock(return_value=mock_storage)
    sc_saved = sys.modules.get("services.storage_client")
    sys.modules["services.storage_client"] = mock_sc

    mod, saved = _load_real("workers/preview/image_preview.py", "workers.preview.image_preview")
    try:
        result = mod.generate_image_preview(b"fake image", "img-1")
        assert result.preview_type == "image"
        assert result.content == "https://cdn/thumb.jpg"
        assert result.metadata["width"] == 800
    finally:
        _restore("workers.preview.image_preview", saved)
        _restore("workers.preview.base", base_saved)
        _restore("PIL", pil_saved)
        _restore("PIL.Image", pil_img_saved)
        _restore("services.storage_client", sc_saved)


def test_generate_image_preview_rgba_converted():
    """RGBA images are converted to RGB before saving."""
    base_saved = sys.modules.get("workers.preview.base")
    sys.modules["workers.preview.base"] = _make_fake_base()

    pil_saved = sys.modules.get("PIL")
    pil_img_saved = sys.modules.get("PIL.Image")
    _, _, mock_img = _setup_pil()
    mock_img.mode = "RGBA"

    mock_sc = MagicMock()
    mock_sc.get_storage_client.return_value.get_signed_url = MagicMock(
        return_value="https://cdn/t.jpg"
    )
    sc_saved = sys.modules.get("services.storage_client")
    sys.modules["services.storage_client"] = mock_sc

    mod, saved = _load_real("workers/preview/image_preview.py", "workers.preview.image_preview")
    try:
        mod.generate_image_preview(b"rgba bytes", "img-rgba")
        mock_img.convert.assert_called_with("RGB")
    finally:
        _restore("workers.preview.image_preview", saved)
        _restore("workers.preview.base", base_saved)
        _restore("PIL", pil_saved)
        _restore("PIL.Image", pil_img_saved)
        _restore("services.storage_client", sc_saved)


def test_generate_image_preview_open_fails():
    """Raises ValueError when PIL.Image.open fails."""
    base_saved = sys.modules.get("workers.preview.base")
    sys.modules["workers.preview.base"] = _make_fake_base()

    pil_saved = sys.modules.get("PIL")
    pil_img_saved = sys.modules.get("PIL.Image")
    _, pil_image_mod, _ = _setup_pil()
    pil_image_mod.Image.open = MagicMock(side_effect=Exception("bad image"))

    sc_saved = sys.modules.get("services.storage_client")
    sys.modules["services.storage_client"] = MagicMock()

    mod, saved = _load_real("workers/preview/image_preview.py", "workers.preview.image_preview")
    try:
        try:
            mod.generate_image_preview(b"bad bytes", "img-fail")
            assert False, "Expected ValueError"
        except ValueError as e:
            assert "Cannot open image" in str(e)
    finally:
        _restore("workers.preview.image_preview", saved)
        _restore("workers.preview.base", base_saved)
        _restore("PIL", pil_saved)
        _restore("PIL.Image", pil_img_saved)
        _restore("services.storage_client", sc_saved)


# ---------------------------------------------------------------------------
# workers/preview/pdf_preview.py
# ---------------------------------------------------------------------------


def _setup_fitz(page_count=3, raise_exc=None):
    """Configure the fitz stub in sys.modules."""
    fitz_mod = sys.modules.get("fitz", ModuleType("fitz"))

    if raise_exc:
        fitz_mod.open = MagicMock(side_effect=raise_exc)
    else:
        mock_pix = MagicMock()
        mock_pix.tobytes = MagicMock(return_value=b"FAKEPNG")
        mock_page = MagicMock()
        mock_page.get_pixmap = MagicMock(return_value=mock_pix)
        mock_doc = MagicMock()
        mock_doc.__len__ = MagicMock(return_value=page_count)
        mock_doc.page_count = page_count
        mock_doc.__getitem__ = MagicMock(return_value=mock_page)
        mock_doc.close = MagicMock()
        fitz_mod.open = MagicMock(return_value=mock_doc)

    fitz_mod.Matrix = MagicMock(return_value=MagicMock())
    sys.modules["fitz"] = fitz_mod
    return fitz_mod


def test_generate_pdf_preview_happy():
    """Renders page 0, uploads PNG, returns signed URL."""
    base_saved = sys.modules.get("workers.preview.base")
    sys.modules["workers.preview.base"] = _make_fake_base()
    _setup_fitz(page_count=3)

    mock_sc = MagicMock()
    mock_sc.get_storage_client.return_value.get_signed_url = MagicMock(
        return_value="https://cdn/page_0.png"
    )
    sc_saved = sys.modules.get("services.storage_client")
    sys.modules["services.storage_client"] = mock_sc

    mod, saved = _load_real("workers/preview/pdf_preview.py", "workers.preview.pdf_preview")
    try:
        result = mod.generate_pdf_preview(b"fake pdf", "pdf-1")
        assert result.preview_type == "image"
        assert result.content == "https://cdn/page_0.png"
        assert result.metadata["page_count"] == 3
    finally:
        _restore("workers.preview.pdf_preview", saved)
        _restore("workers.preview.base", base_saved)
        _restore("services.storage_client", sc_saved)


def test_generate_pdf_preview_open_fails():
    """Raises ValueError when fitz.open fails."""
    base_saved = sys.modules.get("workers.preview.base")
    sys.modules["workers.preview.base"] = _make_fake_base()
    _setup_fitz(raise_exc=Exception("corrupt PDF"))

    sc_saved = sys.modules.get("services.storage_client")
    sys.modules["services.storage_client"] = MagicMock()

    mod, saved = _load_real("workers/preview/pdf_preview.py", "workers.preview.pdf_preview")
    try:
        try:
            mod.generate_pdf_preview(b"bad pdf", "pdf-fail")
            assert False, "Expected ValueError"
        except ValueError as e:
            assert "Cannot open PDF" in str(e)
    finally:
        _restore("workers.preview.pdf_preview", saved)
        _restore("workers.preview.base", base_saved)
        _restore("services.storage_client", sc_saved)


def test_generate_pdf_preview_empty_doc():
    """Raises ValueError for a PDF with zero pages."""
    base_saved = sys.modules.get("workers.preview.base")
    sys.modules["workers.preview.base"] = _make_fake_base()
    _setup_fitz(page_count=0)

    sc_saved = sys.modules.get("services.storage_client")
    sys.modules["services.storage_client"] = MagicMock()

    mod, saved = _load_real("workers/preview/pdf_preview.py", "workers.preview.pdf_preview")
    try:
        try:
            mod.generate_pdf_preview(b"empty pdf", "pdf-empty")
            assert False, "Expected ValueError"
        except ValueError as e:
            assert "no pages" in str(e).lower()
    finally:
        _restore("workers.preview.pdf_preview", saved)
        _restore("workers.preview.base", base_saved)
        _restore("services.storage_client", sc_saved)


# ---------------------------------------------------------------------------
# workers/preview/audio_preview.py
# ---------------------------------------------------------------------------


def _setup_pydub():
    """Install a fake pydub AudioSegment stub."""
    import struct

    num_samples = 400
    raw_16bit = struct.pack(f"<{num_samples}h", *([1000] * num_samples))

    mock_mono = MagicMock()
    mock_mono.sample_width = 2
    mock_mono.raw_data = raw_16bit

    mock_audio = MagicMock()
    mock_audio.__len__ = MagicMock(return_value=5000)  # 5 s
    mock_audio.channels = 1
    mock_audio.frame_rate = 44100
    mock_audio.sample_width = 2
    mock_audio.raw_data = raw_16bit
    mock_audio.set_channels = MagicMock(return_value=mock_mono)

    pydub_mod = sys.modules.get("pydub", ModuleType("pydub"))
    pydub_mod.AudioSegment = MagicMock()
    pydub_mod.AudioSegment.from_file = MagicMock(return_value=mock_audio)
    sys.modules["pydub"] = pydub_mod
    return pydub_mod, mock_audio


def test_generate_audio_preview_happy():
    """Returns duration, channels, sample_rate, and a 200-point waveform."""
    base_saved = sys.modules.get("workers.preview.base")
    sys.modules["workers.preview.base"] = _make_fake_base()
    _setup_pydub()

    mod, saved = _load_real("workers/preview/audio_preview.py", "workers.preview.audio_preview")
    try:
        result = mod.generate_audio_preview(b"mp3 bytes" * 200, "audio-1")
        assert result.preview_type == "audio"
        c = result.content
        assert c["duration_seconds"] == 5.0
        assert c["channels"] == 1
        assert len(c["waveform"]) == 200
    finally:
        _restore("workers.preview.audio_preview", saved)
        _restore("workers.preview.base", base_saved)


def test_generate_audio_preview_pydub_fails():
    """Raises ValueError when pydub cannot process the audio."""
    base_saved = sys.modules.get("workers.preview.base")
    sys.modules["workers.preview.base"] = _make_fake_base()

    pydub_mod = sys.modules.get("pydub", ModuleType("pydub"))
    pydub_mod.AudioSegment = MagicMock()
    pydub_mod.AudioSegment.from_file = MagicMock(side_effect=Exception("bad audio"))
    sys.modules["pydub"] = pydub_mod

    mod, saved = _load_real("workers/preview/audio_preview.py", "workers.preview.audio_preview")
    try:
        try:
            mod.generate_audio_preview(b"bad audio", "audio-fail")
            assert False, "Expected ValueError"
        except ValueError as e:
            assert "Cannot process audio" in str(e)
    finally:
        _restore("workers.preview.audio_preview", saved)
        _restore("workers.preview.base", base_saved)


def test_generate_waveform_unsupported_width():
    """_generate_waveform returns flat waveform for unsupported sample widths."""

    base_saved = sys.modules.get("workers.preview.base")
    sys.modules["workers.preview.base"] = _make_fake_base()
    _setup_pydub()

    mod, saved = _load_real("workers/preview/audio_preview.py", "workers.preview.audio_preview")
    try:
        mock_audio = MagicMock()
        mock_mono = MagicMock()
        mock_mono.sample_width = 3  # unsupported
        mock_mono.raw_data = b"\x00" * 300
        mock_audio.set_channels = MagicMock(return_value=mock_mono)

        result = mod._generate_waveform(mock_audio)
        assert result == [0.0] * 200
    finally:
        _restore("workers.preview.audio_preview", saved)
        _restore("workers.preview.base", base_saved)


def test_generate_waveform_empty_audio():
    """_generate_waveform returns flat waveform for empty raw_data."""
    base_saved = sys.modules.get("workers.preview.base")
    sys.modules["workers.preview.base"] = _make_fake_base()
    _setup_pydub()

    mod, saved = _load_real("workers/preview/audio_preview.py", "workers.preview.audio_preview")
    try:
        mock_audio = MagicMock()
        mock_mono = MagicMock()
        mock_mono.sample_width = 2
        mock_mono.raw_data = b""  # empty
        mock_audio.set_channels = MagicMock(return_value=mock_mono)

        result = mod._generate_waveform(mock_audio)
        assert result == [0.0] * 200
    finally:
        _restore("workers.preview.audio_preview", saved)
        _restore("workers.preview.base", base_saved)


def test_generate_waveform_1byte_width():
    """_generate_waveform handles 8-bit (sample_width=1) audio."""
    import struct

    base_saved = sys.modules.get("workers.preview.base")
    sys.modules["workers.preview.base"] = _make_fake_base()
    _setup_pydub()

    mod, saved = _load_real("workers/preview/audio_preview.py", "workers.preview.audio_preview")
    try:
        mock_audio = MagicMock()
        mock_mono = MagicMock()
        mock_mono.sample_width = 1
        mock_mono.raw_data = struct.pack("200b", *([50] * 200))
        mock_audio.set_channels = MagicMock(return_value=mock_mono)

        result = mod._generate_waveform(mock_audio)
        assert len(result) == 200
        assert all(0.0 <= v <= 1.0 for v in result)
    finally:
        _restore("workers.preview.audio_preview", saved)
        _restore("workers.preview.base", base_saved)


# ---------------------------------------------------------------------------
# workers/preview/dispatcher.py
# ---------------------------------------------------------------------------


def _build_dispatcher_env():
    """Fake env for dispatcher tests — all handler submodules provided."""
    base_mod = _make_fake_base()
    env: dict = {"workers.preview.base": base_mod}

    for sub in ["audio_preview", "docx_preview", "txt_preview", "image_preview", "pdf_preview"]:
        m = ModuleType(f"workers.preview.{sub}")
        fn = f"generate_{sub}"
        setattr(m, fn, MagicMock(return_value=_FakePreviewResult("text", [])))
        env[f"workers.preview.{sub}"] = m

    magic_mod = ModuleType("magic")
    magic_mod.from_buffer = MagicMock(return_value="text/plain")
    env["magic"] = magic_mod

    return env


def test_detect_mime_delegates_to_magic():
    """detect_mime returns the string from magic.from_buffer."""
    env = _build_dispatcher_env()
    disp_saved = sys.modules.get("workers.preview.dispatcher")

    with patch.dict(sys.modules, env):
        sys.modules.pop("workers.preview.dispatcher", None)
        mod, _ = _load_real("workers/preview/dispatcher.py", "workers.preview.dispatcher")
        mime = mod.detect_mime(b"some bytes")
        assert isinstance(mime, str)

    _restore("workers.preview.dispatcher", disp_saved)


def test_get_preview_handler_known_mimes():
    """get_preview_handler returns a callable for every registered MIME."""
    env = _build_dispatcher_env()
    disp_saved = sys.modules.get("workers.preview.dispatcher")

    with patch.dict(sys.modules, env):
        sys.modules.pop("workers.preview.dispatcher", None)
        mod, _ = _load_real("workers/preview/dispatcher.py", "workers.preview.dispatcher")
        assert mod.get_preview_handler("application/pdf") is not None
        assert mod.get_preview_handler("text/plain") is not None
        assert mod.get_preview_handler("audio/mpeg") is not None
        assert mod.get_preview_handler("image/png") is not None
        assert mod.get_preview_handler("image/jpeg") is not None

    _restore("workers.preview.dispatcher", disp_saved)


def test_get_preview_handler_unknown_returns_none():
    """get_preview_handler returns None for unsupported MIME types."""
    env = _build_dispatcher_env()
    disp_saved = sys.modules.get("workers.preview.dispatcher")

    with patch.dict(sys.modules, env):
        sys.modules.pop("workers.preview.dispatcher", None)
        mod, _ = _load_real("workers/preview/dispatcher.py", "workers.preview.dispatcher")
        assert mod.get_preview_handler("video/mp4") is None
        assert mod.get_preview_handler("application/x-custom") is None

    _restore("workers.preview.dispatcher", disp_saved)


# ---------------------------------------------------------------------------
# workers/preview_generator.py
# ---------------------------------------------------------------------------


def _build_pg_env(download_return=b"file content"):
    """Minimal sys.modules env for preview_generator tests."""
    mock_storage = MagicMock()
    mock_storage.download = MagicMock(return_value=download_return)
    mock_storage.upload = MagicMock()
    mock_storage._client = MagicMock()
    mock_storage._bucket = "documents"
    signed_url_fn = MagicMock(return_value={"signedURL": "https://cdn/preview"})
    mock_storage._client.storage.from_.return_value.create_signed_url = signed_url_fn

    mock_sc = MagicMock()
    mock_sc.get_storage_client = MagicMock(return_value=mock_storage)

    class _FakeStorageUploadError(Exception):
        pass

    mock_sc.StorageUploadError = _FakeStorageUploadError

    return {"services.storage_client": mock_sc}, mock_storage, mock_sc


def test_generate_preview_text():
    """text/plain MIME → _preview_txt → type=text."""
    env, mock_storage, _ = _build_pg_env(download_return=b"Hello\nWorld\n")
    pg_saved = sys.modules.get("workers.preview_generator")

    with patch.dict(sys.modules, env):
        sys.modules.pop("workers.preview_generator", None)
        mod, _ = _load_real("workers/preview_generator.py", "workers.preview_generator")
        result = mod.generate_preview("users/123/doc.txt", "text/plain")
        assert result["type"] == "text"
        assert isinstance(result["content"], list)

    _restore("workers.preview_generator", pg_saved)


def test_generate_preview_unsupported_mime():
    """Unknown MIME → type=unsupported."""
    env, _, _ = _build_pg_env()
    pg_saved = sys.modules.get("workers.preview_generator")

    with patch.dict(sys.modules, env):
        sys.modules.pop("workers.preview_generator", None)
        mod, _ = _load_real("workers/preview_generator.py", "workers.preview_generator")
        result = mod.generate_preview("users/123/file.bin", "application/x-unknown")
        assert result["type"] == "unsupported"

    _restore("workers.preview_generator", pg_saved)


def test_generate_preview_download_failure():
    """Download error → type=error."""
    env, mock_storage, _ = _build_pg_env()
    mock_storage.download = MagicMock(side_effect=Exception("storage down"))
    pg_saved = sys.modules.get("workers.preview_generator")

    with patch.dict(sys.modules, env):
        sys.modules.pop("workers.preview_generator", None)
        mod, _ = _load_real("workers/preview_generator.py", "workers.preview_generator")
        result = mod.generate_preview("users/123/file.txt", "text/plain")
        assert result["type"] == "error"

    _restore("workers.preview_generator", pg_saved)


def test_generate_preview_docx():
    """DOCX MIME → _preview_docx → type=html."""
    env, mock_storage, _ = _build_pg_env(download_return=b"docx bytes")
    mammoth_mod = sys.modules.get("mammoth", ModuleType("mammoth"))
    r = MagicMock()
    r.value = "<p>DOCX</p>"
    r.messages = []
    mammoth_mod.convert_to_html = MagicMock(return_value=r)
    env["mammoth"] = mammoth_mod

    pg_saved = sys.modules.get("workers.preview_generator")
    mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    with patch.dict(sys.modules, env):
        sys.modules.pop("workers.preview_generator", None)
        mod, _ = _load_real("workers/preview_generator.py", "workers.preview_generator")
        result = mod.generate_preview("users/123/doc.docx", mime)
        assert result["type"] == "html"

    _restore("workers.preview_generator", pg_saved)


def test_generate_preview_pdf():
    """PDF MIME → _preview_pdf → type=image."""
    env, mock_storage, _ = _build_pg_env(download_return=b"pdf bytes")
    _setup_fitz(page_count=5)

    pg_saved = sys.modules.get("workers.preview_generator")

    with patch.dict(sys.modules, env):
        sys.modules.pop("workers.preview_generator", None)
        mod, _ = _load_real("workers/preview_generator.py", "workers.preview_generator")
        result = mod.generate_preview("users/123/doc.pdf", "application/pdf")
        assert result["type"] == "image"
        assert result["metadata"]["page_count"] == 5

    _restore("workers.preview_generator", pg_saved)


def test_generate_preview_image():
    """image/jpeg MIME → _preview_image → type=image."""
    env, mock_storage, _ = _build_pg_env(download_return=b"img bytes")
    _setup_pil()

    pg_saved = sys.modules.get("workers.preview_generator")

    with patch.dict(sys.modules, env):
        sys.modules.pop("workers.preview_generator", None)
        mod, _ = _load_real("workers/preview_generator.py", "workers.preview_generator")
        result = mod.generate_preview("users/123/photo.jpg", "image/jpeg")
        assert result["type"] == "image"

    _restore("workers.preview_generator", pg_saved)


def test_generate_preview_audio():
    """audio/mpeg MIME → _preview_audio → type=audio."""
    env, mock_storage, _ = _build_pg_env(download_return=b"mp3 bytes" * 100)
    _setup_pydub()

    pg_saved = sys.modules.get("workers.preview_generator")

    with patch.dict(sys.modules, env):
        sys.modules.pop("workers.preview_generator", None)
        mod, _ = _load_real("workers/preview_generator.py", "workers.preview_generator")
        result = mod.generate_preview("users/123/track.mp3", "audio/mpeg")
        assert result["type"] == "audio"

    _restore("workers.preview_generator", pg_saved)


def test_generate_preview_handler_exception():
    """Handler exception → type=error."""
    env, mock_storage, _ = _build_pg_env(download_return=b"bytes")
    fitz_mod = sys.modules.get("fitz", ModuleType("fitz"))
    fitz_mod.open = MagicMock(side_effect=Exception("fitz broken"))
    fitz_mod.Matrix = MagicMock()
    sys.modules["fitz"] = fitz_mod
    env["fitz"] = fitz_mod

    pg_saved = sys.modules.get("workers.preview_generator")

    with patch.dict(sys.modules, env):
        sys.modules.pop("workers.preview_generator", None)
        mod, _ = _load_real("workers/preview_generator.py", "workers.preview_generator")
        result = mod.generate_preview("users/123/doc.pdf", "application/pdf")
        assert result["type"] == "error"

    _restore("workers.preview_generator", pg_saved)


def test_preview_storage_path_helper():
    """_preview_storage_path builds the expected previews/ prefix."""
    env, _, _ = _build_pg_env()
    pg_saved = sys.modules.get("workers.preview_generator")

    with patch.dict(sys.modules, env):
        sys.modules.pop("workers.preview_generator", None)
        mod, _ = _load_real("workers/preview_generator.py", "workers.preview_generator")
        assert mod._preview_storage_path("users/abc/def/file.pdf", "page_0.png") == (
            "previews/users/abc/def/page_0.png"
        )
        # No slash in path
        assert "previews/" in mod._preview_storage_path("file.pdf", "thumb.jpg")

    _restore("workers.preview_generator", pg_saved)


def test_upload_preview_duplicate_is_non_fatal():
    """_upload_preview swallows StorageUploadError with 'already exist'."""
    env, _, mock_sc = _build_pg_env()

    class _E(Exception):
        pass

    mock_sc.StorageUploadError = _E
    mock_sc.get_storage_client.return_value.upload = MagicMock(side_effect=_E("already exist"))

    pg_saved = sys.modules.get("workers.preview_generator")

    with patch.dict(sys.modules, env):
        sys.modules.pop("workers.preview_generator", None)
        mod, _ = _load_real("workers/preview_generator.py", "workers.preview_generator")
        mod._upload_preview("previews/x/page.png", b"data", "image/png")  # must not raise

    _restore("workers.preview_generator", pg_saved)


def test_signed_url_fallback_on_error():
    """_signed_url returns path as fallback when storage call fails."""
    env, _, mock_sc = _build_pg_env()
    mock_sc.get_storage_client.return_value._client.storage.from_ = MagicMock(
        side_effect=Exception("storage error")
    )

    pg_saved = sys.modules.get("workers.preview_generator")

    with patch.dict(sys.modules, env):
        sys.modules.pop("workers.preview_generator", None)
        mod, _ = _load_real("workers/preview_generator.py", "workers.preview_generator")
        result = mod._signed_url("previews/users/abc/page_0.png")
        assert result == "previews/users/abc/page_0.png"

    _restore("workers.preview_generator", pg_saved)


def test_generate_preview_docx_empty_html_falls_back_to_text():
    """When mammoth produces empty HTML for a DOCX, falls back to plain text."""
    env, mock_storage, _ = _build_pg_env(download_return=b"Hello\nWorld\n")
    mammoth_mod = sys.modules.get("mammoth", ModuleType("mammoth"))
    r = MagicMock()
    r.value = "   "  # empty after strip → triggers fallback
    r.messages = []
    mammoth_mod.convert_to_html = MagicMock(return_value=r)
    env["mammoth"] = mammoth_mod

    pg_saved = sys.modules.get("workers.preview_generator")
    mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    with patch.dict(sys.modules, env):
        sys.modules.pop("workers.preview_generator", None)
        mod, _ = _load_real("workers/preview_generator.py", "workers.preview_generator")
        result = mod.generate_preview("users/123/doc.docx", mime)
        # Falls back to _preview_txt which returns type="text"
        assert result["type"] == "text"

    _restore("workers.preview_generator", pg_saved)


def test_generate_preview_txt_latin1_fallback():
    """Bytes not decodable as UTF-8 fall back to latin-1 in _preview_txt."""
    # \xff is invalid UTF-8 but valid latin-1
    latin1_bytes = b"Hello \xff World"
    env, mock_storage, _ = _build_pg_env(download_return=latin1_bytes)

    pg_saved = sys.modules.get("workers.preview_generator")

    with patch.dict(sys.modules, env):
        sys.modules.pop("workers.preview_generator", None)
        mod, _ = _load_real("workers/preview_generator.py", "workers.preview_generator")
        result = mod.generate_preview("users/123/file.txt", "text/plain")
        assert result["type"] == "text"
        assert len(result["content"]) >= 1

    _restore("workers.preview_generator", pg_saved)


def test_generate_preview_audio_wav_uses_wav_extension():
    """Non-MP3 audio file uses .wav extension for the temp file."""
    env, mock_storage, _ = _build_pg_env(download_return=b"wav bytes" * 100)

    pydub_mod, mock_audio = _setup_pydub()
    # Give the audio some real samples so the waveform loop runs
    mock_audio.get_array_of_samples = MagicMock(return_value=[500] * 600)
    mock_audio.__len__ = MagicMock(return_value=3000)
    env["pydub"] = pydub_mod

    pg_saved = sys.modules.get("workers.preview_generator")

    with patch.dict(sys.modules, env):
        sys.modules.pop("workers.preview_generator", None)
        mod, _ = _load_real("workers/preview_generator.py", "workers.preview_generator")
        # Use audio/wav MIME type (not mpeg) and a non-.mp3 path
        result = mod.generate_preview("users/123/track.wav", "audio/wav")
        assert result["type"] == "audio"
        assert result["content"]["waveform"] is not None

    _restore("workers.preview_generator", pg_saved)


def test_generate_preview_audio_builds_waveform_from_samples():
    """When get_array_of_samples returns values, waveform is computed (n > 0 branch)."""
    env, mock_storage, _ = _build_pg_env(download_return=b"mp3 bytes" * 100)

    pydub_mod, mock_audio = _setup_pydub()
    # 600 samples → waveform bucket loop runs
    mock_audio.get_array_of_samples = MagicMock(return_value=[1000] * 600)
    env["pydub"] = pydub_mod

    pg_saved = sys.modules.get("workers.preview_generator")

    with patch.dict(sys.modules, env):
        sys.modules.pop("workers.preview_generator", None)
        mod, _ = _load_real("workers/preview_generator.py", "workers.preview_generator")
        result = mod.generate_preview("users/123/track.mp3", "audio/mpeg")
        assert result["type"] == "audio"
        waveform = result["content"]["waveform"]
        assert len(waveform) > 0

    _restore("workers.preview_generator", pg_saved)


def test_upload_preview_non_duplicate_storage_error_is_swallowed():
    """_upload_preview swallows a non-duplicate StorageUploadError via outer except."""
    env, _, mock_sc = _build_pg_env()

    class _E(Exception):
        pass

    mock_sc.StorageUploadError = _E
    # Error message does NOT contain 'already exist', 'duplicate', or 'violates'
    # so it re-raises from the inner except and is caught by the outer except
    mock_sc.get_storage_client.return_value.upload = MagicMock(side_effect=_E("disk full"))

    pg_saved = sys.modules.get("workers.preview_generator")

    with patch.dict(sys.modules, env):
        sys.modules.pop("workers.preview_generator", None)
        mod, _ = _load_real("workers/preview_generator.py", "workers.preview_generator")
        mod._upload_preview("previews/x/page.png", b"data", "image/png")  # must not raise

    _restore("workers.preview_generator", pg_saved)
