"""Chat session endpoints."""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from api.auth import get_current_user
from api.security import validate_prompt
from api.study.schemas import (
    ChatMessageResponse,
    ChatSessionCreate,
    ChatSessionDetailResponse,
    ChatSessionResponse,
    ChunkReference,
    SendMessageRequest,
)
from models.chat import ChatMessage, ChatSession
from models.database import get_db
from models.user import User
from services.analytics import track_chat_message_sent, track_chat_session_created
from services.rag import TutoringMode
from services.repositories import ChatRepository

logger = logging.getLogger(__name__)

router = APIRouter(tags=["study"])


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
    track_chat_session_created(
        user_id=str(current_user.user_id),
        session_id=str(session.session_id),
        tutoring_mode=stored_mode,
    )
    return ChatSessionResponse(
        session_id=session.session_id,
        title=session.title,
        tutoring_mode=session.tutoring_mode,
        document_id=session.document_id,
        created_at=session.created_at,
        last_message_at=session.last_message_at,
        message_count=0,
    )


@router.get("/chat/sessions", response_model=list[ChatSessionResponse])
async def list_chat_sessions(
    limit: int = Query(
        200,
        ge=1,
        le=500,
        description="Maximum number of sessions to return (newest first). "
        "Upper bound is a cap — clients wanting more should add cursor "
        "pagination when chat history grows past this threshold.",
    ),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ChatSessionResponse]:
    """List chat sessions for the current user, newest first.

    Previously this endpoint (a) returned an unbounded list and (b) called
    ``len(s.messages)`` per row which triggered an N+1 read of every
    message in every session. Now it bounds results with ``limit`` and
    gets message counts via a single LEFT JOIN aggregate — one DB round
    trip regardless of session count.
    """
    msg_count = (
        db.query(ChatMessage.session_id, func.count().label("count"))
        .group_by(ChatMessage.session_id)
        .subquery()
    )

    rows = (
        db.query(ChatSession, func.coalesce(msg_count.c.count, 0).label("message_count"))
        .outerjoin(msg_count, msg_count.c.session_id == ChatSession.session_id)
        .filter(ChatSession.user_id == current_user.user_id)
        .order_by(
            ChatSession.last_message_at.desc().nulls_last(),
            ChatSession.created_at.desc(),
        )
        .limit(limit)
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
            message_count=int(count),
        )
        for s, count in rows
    ]


@router.get("/chat/sessions/{session_id}", response_model=ChatSessionDetailResponse)
async def get_chat_session(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatSessionDetailResponse:
    """Get a chat session with all its messages."""
    session = ChatRepository(db).get_session(session_id, current_user.user_id)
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
    """Send a message in a chat session and get an AI response."""
    session = ChatRepository(db).get_session(session_id, current_user.user_id)
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")

    try:
        sanitized_content = validate_prompt(request.content, max_length=1000)
    except ValueError:
        raise HTTPException(status_code=400, detail="Message content must be non-empty.")

    try:
        from services.chat_service import get_chat_service

        result = await get_chat_service().send_message(
            session=session,
            content=sanitized_content,
            user_id=current_user.user_id,
            db=db,
        )
    except ValueError as exc:
        logger.debug("Invalid chat message parameters: %s", exc)
        raise HTTPException(status_code=400, detail="Invalid message parameters")
    except Exception as exc:
        # Last-resort catch: the chat service aggregates DB + RAG + LLM
        # calls, any of which may raise their own exception class. We
        # never 500 uncontrolled on a user message — Sentry captures the
        # traceback via the global handler + sentry_sdk integration.
        logger.exception("Error processing chat message: %s", exc)
        raise HTTPException(
            status_code=500, detail="An error occurred while processing your message"
        )

    assistant_msg = result.assistant_message
    track_chat_message_sent(
        user_id=str(current_user.user_id),
        session_id=str(session_id),
        tutoring_mode=session.tutoring_mode or "",
        message_length=len(sanitized_content),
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
            for c in result.source_chunks_data
        ],
        generated_flashcards=assistant_msg.generated_flashcards,
        follow_up_questions=assistant_msg.follow_up_questions,
        confidence=assistant_msg.confidence,
        created_at=assistant_msg.created_at,
    )


@router.delete("/chat/sessions/{session_id}", status_code=204)
async def delete_chat_session(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete a chat session and all its messages."""
    repo = ChatRepository(db)
    session = repo.get_session(session_id, current_user.user_id)
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    repo.delete_session(session)
    db.commit()
