"""Preview generation worker.

Downloads a document from storage, detects MIME type, routes to the
appropriate preview handler, and stores the result on the Document row.

Uses Redis SETNX idempotency (same pattern as workers/idempotency.py)
to prevent duplicate processing.
"""

import logging

import redis
from sqlalchemy.orm import Session

from api.secrets import get_secrets_manager
from models.document import Document
from services.storage_client import get_storage_client
from workers.preview.dispatcher import detect_mime, get_preview_handler

logger = logging.getLogger(__name__)

# TTL for the idempotency key (30 minutes)
_IDEMPOTENCY_TTL = 30 * 60


def _get_redis_client() -> redis.Redis:
    """Create a Redis client from application secrets."""
    secrets_manager = get_secrets_manager()
    redis_config = secrets_manager.get_redis_config()
    redis_url = redis_config.get("url", "redis://localhost:6379/0")
    return redis.from_url(redis_url, decode_responses=True)


def _try_claim_preview(document_id: str) -> bool:
    """Atomically claim the preview processing slot for a document.

    Returns True if this worker should proceed, False if another worker
    already claimed it (or it was already processed).
    """
    try:
        client = _get_redis_client()
        key = f"preview:{document_id}"
        claimed = client.set(key, "processing", nx=True, ex=_IDEMPOTENCY_TTL)
        return bool(claimed)
    except Exception as exc:
        # If Redis is unavailable, proceed anyway -- worst case we do the
        # work twice, which is safe because preview generation is idempotent.
        logger.warning("Redis claim failed for preview:%s (non-fatal): %s", document_id, exc)
        return True


def _invalidate_preview_cache(document_id: str) -> None:
    """Delete the cached preview result from Redis."""
    try:
        client = _get_redis_client()
        client.delete(f"preview_result:{document_id}")
    except Exception as exc:
        logger.warning(
            "Failed to invalidate preview cache for %s (non-fatal): %s",
            document_id,
            exc,
        )


def process_preview(document_id: str, db: Session) -> None:
    """Generate a preview for a document and persist the result.

    Steps:
        1. Claim idempotency key via Redis SETNX
        2. Set preview_status = "processing"
        3. Download file bytes from Supabase Storage
        4. Detect MIME type via python-magic
        5. Route to the appropriate preview handler
        6. Store the result in document.preview_data
        7. Set preview_status = "completed"

    Args:
        document_id: String UUID of the document to generate a preview for.
        db: SQLAlchemy database session.
    """
    logger.info("Starting preview generation for document_id=%s", document_id)

    # Step 1: Idempotency check
    if not _try_claim_preview(document_id):
        logger.info("Preview already claimed for document_id=%s, skipping", document_id)
        return

    # Fetch the document row
    document = db.query(Document).filter(Document.document_id == document_id).first()
    if not document:
        logger.error("Document not found for preview: document_id=%s", document_id)
        return

    try:
        # Step 2: Mark as processing
        document.preview_status = "processing"
        db.commit()

        # Step 3: Download file from Supabase Storage
        # storage_uri format: supabase://{bucket}/{userId}/{documentId}/{filename}
        storage_path = document.storage_uri.split("/", 3)[-1]
        storage_client = get_storage_client()
        file_bytes = storage_client.download(storage_path)

        if not file_bytes:
            raise ValueError("Downloaded file is empty")

        # Step 4: Detect MIME type
        mime_type = detect_mime(file_bytes)
        logger.info(
            "Detected MIME type for document_id=%s: %s",
            document_id,
            mime_type,
        )

        # Step 5: Get the handler
        handler = get_preview_handler(mime_type)
        if handler is None:
            logger.warning(
                "No preview handler for MIME type %s (document_id=%s)",
                mime_type,
                document_id,
            )
            document.preview_status = "failed"
            document.preview_data = {
                "error": "unsupported_type",
                "mime": mime_type,
            }
            db.commit()
            return

        # Step 6: Generate preview
        file_id = str(document.document_id)
        result = handler(file_bytes, file_id)

        # Step 7: Store result
        document.preview_data = {
            "type": result.preview_type,
            "content": result.content,
            "metadata": result.metadata,
        }
        document.preview_status = "completed"
        db.commit()

        # Invalidate any stale cached preview
        _invalidate_preview_cache(document_id)

        logger.info(
            "Preview generation completed: document_id=%s type=%s",
            document_id,
            result.preview_type,
        )

    except Exception as exc:
        logger.error(
            "Preview generation failed for document_id=%s: %s",
            document_id,
            exc,
            exc_info=True,
        )
        try:
            document.preview_status = "failed"
            document.preview_data = {"error": str(exc)}
            db.commit()
        except Exception as commit_exc:
            logger.error(
                "Failed to persist preview error state for document_id=%s: %s",
                document_id,
                commit_exc,
            )


def process_preview_background(document_id: str) -> None:
    """Sync wrapper for use with FastAPI BackgroundTasks.

    Creates its own database session (same pattern as
    _process_document_background in api/documents.py).
    """
    from models.database import SessionLocal

    db = SessionLocal()
    try:
        process_preview(document_id, db)
    except Exception as exc:
        logger.error(
            "Background preview processing failed: document_id=%s error=%s",
            document_id,
            exc,
            exc_info=True,
        )
    finally:
        db.close()
