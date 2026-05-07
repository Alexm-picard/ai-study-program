"""Repository for ChatSession + ChatMessage aggregates.

Owns the DB access patterns for chat: session lookup by id, message listing
by session, and message insertion. Keeps the chat service free of raw ORM
queries so handler-tier code remains testable without a live DB.
"""

from uuid import UUID

from sqlalchemy.orm import Session

from models.chat import ChatMessage, ChatSession


class ChatRepository:
    """Data-access boundary for chat sessions and their messages."""

    def __init__(self, db: Session) -> None:
        self._db = db

    # ------------------------------------------------------------------ #
    # ChatSession                                                         #
    # ------------------------------------------------------------------ #

    def get_session(self, session_id: UUID, user_id: UUID) -> ChatSession | None:
        """Return the session if it exists AND belongs to the user, else None."""
        return (
            self._db.query(ChatSession)
            .filter(ChatSession.session_id == session_id, ChatSession.user_id == user_id)
            .first()
        )

    def list_sessions_for_user(
        self,
        user_id: UUID,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ChatSession]:
        """List a user's sessions newest-first. Offset-based for now; swap to
        keyset when this list grows past ~1k entries per user.
        """
        return (
            self._db.query(ChatSession)
            .filter(ChatSession.user_id == user_id)
            .order_by(ChatSession.created_at.desc())
            .limit(limit)
            .offset(offset)
            .all()
        )

    def save_session(self, session: ChatSession) -> ChatSession:
        """Insert or update ``session`` and flush."""
        self._db.add(session)
        self._db.flush()
        return session

    def delete_session(self, session: ChatSession) -> None:
        """Delete a session. ChatMessage rows cascade via FK (``ondelete='CASCADE'``)."""
        self._db.delete(session)
        self._db.flush()

    # ------------------------------------------------------------------ #
    # ChatMessage                                                         #
    # ------------------------------------------------------------------ #

    def list_messages(self, session_id: UUID, limit: int = 200) -> list[ChatMessage]:
        """List all messages for a session in chronological order."""
        return (
            self._db.query(ChatMessage)
            .filter(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.created_at.asc())
            .limit(limit)
            .all()
        )

    def save_message(self, message: ChatMessage) -> ChatMessage:
        """Persist a single user-or-assistant message to a session."""
        self._db.add(message)
        self._db.flush()
        return message

    def count_messages(self, session_id: UUID) -> int:
        """Return the number of messages in a session (cheap COUNT(*) query)."""
        return self._db.query(ChatMessage).filter(ChatMessage.session_id == session_id).count()
