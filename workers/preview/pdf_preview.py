"""PDF preview generator -- renders first page as PNG thumbnail."""

import logging

import fitz  # PyMuPDF

from services.storage_client import get_storage_client
from workers.preview.base import PreviewResult

logger = logging.getLogger(__name__)


def generate_pdf_preview(file_bytes: bytes, file_id: str) -> PreviewResult:
    """Render page 0 of a PDF as a PNG and upload to Supabase Storage.

    Args:
        file_bytes: Raw PDF bytes downloaded from storage.
        file_id: Unique identifier used to namespace the preview upload path.

    Returns:
        PreviewResult with preview_type="image" and the signed thumbnail URL.
    """
    try:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        logger.error("Failed to open PDF for preview (file_id=%s): %s", file_id, exc)
        raise ValueError(f"Cannot open PDF: {exc}") from exc

    page_count = len(doc)
    if page_count == 0:
        doc.close()
        raise ValueError("PDF has no pages")

    try:
        page = doc[0]
        # Render at 2x for decent quality thumbnails
        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
        png_bytes = pix.tobytes("png")
    except Exception as exc:
        doc.close()
        logger.error("Failed to render PDF page 0 (file_id=%s): %s", file_id, exc)
        raise ValueError(f"Cannot render PDF page: {exc}") from exc
    finally:
        doc.close()

    # Upload PNG to Supabase Storage
    preview_path = f"previews/{file_id}/page_0.png"
    storage_client = get_storage_client()
    storage_client.upload(preview_path, png_bytes, "image/png")

    # Generate a signed URL (5 min expiry -- the preview endpoint caches the
    # full result in Redis for 1 hour and will regenerate signed URLs as needed)
    preview_url = storage_client.get_signed_url(preview_path, expires_in=3600)

    logger.info(
        "PDF preview generated: file_id=%s page_count=%d",
        file_id,
        page_count,
    )

    return PreviewResult(
        preview_type="image",
        content=preview_url,
        metadata={"page_count": page_count},
    )
