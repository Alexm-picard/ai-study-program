"""Document preview API endpoint."""

import json
import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from api.auth import get_current_user
from models.database import get_db
from models.document import Document
from models.user import User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/documents", tags=["preview"])

# Redis cache TTL for completed preview results (1 hour)
_CACHE_TTL = 3600


def _get_redis_client():
    """Get a Redis client for preview caching (returns None on failure)."""
    try:
        import redis

        from api.secrets import get_secrets_manager

        secrets_manager = get_secrets_manager()
        redis_config = secrets_manager.get_redis_config()
        redis_url = redis_config.get("url", "redis://localhost:6379/0")
        return redis.from_url(redis_url, decode_responses=True)
    except Exception as exc:
        logger.debug("Redis unavailable for preview cache (non-fatal): %s", exc)
        return None


@router.get("/{document_id}/preview")
async def get_preview(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Return the preview for a document.

    - 200 with full preview data when preview_status == "completed"
    - 200 with error details when preview_status == "failed"
    - 202 when preview_status == "pending" or "processing"
    - 404 when document not found or not owned by current user
    """
    # Check Redis cache first (only for completed previews)
    cache_key = f"preview_result:{document_id}"
    redis_client = _get_redis_client()
    if redis_client:
        try:
            cached = redis_client.get(cache_key)
            if cached:
                logger.debug("Preview cache hit for document_id=%s", document_id)
                return json.loads(cached)
        except Exception as exc:
            logger.debug("Redis cache read failed (non-fatal): %s", exc)

    # Fetch the document
    document = (
        db.query(Document)
        .filter(
            Document.document_id == document_id,
            Document.user_id == current_user.user_id,
        )
        .first()
    )

    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    preview_status = document.preview_status or "pending"

    # Still generating
    if preview_status in ("pending", "processing"):
        from fastapi.responses import JSONResponse

        return JSONResponse(
            status_code=status.HTTP_202_ACCEPTED,
            content={
                "status": "processing",
                "message": "Preview is being generated",
            },
        )

    # Build the response payload
    response = {
        "file_id": str(document.document_id),
        "document_id": str(document.document_id),
        "filename": document.title,
        "type": document.file_type.value if document.file_type else None,
        "status": preview_status,
        "preview_type": document.preview_type,
        "preview": document.preview_data,
    }

    # Cache completed results in Redis
    if preview_status == "completed" and redis_client:
        try:
            redis_client.setex(cache_key, _CACHE_TTL, json.dumps(response))
        except Exception as exc:
            logger.debug("Redis cache write failed (non-fatal): %s", exc)

    return response
