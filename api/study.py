import logging

"""Study session API endpoints."""

import json
from datetime import datetime
from typing import AsyncIterator, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api.auth import get_current_user
from api.security import sanitize_input
from models.database import get_db
from models.user import User
from services.analytics import track_query_made, track_flashcard_reviewed
from services.flashcard_service import get_flashcard_service
from services.llm_service import get_llm_service
from services.rag_engine import get_rag_engine, TutoringMode
from services.study_session_service import get_study_session_service


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/study", tags=["study"])


# ---------------------------------------------------------------------------
# Pydantic schemas
# ---------------------------------------------------------------------------


class QueryRequest(BaseModel):
    """Study query request."""

    question: str = Field(..., min_length=1, max_length=1000)
    tutoring_mode: Optional[TutoringMode] = TutoringMode.SOCRATIC_QUESTIONING
    # Optional: restrict retrieval to a single document
    document_id: Optional[UUID] = Field(
        None,
        description="Filter context to a specific document (leave empty to search all).",
    )


class ChunkReference(BaseModel):
    """Reference to a source chunk."""

    chunk_id: UUID
    document_id: UUID
    content: str
    chunk_index: int
    similarity: float


class QueryResponse(BaseModel):
    """Study query response."""

    answer: str
    source_chunks: List[ChunkReference]
    follow_up_questions: List[str]
    generated_flashcards: List[dict]
    confidence: float
    cached: bool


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
    sanitized_question = sanitize_input(request.question, max_length=1000)
    if not sanitized_question:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Query must be non-empty.",
        )

    session_service = get_study_session_service()
    active_session = session_service.get_or_create_active_session(current_user.user_id, db)
    rag_engine = get_rag_engine()

    try:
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
        logger.exception("Error processing query: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while processing your query",
        )

    session_service.record_query(active_session, rag_response.confidence, db)

    track_query_made(
        user_id=str(current_user.user_id),
        tutoring_mode=(request.tutoring_mode or TutoringMode.SOCRATIC_QUESTIONING).value,
        cached=rag_response.cached,
        confidence=rag_response.confidence,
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
    document_id: Optional[UUID] = Query(None),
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
    sanitized = sanitize_input(question, max_length=1000)
    if not sanitized:
        raise HTTPException(status_code=400, detail="Question must be non-empty.")

    async def event_generator() -> AsyncIterator[str]:
        rag_engine = get_rag_engine()

        # Retrieve context first (non-streaming pgvector + cache path)
        try:
            query_embedding = rag_engine.embedding_generator.generate_single_embedding(sanitized)
        except Exception as exc:
            logger.exception("SSE embedding generation error: %s", exc)
            yield f"data: {json.dumps({'error': 'An error occurred generating the response'})}\n\n"
            return

        search_results = rag_engine._pgvector_search(
            query_embedding,
            str(current_user.user_id),
            db,
            document_id=str(document_id) if document_id else None,
        )
        reranked = rag_engine._rerank_chunks_mmr(search_results)
        confidence = rag_engine._calculate_confidence(reranked)

        from services.rag_engine import ChunkReference as CR

        source_chunks = [
            CR(
                chunk_id=c["chunk_id"],
                document_id=c["document_id"],
                content=c["content"],
                chunk_index=c["chunk_index"],
                similarity=c["similarity"],
                metadata=c["metadata"],
            )
            for c in reranked
        ]

        system_prompt, user_prompt = rag_engine.construct_prompt(
            sanitized, source_chunks, tutoring_mode
        )

        # Stream tokens
        try:
            async for token in rag_engine.llm_service.stream_response(
                user_prompt, system_prompt=system_prompt
            ):
                yield f"data: {json.dumps({'token': token})}\n\n"
        except Exception as exc:
            logger.exception("SSE streaming error: %s", exc)
            yield f"data: {json.dumps({'error': 'An error occurred generating the response'})}\n\n"
            return

        # Final metadata event
        yield f"data: {json.dumps({'done': True, 'confidence': confidence})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # disable nginx buffering
        },
    )


# ---------------------------------------------------------------------------
# Flashcard endpoints
# ---------------------------------------------------------------------------


class FlashcardResponse(BaseModel):
    card_id: str
    question: str
    answer: str
    easiness_factor: float
    interval: int
    repetitions: int
    next_review_time: datetime


class DueCardsResponse(BaseModel):
    cards: List[FlashcardResponse]
    total: int


