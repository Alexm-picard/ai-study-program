"""
Preview generator — produces human-readable preview artifacts for each file type.

This is the single entry point called by the document processing pipeline
(workers/document_processor.py) after text extraction, before marking COMPLETED.

Usage:
    from workers.preview_generator import generate_preview, FILE_TYPE_TO_MIME

    mime = FILE_TYPE_TO_MIME.get(document.file_type.value, "application/octet-stream")
    result = generate_preview(document.storage_uri, mime)
    # result == {"type": "image|html|text|audio|unsupported|error", "content": ..., "metadata": ...}
"""

import io
import logging
import os
import tempfile
from typing import Any

logger = logging.getLogger(__name__)

# Maps FileType enum values (models/document.py) to MIME types for handler routing.
FILE_TYPE_TO_MIME: dict[str, str] = {
    "PDF": "application/pdf",
    "DOCX": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "TEXT": "text/plain",
    "IMAGE": "image/jpeg",
    "AUDIO": "audio/mpeg",
}

# MIME types that map to each preview handler.
_HANDLERS: dict[str, Any] = {}  # populated lazily via _get_handlers()


def generate_preview(file_path: str, mime_type: str) -> dict[str, Any]:
    """
    Download a document from storage and generate a preview artifact.

    Args:
        file_path: Supabase Storage path (the storage_uri column on the Document model).
        mime_type: MIME type of the file. Use FILE_TYPE_TO_MIME to map from
                   the FileType enum value stored on the document.

    Returns:
        A dict with keys:
            type     — "image" | "html" | "text" | "audio" | "unsupported" | "error"
            content  — URL str, HTML str, list[str], or metadata dict
            metadata — optional supplementary dict (page_count, dimensions, …)
    """
    # --- Download from storage ---
    try:
        from services.storage_client import get_storage_client

        storage = get_storage_client()
        file_bytes = storage.download(file_path)
    except Exception as exc:
        logger.error("preview_generator: download failed path=%s error=%s", file_path, exc)
        return {"type": "error", "content": None, "error": f"Download failed: {exc}"}

    # --- Route to handler ---
    handler = _get_handler(mime_type)
    if handler is None:
        logger.warning("preview_generator: no handler for mime_type=%s", mime_type)
        return {"type": "unsupported", "content": None, "metadata": None}

    try:
        result = handler(file_bytes, file_path, mime_type)
        logger.info(
            "preview_generator: generated preview type=%s path=%s",
            result.get("type"),
            file_path,
        )
        return result
    except Exception as exc:
        logger.error(
            "preview_generator: handler failed mime_type=%s path=%s error=%s",
            mime_type,
            file_path,
            exc,
            exc_info=True,
        )
        return {"type": "error", "content": None, "error": str(exc)}


# ---------------------------------------------------------------------------
# Per-type handlers
# ---------------------------------------------------------------------------


def _preview_pdf(file_bytes: bytes, storage_path: str, mime_type: str) -> dict[str, Any]:
    """Render the first page of a PDF as a PNG thumbnail stored in Supabase."""
    import fitz  # PyMuPDF

    doc = fitz.open(stream=file_bytes, filetype="pdf")
    page_count = doc.page_count

    # Render page 0 at 150 DPI (72 pt/in * matrix scale = DPI)
    page = doc[0]
    mat = fitz.Matrix(150 / 72, 150 / 72)
    pix = page.get_pixmap(matrix=mat)
    png_bytes = pix.tobytes("png")
    doc.close()

    preview_path = _preview_storage_path(storage_path, "page_0.png")
    _upload_preview(preview_path, png_bytes, "image/png")
    url = _signed_url(preview_path)

    return {
        "type": "image",
        "content": url,
        "metadata": {"page_count": page_count},
    }


def _preview_docx(file_bytes: bytes, storage_path: str, mime_type: str) -> dict[str, Any]:
    """Convert DOCX to HTML via mammoth; fall back to plain text on failure."""
    import mammoth

    result = mammoth.convert_to_html(io.BytesIO(file_bytes))
    html = result.value

    if not html.strip():
        logger.warning(
            "preview_generator: mammoth produced empty HTML for %s, falling back to text",
            storage_path,
        )
        return _preview_txt(file_bytes, storage_path, mime_type)

    warnings = [m.message for m in result.messages]
    return {
        "type": "html",
        "content": html,
        "metadata": {"warnings": warnings[:5]} if warnings else None,
    }


def _preview_txt(file_bytes: bytes, storage_path: str, mime_type: str) -> dict[str, Any]:
    """Return the first 200 lines of a plain-text file."""
    try:
        text = file_bytes.decode("utf-8")
    except UnicodeDecodeError:
        text = file_bytes.decode("latin-1", errors="replace")

    lines = text.splitlines()[:200]
    return {
        "type": "text",
        "content": lines,
        "metadata": {"lines_shown": len(lines)},
    }


