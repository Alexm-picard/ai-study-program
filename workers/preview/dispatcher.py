"""Preview dispatcher -- routes MIME types to the correct preview handler."""

import logging
from collections.abc import Callable
from typing import Optional

import magic

from workers.preview.audio_preview import generate_audio_preview
from workers.preview.base import PreviewResult
from workers.preview.docx_preview import generate_docx_preview
from workers.preview.image_preview import generate_image_preview
from workers.preview.pdf_preview import generate_pdf_preview
from workers.preview.txt_preview import generate_txt_preview

logger = logging.getLogger(__name__)

# Maps MIME type string to a handler function with signature:
#   (file_bytes: bytes, file_id: str) -> PreviewResult
MIME_TO_HANDLER: dict[str, Callable[[bytes, str], PreviewResult]] = {
    "application/pdf": generate_pdf_preview,
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": generate_docx_preview,
    "text/plain": generate_txt_preview,
    "image/png": generate_image_preview,
    "image/jpeg": generate_image_preview,
    "audio/mpeg": generate_audio_preview,
    "audio/wav": generate_audio_preview,
    "audio/x-wav": generate_audio_preview,
}


def detect_mime(file_bytes: bytes) -> str:
    """Detect the MIME type of a file from its content bytes.

    Uses python-magic (libmagic) for reliable content-based detection rather
    than relying on file extensions.

    Args:
        file_bytes: At least the first 2048 bytes of the file.

    Returns:
        MIME type string, e.g. "application/pdf".
    """
    return magic.from_buffer(file_bytes[:2048], mime=True)


def get_preview_handler(
    mime_type: str,
) -> Optional[Callable[[bytes, str], PreviewResult]]:
    """Return the preview handler for the given MIME type, or None."""
    return MIME_TO_HANDLER.get(mime_type)