@router.get("/flashcards/due", response_model=DueCardsResponse)
async def get_due_flashcards(
    limit: int = 20,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DueCardsResponse:
    """Get flashcards due for review."""
    if limit < 1 or limit > 100:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Limit must be between 1 and 100",
        )

    flashcard_service = get_flashcard_service(db)
    try:
        due_cards = flashcard_service.get_due_cards(user_id=current_user.user_id, limit=limit)
        cards = [
            FlashcardResponse(
                card_id=str(card.card_id),
                question=card.question,
                answer=card.answer,
                easiness_factor=card.easiness_factor,
                interval=card.interval,
                repetitions=card.repetitions,
                next_review_time=card.next_review_time,
            )
            for card in due_cards
        ]
        return DueCardsResponse(cards=cards, total=len(cards))
    except Exception as exc:
        logger.exception("Error retrieving due cards: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while retrieving flashcards",
        )


class ReviewRequest(BaseModel):
    card_id: str
    quality_rating: int = Field(..., ge=0, le=5)
    # Cap at 1 hour (3600 s) to prevent pathological SM-2 penalty calculations.
    response_time: int = Field(..., gt=0, le=3600)


class ReviewResponse(BaseModel):
    card_id: str
    new_interval: int
    new_easiness_factor: float
    next_review_time: datetime
    next_card: Optional[FlashcardResponse] = None


@router.post("/flashcards/review", response_model=ReviewResponse)
async def review_flashcard(
    request: ReviewRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReviewResponse:
    """Submit a flashcard review."""
    flashcard_service = get_flashcard_service(db)
    try:
        updated_card = flashcard_service.submit_review(
            card_id=request.card_id,
            user_id=current_user.user_id,
            quality_rating=request.quality_rating,
            response_time=request.response_time,
        )

        session_service = get_study_session_service()
        active_session = session_service.get_or_create_active_session(current_user.user_id, db)
        session_service.record_flashcard_review(active_session, db)

        track_flashcard_reviewed(
            user_id=str(current_user.user_id),
            card_id=request.card_id,
            quality_rating=request.quality_rating,
            new_interval=updated_card.interval,
        )

        due_cards = flashcard_service.get_due_cards(user_id=str(current_user.user_id), limit=1)
        next_card = None
        if due_cards:
            c = due_cards[0]
            next_card = FlashcardResponse(
                card_id=str(c.card_id),
                question=c.question,
                answer=c.answer,
                easiness_factor=c.easiness_factor,
                interval=c.interval,
                repetitions=c.repetitions,
                next_review_time=c.next_review_time,
            )

        return ReviewResponse(
            card_id=str(updated_card.card_id),
            new_interval=updated_card.interval,
            new_easiness_factor=updated_card.easiness_factor,
            next_review_time=updated_card.next_review_time,
            next_card=next_card,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except Exception as exc:
        logger.exception("Error submitting review: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while submitting the review",
        )


class CreateFlashcardRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)
    answer: str = Field(..., min_length=1, max_length=1000)
    source_chunk_id: Optional[str] = None


class CreateFlashcardResponse(BaseModel):
    card_id: str
    question: str
    answer: str
    next_review_time: datetime


def _compute_ef_adjustment(source_chunk_id: str, db: Session) -> float:
    """Compute adaptive EF adjustment from a source chunk's embedding connectivity.

    Looks up the chunk, fetches sibling chunks from the same document, and
    uses embedding cosine similarity as a proxy for concept connectivity.
    """
    from sqlalchemy import text as sa_text

    row = db.execute(
        sa_text(
            "SELECT document_id, embedding::text AS emb_text "
            "FROM chunks WHERE chunk_id = :cid AND embedding IS NOT NULL"
        ),
        {"cid": source_chunk_id},
    ).fetchone()
    if not row or not row.emb_text:
        return 0.0

    chunk_emb = [float(x) for x in row.emb_text.strip("[]").split(",")]

    neighbors = db.execute(
        sa_text(
            "SELECT embedding::text AS emb_text FROM chunks "
            "WHERE document_id = :did AND chunk_id != :cid "
            "AND embedding IS NOT NULL LIMIT 20"
        ),
        {"did": str(row.document_id), "cid": source_chunk_id},
    ).fetchall()

    neighbor_embs = []
    for n in neighbors:
        try:
            neighbor_embs.append([float(x) for x in n.emb_text.strip("[]").split(",")])
        except (ValueError, AttributeError):
            continue

    from services.spaced_repetition import estimate_content_difficulty

    return estimate_content_difficulty(chunk_emb, neighbor_embs)


@router.post("/flashcards/create", response_model=CreateFlashcardResponse)
async def create_flashcard(
    request: CreateFlashcardRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CreateFlashcardResponse:
    """Create a new flashcard (immediately due for review)."""
    flashcard_service = get_flashcard_service(db)

    sanitized_question = sanitize_input(request.question, max_length=500)
    sanitized_answer = sanitize_input(request.answer, max_length=1000)

    if not sanitized_question or not sanitized_answer:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Question and answer must be non-empty",
        )

    # Compute adaptive difficulty adjustment from source chunk embeddings
    ef_adjustment = 0.0
    if request.source_chunk_id:
        try:
            ef_adjustment = _compute_ef_adjustment(request.source_chunk_id, db)
        except Exception:
            pass  # Non-fatal — fall back to default EF

    try:
        card = flashcard_service.create_flashcard(
            user_id=current_user.user_id,
            question=sanitized_question,
            answer=sanitized_answer,
            source_chunk_id=request.source_chunk_id,
            initial_ef_adjustment=ef_adjustment,
        )
        return CreateFlashcardResponse(
            card_id=str(card.card_id),
            question=card.question,
            answer=card.answer,
            next_review_time=card.next_review_time,
        )
    except Exception as exc:
        logger.exception("Error creating flashcard: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while creating the flashcard",
        )


# ---------------------------------------------------------------------------
# Chat session schemas
# ---------------------------------------------------------------------------

from models.chat import ChatSession, ChatMessage  # noqa: E402


class ChatSessionCreate(BaseModel):
    # Accept both frontend uppercase ("DIRECT_EXPLANATION") and backend lowercase
    tutoring_mode: Optional[str] = "direct_explanation"
    document_id: Optional[UUID] = None
    title: Optional[str] = Field(None, max_length=255)


class ChatSessionResponse(BaseModel):
    session_id: UUID
    title: str
    tutoring_mode: str
    document_id: Optional[UUID]
    created_at: datetime
    last_message_at: Optional[datetime]
    message_count: int


class ChatMessageResponse(BaseModel):
    message_id: UUID
    role: str
    content: str
    source_chunks: Optional[List[ChunkReference]]
    generated_flashcards: Optional[List[dict]]
    follow_up_questions: Optional[List[str]]
    confidence: Optional[float]
    created_at: datetime


class ChatSessionDetailResponse(BaseModel):
    session_id: UUID
    title: str
    tutoring_mode: str
    document_id: Optional[UUID]
    created_at: datetime
    last_message_at: Optional[datetime]
    messages: List[ChatMessageResponse]


class SendMessageRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=1000)


