"""DOCX preview generator -- converts to HTML via mammoth."""

import logging

import mammoth

from workers.preview.base import PreviewResult

logger = logging.getLogger(__name__)


def generate_docx_preview(file_bytes: bytes, file_id: str) -> PreviewResult:
    """Convert a DOCX document to HTML for in-browser preview.

    Falls back to plain text (first 200 lines) if mammoth conversion fails.

    Args:
        file_bytes: Raw DOCX bytes downloaded from storage.
        file_id: Unique identifier for logging context.

    Returns:
        PreviewResult with preview_type="html" or "text".
    """
    import io

    try:
        result = mammoth.convert_to_html(io.BytesIO(file_bytes))
        html_string = result.value

        if not html_string or not html_string.strip():
            raise ValueError("mammoth produced empty HTML")

        if result.messages:
            for msg in result.messages:
                logger.debug("mammoth message (file_id=%s): %s", file_id, msg)

        logger.info("DOCX preview generated as HTML: file_id=%s", file_id)
        return PreviewResult(
            preview_type="html",
            content=html_string,
        )

    except Exception as exc:
        logger.warning(
            "mammoth conversion failed for file_id=%s, falling back to text: %s",
            file_id,
            exc,
        )
        # Fallback: decode as text and return first 200 lines
        try:
            text = file_bytes.decode("utf-8")
        except UnicodeDecodeError:
            text = file_bytes.decode("latin-1")

        lines = text.splitlines()[:200]
        return PreviewResult(
            preview_type="text",
            content=lines,
        )