def _preview_image(file_bytes: bytes, storage_path: str, mime_type: str) -> dict[str, Any]:
    """Resize to a 300px thumbnail via Pillow and upload to storage."""
    from PIL import Image

    img = Image.open(io.BytesIO(file_bytes))
    orig_fmt = img.format or "JPEG"
    orig_w, orig_h = img.size

    scale = min(300 / orig_w, 300 / orig_h)
    if scale < 1.0:
        img = img.resize(
            (max(1, int(orig_w * scale)), max(1, int(orig_h * scale))),
            Image.LANCZOS,
        )

    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)

    preview_path = _preview_storage_path(storage_path, "thumb.jpg")
    _upload_preview(preview_path, buf.getvalue(), "image/jpeg")
    url = _signed_url(preview_path)

    return {
        "type": "image",
        "content": url,
        "metadata": {"original_width": orig_w, "original_height": orig_h, "format": orig_fmt},
    }


def _preview_audio(file_bytes: bytes, storage_path: str, mime_type: str) -> dict[str, Any]:
    """Extract audio metadata and a 200-point normalised waveform via pydub."""
    from pydub import AudioSegment

    # pydub requires an on-disk file; derive extension from MIME or path
    if "mpeg" in mime_type or storage_path.lower().endswith(".mp3"):
        ext = ".mp3"
    else:
        ext = ".wav"

    with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
        tmp.write(file_bytes)
        tmp_path = tmp.name
    try:
        audio = AudioSegment.from_file(tmp_path)
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass

    duration_ms = len(audio)
    sample_width = audio.sample_width  # bytes per sample
    max_amplitude = float(2 ** (8 * sample_width - 1)) or 1.0

    # Build 200-point waveform
    samples = audio.get_array_of_samples()
    n = len(samples)
    waveform: list[float] = []
    if n > 0:
        bucket = max(1, n // 200)
        for i in range(0, n, bucket):
            chunk = samples[i : i + bucket]
            waveform.append(round(max(abs(s) for s in chunk) / max_amplitude, 4))
        waveform = waveform[:200]

    return {
        "type": "audio",
        "content": {
            "duration_seconds": round(duration_ms / 1000, 2),
            "bitrate_kbps": round((len(file_bytes) * 8) / max(duration_ms, 1)),
            "channels": audio.channels,
            "sample_rate": audio.frame_rate,
            "waveform": waveform,
        },
        "metadata": None,
    }


# ---------------------------------------------------------------------------
# Handler registry
# ---------------------------------------------------------------------------

_MIME_HANDLERS: dict[str, Any] = {
    "application/pdf": _preview_pdf,
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": _preview_docx,
    "text/plain": _preview_txt,
    "image/png": _preview_image,
    "image/jpeg": _preview_image,
    "image/jpg": _preview_image,
    "audio/mpeg": _preview_audio,
    "audio/wav": _preview_audio,
    "audio/x-wav": _preview_audio,
}


def _get_handler(mime_type: str):
    return _MIME_HANDLERS.get(mime_type)


# ---------------------------------------------------------------------------
# Storage helpers
# ---------------------------------------------------------------------------


def _preview_storage_path(original_path: str, filename: str) -> str:
    """Derive the preview storage path from the original file path.

    Example:
        original: userId/docId/lecture.pdf
        preview:  previews/userId/docId/page_0.png
    """
    parent = original_path.rsplit("/", 1)[0] if "/" in original_path else original_path
    return f"previews/{parent}/{filename}"


def _upload_preview(path: str, data: bytes, content_type: str) -> None:
    """Upload preview bytes to Supabase Storage.  Non-fatal: logs on error."""
    try:
        from services.storage_client import StorageUploadError, get_storage_client

        storage = get_storage_client()
        try:
            storage.upload(path, data, content_type)
        except StorageUploadError as exc:
            err = str(exc).lower()
            if "already exist" in err or "duplicate" in err or "violates" in err:
                logger.debug("preview_generator: preview already exists at %s, skipping", path)
            else:
                raise
    except Exception as exc:
        logger.warning("preview_generator: upload failed path=%s error=%s", path, exc)


def _signed_url(path: str) -> str:
    """Return a 24-hour signed URL for the preview file, or the path as fallback."""
    try:
        from services.storage_client import get_storage_client

        storage = get_storage_client()
        result = storage._client.storage.from_(storage._bucket).create_signed_url(
            path, 86400  # 24 hours
        )
        return result.get("signedURL") or result.get("signedUrl") or path
    except Exception as exc:
        logger.warning("preview_generator: signed URL failed path=%s error=%s", path, exc)
        return path
