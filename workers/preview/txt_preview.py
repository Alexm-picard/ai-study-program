"""Plain text preview generator -- returns first 200 lines."""

import logging

from workers.preview.base import PreviewResult

logger = logging.getLogger(__name__)

MAX_PREVIEW_LINES = 200


def generate_txt_preview(file_bytes: bytes, file_id: str) -> PreviewResult:
    """Extract the first 200 lines of a text file for preview.

    Args:
        file_bytes: Raw file bytes downloaded from storage.
        file_id: Unique identifier for logging context.

    Returns:
        PreviewResult with preview_type="text" and content as a list of strings.
    """
    try:
        text = file_bytes.decode("utf-8")
    except UnicodeDecodeError:
        text = file_bytes.decode("latin-1")

    lines = text.splitlines()[:MAX_PREVIEW_LINES]

    logger.info(
        "TXT preview generated: file_id=%s lines=%d",
        file_id,
        len(lines),
    )

    return PreviewResult(
        preview_type="text",
        content=lines,
    )
