"""Chat session orchestration service.

Extracts the message-send business logic from the route handler so the
handler is a thin adapter and this service is independently testable.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

from sqlalchemy.orm import Session

from models.chat import ChatMessage, ChatSession
from services.analytics import track_query_made
from services.llm_service import get_llm_service
from services.rag import RAGResponse, TutoringMode, get_rag_engine

logger = logging.getLogger(__name__)


@dataclass
class SendMessageResult:
    """Result of sending a chat message."""

    assistant_message: ChatMessage
    source_chunks_data: list[dict[str, Any]]
    rag_response: RAGResponse


class ChatService:
    """Orchestrates chat message sending within a session.

    Responsibilities:
    - Build conversation history from prior session messages
    - Persist the user message
    - Run the RAG pipeline
    - Persist the assistant message with source chunks
    - Update session metadata (last_message_at, auto-title)
    - Emit analytics events
    """

    # Maximum number of prior turns to include in conversation history.
    # Keeps prompt size bounded without needing to trim aggressively here —
    # services/context_manager.py handles token-level trimming before the LLM call.
    MAX_HISTORY_TURNS = 20

    def _build_conversation_history(
        self, session: ChatSession
    ) -> tuple[list[dict[str, str]], bool]:
        """Return (history list, is_first_message) from the session's messages."""
        loaded = list(session.messages)
        prior = loaded[-self.MAX_HISTORY_TURNS :]
        history = [{"role": m.role, "content": m.content} for m in prior]
        return history, len(loaded) == 0

    async def send_message(
        self,
        session: ChatSession,
        content: str,
        user_id: UUID,
        db: Session,
    ) -> SendMessageResult:
        """Run the full send-message pipeline and persist both messages.

        Args:
            session: The ChatSession to send into (already ownership-checked).
            content: Sanitized user message content.
            user_id: UUID of the authenticated user.
            db: Active SQLAlchemy session.

        Returns:
            SendMessageResult with persisted assistant message and metadata.

        Raises:
            ValueError: If the RAG engine rejects the question.
            Exception: Re-raised from RAG/LLM calls for the handler to translate.
        """
        conversation_history, is_first_message = self._build_conversation_history(session)

        # Persist user message first so it's in the DB even if RAG fails
        user_msg = ChatMessage(
            session_id=session.session_id,
            role="user",
            content=content,
        )
        db.add(user_msg)

        # Resolve tutoring mode
        try:
            tutoring_mode = TutoringMode(session.tutoring_mode)
        except ValueError:
            tutoring_mode = TutoringMode.DIRECT_EXPLANATION

        # Run RAG pipeline
        rag_engine = get_rag_engine()
        rag_response = await rag_engine.query(
            question=content,
            user_id=user_id,
            db=db,
            tutoring_mode=tutoring_mode,
            document_id=str(session.document_id) if session.document_id else None,
            conversation_history=conversation_history,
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
            session_id=session.session_id,
            role="assistant",
            content=rag_response.answer,
            source_chunks=source_chunks_data,
            generated_flashcards=rag_response.generated_flashcards,
            follow_up_questions=rag_response.follow_up_questions,
            confidence=rag_response.confidence,
        )
        db.add(assistant_msg)

        # Update session metadata
        session.last_message_at = datetime.now(timezone.utc)

        # Auto-title: generate a short title on the very first message
        if is_first_message and session.title == "New Chat":
            try:
                llm_service = get_llm_service()
                session.title = await llm_service.generate_title(content)
            except Exception as exc:
                logger.warning("Auto-title generation failed (non-fatal): %s", exc)

        db.commit()
        db.refresh(assistant_msg)

        # Analytics (non-fatal)
        try:
            track_query_made(
                user_id=str(user_id),
                tutoring_mode=tutoring_mode.value,
                cached=rag_response.cached,
                confidence=rag_response.confidence,
            )
        except Exception as exc:
            logger.debug("Analytics tracking failed (non-fatal): %s", exc)

        return SendMessageResult(
            assistant_message=assistant_msg,
            source_chunks_data=source_chunks_data,
            rag_response=rag_response,
        )


# ---------------------------------------------------------------------------
# Singleton
# ---------------------------------------------------------------------------

_chat_service: Optional[ChatService] = None


def get_chat_service() -> ChatService:
    global _chat_service
    if _chat_service is None:
        _chat_service = ChatService()
    return _chat_service
