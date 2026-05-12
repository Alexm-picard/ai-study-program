"""Study query endpoints: POST /study/query and GET /study/query/stream."""

import json
import logging
import time
from collections.abc import AsyncIterator
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from api import study as _study_pkg
from api.auth import get_current_user
from api.security import validate_prompt
from api.study.schemas import ChunkReference, QueryRequest, QueryResponse
from models.database import get_db
from models.user import User
from services.analytics import track_query_made
from services.rag import TutoringMode
from services.study_session_service import get_study_session_service

logger = logging.getLogger(__name__)

router = APIRouter(tags=["study"])


# ---------------------------------------------------------------------------
# Query endpoint (single-shot)
# ---------------------------------------------------------------------------


@router.post("/query", response_model=QueryResponse)
async def query_study_materials(
    request: QueryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> QueryResponse:
    """
    Query study materials using RAG.

    Optionally restrict context to a single document via ``document_id``.
    """
    try:
        sanitized_question = validate_prompt(request.question, max_length=1000)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Query must be non-empty.",
        )

    session_service = get_study_session_service()
    active_session = session_service.get_or_create_active_session(current_user.user_id, db)

    query_start = time.monotonic()
    try:
        rag_engine = _study_pkg.get_rag_engine()
        rag_response = await rag_engine.query(
            question=sanitized_question,
            user_id=current_user.user_id,
            db=db,
            tutoring_mode=request.tutoring_mode or TutoringMode.SOCRATIC_QUESTIONING,
            document_id=str(request.document_id) if request.document_id else None,
        )
    except ValueError as exc:
        logger.debug("Invalid query parameters: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid query parameters"
        )
    except Exception as exc:
        # Last-resort catch: the RAG engine aggregates DB + embedding +
        # LLM calls, any of which may raise their own exception class.
        # We never 500 uncontrolled on a user query — Sentry captures the
        # traceback via the global handler + sentry_sdk integration.
        logger.exception("Error processing query: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while processing your query",
        )

    session_service.record_query(active_session, rag_response.confidence, db)

    duration_ms = (time.monotonic() - query_start) * 1000
    track_query_made(
        user_id=str(current_user.user_id),
        tutoring_mode=(request.tutoring_mode or TutoringMode.SOCRATIC_QUESTIONING).value,
        cached=rag_response.cached,
        confidence=rag_response.confidence,
        duration_ms=duration_ms,
    )

    return QueryResponse(
        answer=rag_response.answer,
        source_chunks=[
            ChunkReference(
                chunk_id=c.chunk_id,
                document_id=c.document_id,
                content=c.content,
                chunk_index=c.chunk_index,
                similarity=c.similarity,
            )
            for c in rag_response.source_chunks
        ],
        follow_up_questions=rag_response.follow_up_questions,
        generated_flashcards=rag_response.generated_flashcards,
        confidence=rag_response.confidence,
        cached=rag_response.cached,
    )


# ---------------------------------------------------------------------------
# Streaming query endpoint (Server-Sent Events)
# ---------------------------------------------------------------------------


@router.get("/query/stream")
async def stream_query(
    question: str = Query(..., min_length=1, max_length=1000),
    tutoring_mode: TutoringMode = Query(TutoringMode.DIRECT_EXPLANATION),
    document_id: UUID | None = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """
    Stream an LLM response token-by-token via Server-Sent Events.

    The client receives a ``text/event-stream`` response with events:
    - ``data: {"token": "..."}`` for each token
    - ``data: {"done": true, "confidence": 0.85}`` on completion
    - ``data: {"error": "..."}`` if something fails

    Example fetch:
        const es = new EventSource("/study/query/stream?question=...");
        es.onmessage = (e) => { const d = JSON.parse(e.data); ... };
    """
    try:
        sanitized = validate_prompt(question, max_length=1000)
    except ValueError:
        raise HTTPException(status_code=400, detail="Question must be non-empty.")

    async def event_generator() -> AsyncIterator[str]:
        rag_engine = _study_pkg.get_rag_engine()
        try:
            async for item in rag_engine.stream_query(
                question=sanitized,
                user_id=str(current_user.user_id),
                db=db,
                tutoring_mode=tutoring_mode,
                document_id=str(document_id) if document_id else None,
            ):
                if isinstance(item, dict) and item.get("done"):
                    yield f"data: {json.dumps(item)}\n\n"
                else:
                    yield f"data: {json.dumps({'token': item})}\n\n"
        except Exception as exc:
            logger.exception("SSE streaming error: %s", exc)
            yield f"data: {json.dumps({'error': 'An error occurred generating the response'})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # disable nginx buffering
        },
    )
