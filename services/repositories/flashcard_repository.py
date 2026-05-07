"""Repository for the Flashcard aggregate (SM-2 spaced repetition)."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from models.flashcard import Flashcard


class FlashcardRepository:
    """Data-access boundary for Flashcard rows."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_id(self, flashcard_id: UUID, user_id: UUID) -> Flashcard | None:
        """Return the user's flashcard by id, or None if not found / not owned.

        Note: the Flashcard model uses ``card_id`` as the primary key.
        """
        return (
            self._db.query(Flashcard)
            .filter(Flashcard.card_id == flashcard_id, Flashcard.user_id == user_id)
            .first()
        )

    def list_for_user(self, user_id: UUID, limit: int = 200) -> list[Flashcard]:
        """Return the user's flashcards (newest first) capped at ``limit``."""
        return (
            self._db.query(Flashcard)
            .filter(Flashcard.user_id == user_id)
            .order_by(Flashcard.created_at.desc())
            .limit(limit)
            .all()
        )

    def list_due(self, user_id: UUID) -> list[Flashcard]:
        """Return cards whose SM-2 ``next_review_time`` is now or earlier."""
        now = datetime.now(timezone.utc)
        return (
            self._db.query(Flashcard)
            .filter(Flashcard.user_id == user_id, Flashcard.next_review_time <= now)
            .order_by(Flashcard.next_review_time.asc())
            .all()
        )

    def save(self, flashcard: Flashcard) -> Flashcard:
        """Insert or update ``flashcard`` and flush."""
        self._db.add(flashcard)
        self._db.flush()
        return flashcard

    def delete(self, flashcard: Flashcard) -> None:
        """Hard-delete ``flashcard``."""
        self._db.delete(flashcard)
        self._db.flush()
