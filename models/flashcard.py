"""Flashcard SQLAlchemy model for spaced repetition system."""

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from models.database import Base


class Flashcard(Base):
    """
    Flashcard model stored in Supabase Postgres.

    ``user_id`` is now a proper UUID FK referencing ``users.user_id`` — the
    original design stored the Clerk ID string here, but the application code
    has always passed ``str(current_user.user_id)`` (the UUID PK), so the
    data is consistent and the cast in migration m6n7o8p9q0r1 is safe.

    The FK enables JOIN-based queries and referential integrity enforcement.
    """

    __tablename__ = "flashcards"

    card_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # UUID FK to users.user_id (replaces the old VARCHAR(255) Clerk ID column)
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)
    source_chunk_id = Column(UUID(as_uuid=True), nullable=True)

    # SM-2 scheduling fields
    easiness_factor = Column(Float, nullable=False, default=2.5)
    interval = Column(Integer, nullable=False, default=1)
    repetitions = Column(Integer, nullable=False, default=0)
    next_review_time = Column(DateTime, nullable=False)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    last_reviewed_at = Column(DateTime, nullable=True)

    # Relationship back to User
    user = relationship("User", back_populates="flashcards")

    def __init__(
        self,
        card_id: Optional[str] = None,
        user_id=None,
        question: str = "",
        answer: str = "",
        source_chunk_id=None,
        easiness_factor: float = 2.5,
        interval: int = 1,
        repetitions: int = 0,
        next_review_time: Optional[datetime] = None,
        created_at: Optional[datetime] = None,
        last_reviewed_at: Optional[datetime] = None,
    ):
        self.card_id = uuid.UUID(card_id) if isinstance(card_id, str) else (card_id or uuid.uuid4())
        # Accept both UUID objects and UUID strings
        self.user_id = uuid.UUID(str(user_id)) if not isinstance(user_id, uuid.UUID) else user_id
        self.question = question
        self.answer = answer
        self.source_chunk_id = (
            uuid.UUID(source_chunk_id) if isinstance(source_chunk_id, str) else source_chunk_id
        )
        self.easiness_factor = easiness_factor
        self.interval = interval
        self.repetitions = repetitions
        # New cards are due immediately so they appear in the review queue
        # as soon as they are accepted.
        self.next_review_time = next_review_time or datetime.now(timezone.utc)
        self.created_at = created_at or datetime.now(timezone.utc)
        self.last_reviewed_at = last_reviewed_at

    def __repr__(self) -> str:
        return (
            f"<Flashcard(card_id={self.card_id}, user_id={self.user_id}, "
            f"interval={self.interval}, repetitions={self.repetitions})>"
        )