# ---------------------------------------------------------------------------
# Chat endpoints
# ---------------------------------------------------------------------------


@router.post("/chat/sessions", response_model=ChatSessionResponse, status_code=201)
async def create_chat_session(
    request: ChatSessionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatSessionResponse:
    """Create a new chat session."""
    title = request.title or "New Chat"
    # Normalize tutoring_mode: frontend sends uppercase ("DIRECT_EXPLANATION"),
    # backend enum uses lowercase ("direct_explanation"). Store lowercase.
    raw_mode = (request.tutoring_mode or "direct_explanation").lower()
    valid_modes = {m.value for m in TutoringMode}
    stored_mode = raw_mode if raw_mode in valid_modes else TutoringMode.DIRECT_EXPLANATION.value
    session = ChatSession(
        user_id=current_user.user_id,
        title=title,
        tutoring_mode=stored_mode,
        document_id=request.document_id,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return ChatSessionResponse(
        session_id=session.session_id,
        title=session.title,
        tutoring_mode=session.tutoring_mode,
        document_id=session.document_id,
        created_at=session.created_at,
        last_message_at=session.last_message_at,
        message_count=0,
    )


@router.get("/chat/sessions", response_model=List[ChatSessionResponse])
async def list_chat_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[ChatSessionResponse]:
    """List all chat sessions for the current user, newest first."""
    sessions = (
        db.query(ChatSession)
        .filter(ChatSession.user_id == current_user.user_id)
        .order_by(
            ChatSession.last_message_at.desc().nulls_last(),
            ChatSession.created_at.desc(),
        )
        .all()
    )
    return [
        ChatSessionResponse(
            session_id=s.session_id,
            title=s.title,
            tutoring_mode=s.tutoring_mode,
            document_id=s.document_id,
            created_at=s.created_at,
            last_message_at=s.last_message_at,
            message_count=len(s.messages),
        )
        for s in sessions
    ]


@router.get("/chat/sessions/{session_id}", response_model=ChatSessionDetailResponse)
async def get_chat_session(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatSessionDetailResponse:
    """Get a chat session with all its messages."""
    session = (
        db.query(ChatSession)
        .filter(
            ChatSession.session_id == session_id,
            ChatSession.user_id == current_user.user_id,
        )
        .first()
    )
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")

    messages = [
        ChatMessageResponse(
            message_id=m.message_id,
            role=m.role,
            content=m.content,
            source_chunks=[ChunkReference(**c) for c in (m.source_chunks or [])],
            generated_flashcards=m.generated_flashcards,
            follow_up_questions=m.follow_up_questions,
            confidence=m.confidence,
            created_at=m.created_at,
        )
        for m in session.messages
    ]
    return ChatSessionDetailResponse(
        session_id=session.session_id,
        title=session.title,
        tutoring_mode=session.tutoring_mode,
        document_id=session.document_id,
        created_at=session.created_at,
        last_message_at=session.last_message_at,
        messages=messages,
    )


@router.post("/chat/sessions/{session_id}/messages", response_model=ChatMessageResponse)
async def send_chat_message(
    session_id: UUID,
    request: SendMessageRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatMessageResponse:
    """
    Send a message in a chat session and get an AI response.

    Previous messages in the session are sent to the LLM as conversation
    history so the AI can refer back to earlier context.
    """
    session = (
        db.query(ChatSession)
        .filter(
            ChatSession.session_id == session_id,
            ChatSession.user_id == current_user.user_id,
        )
        .first()
    )
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")

    sanitized_content = sanitize_input(request.content, max_length=1000)
    if not sanitized_content:
        raise HTTPException(status_code=400, detail="Message content must be non-empty.")

    # Build conversation history from previous messages (last 20 turns to avoid token overflow)
    # Load messages now (before db.add) so the count is accurate for auto-title later.
    loaded_messages = list(session.messages)
    prior_messages = loaded_messages[-20:]
    conversation_history = [{"role": m.role, "content": m.content} for m in prior_messages]
    is_first_message = len(loaded_messages) == 0

    # Persist user message
    user_msg = ChatMessage(
        session_id=session_id,
        role="user",
        content=sanitized_content,
    )
    db.add(user_msg)

    # Run RAG with conversation history
    rag_engine = get_rag_engine()
    try:
        tutoring_mode = TutoringMode(session.tutoring_mode)
    except ValueError:
        tutoring_mode = TutoringMode.DIRECT_EXPLANATION

    try:
        rag_response = await rag_engine.query(
            question=sanitized_content,
            user_id=current_user.user_id,
            db=db,
            tutoring_mode=tutoring_mode,
            document_id=str(session.document_id) if session.document_id else None,
            conversation_history=conversation_history,
        )
    except ValueError as exc:
        logger.debug("Invalid chat message parameters: %s", exc)
        raise HTTPException(status_code=400, detail="Invalid message parameters")
    except Exception as exc:
        logger.exception("Error processing chat message: %s", exc)
        raise HTTPException(
            status_code=500, detail="An error occurred while processing your message"
        )

    # Serialize source chunks for JSONB storage
    source_chunks_data = [
        {
            "chunk_id": str(c.chunk_id),
            "document_id": str(c.document_id),
            "content": c.content,
            "chunk_index": c.chunk_index,
            "similarity": c.similarity,
        }
        for c in rag_response.source_chunks
    ]

    # Persist assistant message
    assistant_msg = ChatMessage(
        session_id=session_id,
        role="assistant",
        content=rag_response.answer,
        source_chunks=source_chunks_data,
        generated_flashcards=rag_response.generated_flashcards,
        follow_up_questions=rag_response.follow_up_questions,
        confidence=rag_response.confidence,
    )
    db.add(assistant_msg)

    # Update session metadata
    session.last_message_at = datetime.utcnow()
    # Auto-title: generate a short LLM summary on the very first message
    if is_first_message and session.title == "New Chat":
        llm_service = get_llm_service()
        session.title = await llm_service.generate_title(sanitized_content)

    db.commit()
    db.refresh(assistant_msg)

    track_query_made(
        user_id=str(current_user.user_id),
        tutoring_mode=tutoring_mode.value,
        cached=rag_response.cached,
        confidence=rag_response.confidence,
    )

    return ChatMessageResponse(
        message_id=assistant_msg.message_id,
        role=assistant_msg.role,
        content=assistant_msg.content,
        source_chunks=[
            ChunkReference(
                chunk_id=c["chunk_id"],
                document_id=c["document_id"],
                content=c["content"],
                chunk_index=c["chunk_index"],
                similarity=c["similarity"],
            )
            for c in source_chunks_data
        ],
        generated_flashcards=assistant_msg.generated_flashcards,
        follow_up_questions=assistant_msg.follow_up_questions,
        confidence=assistant_msg.confidence,
        created_at=assistant_msg.created_at,
    )


class WeakTopicResponse(BaseModel):
    document_id: str
    document_title: str
    card_count: int
    avg_easiness_factor: float
    sample_questions: List[str]


class GapReportResponse(BaseModel):
    user_id: str
    weak_topics: List[WeakTopicResponse]
    total_cards_analyzed: int
    struggling_card_count: int


@router.get("/gaps", response_model=GapReportResponse)
async def get_gap_report(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GapReportResponse:
    """Return a gap report identifying knowledge areas where the user is struggling.

    Analyses SM-2 easiness factors across reviewed flashcards and groups weak
    areas by source document so students know where to focus revision.
    """
    from services.gap_detection import detect_gaps

    report = detect_gaps(user_id=current_user.user_id, db=db)
    return GapReportResponse(
        user_id=report.user_id,
        weak_topics=[
            WeakTopicResponse(
                document_id=t.document_id,
                document_title=t.document_title,
                card_count=t.card_count,
                avg_easiness_factor=t.avg_easiness_factor,
                sample_questions=t.sample_questions,
            )
            for t in report.weak_topics
        ],
        total_cards_analyzed=report.total_cards_analyzed,
        struggling_card_count=report.struggling_card_count,
    )


class ExperimentVariantStats(BaseModel):
    variant: str
    document_count: int
    chunk_count: int
    avg_token_count: float


class ExperimentResultsResponse(BaseModel):
    experiment: str
    variants: List[ExperimentVariantStats]


@router.get("/experiments/results", response_model=ExperimentResultsResponse)
async def get_experiment_results(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExperimentResultsResponse:
    """Return per-strategy chunk metrics for the current user.

    Aggregates document and chunk counts plus average token count per
    chunking strategy so callers can compare experiment variants.
    """
    from sqlalchemy import func

    from models.chunk import Chunk
    from models.document import ChunkingStrategy, Document
    from services.ab_testing import CHUNKING_EXPERIMENT

    strategy_to_variant = {
        ChunkingStrategy.FIXED_SIZE: "fixed_size",
        ChunkingStrategy.SLIDING_WINDOW: "sliding_window",
        ChunkingStrategy.SEMANTIC_PARAGRAPH: "semantic_paragraph",
    }

    variants_stats = []
    for strategy, variant in strategy_to_variant.items():
        row = (
            db.query(
                func.count(func.distinct(Document.document_id)).label("doc_count"),
                func.count(Chunk.chunk_id).label("chunk_count"),
                func.coalesce(func.avg(Chunk.token_count), 0.0).label("avg_tokens"),
            )
            .join(Chunk, Chunk.document_id == Document.document_id)
            .filter(
                Document.user_id == current_user.user_id,
                Document.chunking_strategy == strategy,
            )
            .one()
        )
        variants_stats.append(
            ExperimentVariantStats(
                variant=variant,
                document_count=row.doc_count or 0,
                chunk_count=row.chunk_count or 0,
                avg_token_count=round(float(row.avg_tokens or 0), 2),
            )
        )

    return ExperimentResultsResponse(
        experiment=CHUNKING_EXPERIMENT,
        variants=variants_stats,
    )


@router.delete("/chat/sessions/{session_id}", status_code=204)
async def delete_chat_session(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete a chat session and all its messages."""
    session = (
        db.query(ChatSession)
        .filter(
            ChatSession.session_id == session_id,
            ChatSession.user_id == current_user.user_id,
        )
        .first()
    )
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    db.delete(session)
    db.commit()
