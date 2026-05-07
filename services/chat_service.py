"""Chat session orchestration service.

Extracts the message-send business logic from the route handler so the
handler is a thin adapter and this service is independently testable.

Reads go through :class:`ChatRepository` so the service is decoupled
from the ORM access pattern and easier to mock in tests. Writes still
use ``db.add`` directly — the service owns the transaction boundary
so user + assistant messages commit together, which is stronger than
``repo.save_message()``'s per-call flush.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from models.chat import ChatMessage, ChatSession
from models.jsonb_schemas import (
    validate_follow_up_questions,
    validate_generated_flashcards,
    validate_source_chunks,
)
from services.analytics import track_query_made
from services.llm_service import get_llm_service
from services.rag import RAGResponse, TutoringMode, get_rag_engine
from services.repositories import ChatRepository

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
        self,
        session: ChatSession,
        db: Session,
    ) -> tuple[list[dict[str, str]], bool]:
        """Return (history list, is_first_message) for the session.

        Reads through :class:`ChatRepository` rather than ``session.messages``
        so the query is explicit and the service can be tested with a
        repository mock.
        """
        repo = ChatRepository(db)
        loaded = repo.list_messages(session.session_id, limit=self.MAX_HISTORY_TURNS * 2)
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
        conversation_history, is_first_message = self._build_conversation_history(session, db)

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

        # Validate JSONB payloads before persistence — see
        # ``models/jsonb_schemas.py``. Catches schema drift in RAG output
        # at the write boundary rather than at a later read site.
        validated_source_chunks = validate_source_chunks(source_chunks_data)
        validated_generated_flashcards = validate_generated_flashcards(
            rag_response.generated_flashcards
        )
        validated_follow_up_questions = validate_follow_up_questions(
            rag_response.follow_up_questions
        )

        # Persist assistant message
        assistant_msg = ChatMessage(
            session_id=session.session_id,
            role="assistant",
            content=rag_response.answer,
            source_chunks=validated_source_chunks,
            generated_flashcards=validated_generated_flashcards,
            follow_up_questions=validated_follow_up_questions,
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

_chat_service: ChatService | None = None


def get_chat_service() -> ChatService:
    global _chat_service
    if _chat_service is None:
        _chat_service = ChatService()
    return _chat_service
