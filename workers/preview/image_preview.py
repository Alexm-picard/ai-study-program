"""Image preview generator -- creates a 300px thumbnail and uploads it."""

import io
import logging

from PIL import Image

from services.storage_client import get_storage_client
from workers.preview.base import PreviewResult

logger = logging.getLogger(__name__)

MAX_THUMBNAIL_SIZE = 300  # longest side in pixels


def generate_image_preview(file_bytes: bytes, file_id: str) -> PreviewResult:
    """Resize an image to a 300px thumbnail and upload to Supabase Storage.

    Args:
        file_bytes: Raw image bytes (PNG/JPEG) downloaded from storage.
        file_id: Unique identifier used to namespace the preview upload path.

    Returns:
        PreviewResult with preview_type="image" and the signed thumbnail URL.
    """
    try:
        image = Image.open(io.BytesIO(file_bytes))
    except Exception as exc:
        logger.error("Failed to open image for preview (file_id=%s): %s", file_id, exc)
        raise ValueError(f"Cannot open image: {exc}") from exc

    original_format = image.format or "JPEG"
    original_width, original_height = image.size

    # Resize preserving aspect ratio, longest side = MAX_THUMBNAIL_SIZE
    image.thumbnail((MAX_THUMBNAIL_SIZE, MAX_THUMBNAIL_SIZE), Image.LANCZOS)

    # Convert to RGB if necessary (e.g. RGBA PNGs) for JPEG output
    if image.mode in ("RGBA", "P"):
        image = image.convert("RGB")

    # Save as JPEG for consistent, compact thumbnails
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=85)
    thumb_bytes = buffer.getvalue()

    # Upload thumbnail to Supabase Storage
    preview_path = f"previews/{file_id}/thumb.jpg"
    storage_client = get_storage_client()
    storage_client.upload(preview_path, thumb_bytes, "image/jpeg")

    preview_url = storage_client.get_signed_url(preview_path, expires_in=3600)

    logger.info(
        "Image preview generated: file_id=%s original=%dx%d thumb=%dx%d",
        file_id,
        original_width,
        original_height,
        image.width,
        image.height,
    )

    return PreviewResult(
        preview_type="image",
        content=preview_url,
        metadata={
            "width": original_width,
            "height": original_height,
            "original_format": original_format,
        },
    )
