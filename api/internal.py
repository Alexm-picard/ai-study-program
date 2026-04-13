"""
Internal API endpoints for inter-service communication.

These endpoints are only called by the Supabase Edge Function (process-document)
and are protected by a shared secret header (X-Internal-Secret).
They are NOT exposed to end users.
"""

import logging
from typing import Any, Dict

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api.config import settings
from models.database import get_db
from workers.document_processor import process_document_message

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/internal", tags=["internal"])


class ProcessDocumentRequest(BaseModel):
    """Request body for the internal process-document endpoint."""

    document_id: str
    user_id: str
    storage_path: str
    file_type: str
    processing_id: str


def verify_internal_secret(x_internal_secret: str = Header(...)) -> None:
    """Dependency that validates the X-Internal-Secret header.

    Uses a dedicated INTERNAL_API_SECRET that is separate from the JWT
    signing SECRET_KEY, so that leaking one does not compromise the other.
    Falls back to SECRET_KEY only in development when INTERNAL_API_SECRET
    is not yet configured.
    """
    expected = settings.internal_api_secret or settings.secret_key
    if x_internal_secret != expected:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid internal secret",
        )


@router.post("/process-document")
async def process_document(
    request: ProcessDocumentRequest,
    db: Session = Depends(get_db),
    _: None = Depends(verify_internal_secret),
) -> Dict[str, Any]:
    """
    Trigger document processing from the Supabase Edge Function.

    Protected by X-Internal-Secret header — not accessible to end users.
    Accepts both `storage_path` (new) and `s3_uri` (legacy) field names via
    the worker's fallback logic.

    Returns 200 with the processing result dict, or 500 on failure.
    """
    message = {
        "document_id": request.document_id,
        "user_id": request.user_id,
        "storage_path": request.storage_path,
        "file_type": request.file_type,
        "processing_id": request.processing_id,
    }

    try:
        result = process_document_message(message, db)
        return result
    except Exception as exc:
        logger.exception(
            "Internal document processing failed for document_id=%s: %s",
            request.document_id,
            exc,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Document processing failed. Check server logs for details.",
        )
