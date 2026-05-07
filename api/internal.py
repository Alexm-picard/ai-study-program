"""
Internal API endpoints for inter-service communication.

These endpoints are only called by the Supabase Edge Function (process-document)
and are protected by a shared secret header (X-Internal-Secret).
They are NOT exposed to end users.
"""

import hmac
import logging
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api.config import settings
from models.database import get_db
from workers.document_processor import process_document_message

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/internal", tags=["internal"])


class ProcessDocumentResponse(BaseModel):
    """Result envelope returned by ``POST /internal/process-document``.

    ``process_document_message`` produces a heterogeneous result dict
    depending on the worker's path (success / retryable failure /
    permanent failure / already-processed). All fields are optional
    here so the model accepts any of those shapes; clients that care
    inspect ``success`` first.
    """

    success: bool
    message: str | None = None
    document_id: str | None = None
    total_chunks: int | None = None
    retry_count: int | None = None
    can_retry: bool | None = None


class ProcessDocumentRequest(BaseModel):
    """Request body for the internal process-document endpoint."""

    document_id: str
    user_id: str
    storage_path: str
    file_type: str
    processing_id: str


def verify_internal_secret(x_internal_secret: str = Header(...)) -> None:
    """Dependency that validates the X-Internal-Secret header.

    Requires INTERNAL_API_SECRET to be explicitly set — no fallback to
    SECRET_KEY so that leaking the JWT signing key never grants internal access.
    """
    expected = settings.internal_api_secret
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Internal API not configured",
        )
    if not hmac.compare_digest(x_internal_secret, expected):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid internal secret",
        )


@router.post("/process-document", response_model=ProcessDocumentResponse)
async def process_document(
    request: ProcessDocumentRequest,
    db: Session = Depends(get_db),
    _: None = Depends(verify_internal_secret),
) -> dict[str, Any]:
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


@router.get("/ws-stats")
async def ws_stats(_: None = Depends(verify_internal_secret)) -> dict[str, Any]:
    """
    Live WebSocket connection statistics.

    Returns the number of active connections, how many documents currently
    have at least one editor open, and per-document connection counts.
    Protected by X-Internal-Secret header.
    """
    from api.editor_collab import get_ws_stats as _get_ws_stats

    return _get_ws_stats()


@router.get("/trace/{request_id}")
async def get_request_trace(
    request_id: str,
    _: None = Depends(verify_internal_secret),
) -> dict[str, Any]:
    """
    Return the pipeline timing trace for a specific request ID.

    The request ID is the value of the ``X-Request-ID`` response header.
    Each named stage (cache_check, embed, vector_search, mmr_rerank, llm_call)
    shows its wall-clock time in milliseconds.  Returns 404 if the request ID
    is not in the in-memory ring buffer (last 1 000 requests).
    """
    from api.tracing import get_trace as _get_trace

    trace = _get_trace(request_id)
    if trace is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No trace found for request_id={request_id!r}. "
            "Traces are kept for the last 1 000 requests.",
        )
    return trace


@router.get("/traces")
async def list_recent_traces(
    limit: int = 50,
    _: None = Depends(verify_internal_secret),
) -> list[dict[str, Any]]:
    """
    Return the most recent completed request traces (newest first).

    Useful for spotting slow endpoints or high error rates without a full
    observability stack.  Limit is capped at 200.
    """
    from api.tracing import recent_traces as _recent_traces

    return _recent_traces(min(limit, 200))


@router.get("/circuit-breakers")
async def circuit_breaker_status(
    _: None = Depends(verify_internal_secret),
) -> list[dict[str, Any]]:
    """
    Return the current state of all circuit breakers.

    Shows each breaker's state (closed/open/half_open), failure count,
    and seconds until the next probe attempt (when open).
    """
    from services.circuit_breaker import all_breaker_statuses as _all_statuses

    return _all_statuses()


@router.get("/eval/results")
async def eval_results(
    limit: int = 10,
    _: None = Depends(verify_internal_secret),
) -> dict[str, Any]:
    """
    Return the most recent RAG evaluation results.

    Reads JSON result files from eval/results/ (newest first) and returns
    the aggregate metrics and per-question breakdown for the latest run.
    Up to ``limit`` historical runs are included in the ``history`` list.
    """
    import glob
    import json
    import os

    results_dir = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "eval",
        "results",
    )
    pattern = os.path.join(results_dir, "eval_*.json")
    files = sorted(glob.glob(pattern), reverse=True)

    if not files:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No eval results found. Run 'make eval-offline' or 'make eval-mock-llm' first.",
        )

    # Load latest result in full
    with open(files[0]) as f:
        latest = json.load(f)

    # Load aggregate only for historical runs
    history = []
    for path in files[1 : min(limit, len(files))]:
        try:
            with open(path) as f:
                data = json.load(f)
            history.append(
                {
                    "timestamp": data.get("timestamp"),
                    "dataset": data.get("dataset"),
                    "aggregate": data.get("aggregate"),
                    "file": os.path.basename(path),
                }
            )
        except Exception:
            continue

    return {
        "latest": latest,
        "history": history,
        "result_count": len(files),
    }
