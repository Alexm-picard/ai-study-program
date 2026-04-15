"""Flashcard service for spaced repetition system — Supabase Postgres backend.

Replaces the previous DynamoDB-based implementation.  All flashcard data is
now stored in the `flashcards` table in Supabase Postgres via SQLAlchemy.
"""

import logging
import uuid
from datetime import datetime
from typing import List, Optional, Union

from sqlalchemy.orm import Session

from models.database import SessionLocal
from models.flashcard import Flashcard
from services.spaced_repetition import (
    ReviewQuality,
    get_spaced_repetition_scheduler,
)

logger = logging.getLogger(__name__)


class FlashcardService:
    """Service for managing flashcards in Supabase Postgres."""

    def __init__(self, db: Optional[Session] = None):
        """
        Initialize the flashcard service.

        Args:
            db: Optional SQLAlchemy session.  If not provided a new session is
                created for each operation (useful when called outside a
                request context).
        """
        self._db = db
        self.scheduler = get_spaced_repetition_scheduler()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get_db(self) -> Session:
        """Return the injected session or open a new one."""
        if self._db is not None:
            return self._db
        return SessionLocal()

    def _close_db(self, db: Session) -> None:
        """Close the session only if we opened it ourselves."""
        if self._db is None:
            db.close()

    @staticmethod
    def _normalize_question(text: str) -> str:
        """Normalize a question for dedup comparison."""
        import re

        return re.sub(r"[^\w\s]", "", text.lower()).strip()

    def _find_duplicate(
        self, db: Session, user_id: Union[uuid.UUID, str], question: str
    ) -> Optional[Flashcard]:
        """Check if user already has a flashcard with a similar question.

        Loads the user's recent cards and compares normalized question text.
        Uses in-memory comparison to avoid DB-specific text functions.
        """
        norm_q = self._normalize_question(question)
        if not norm_q:
            return None

        recent_cards = (
            db.query(Flashcard)
            .filter(Flashcard.user_id == user_id)
            .order_by(Flashcard.created_at.desc())
            .limit(200)
            .all()
        )
        for card in recent_cards:
            if self._normalize_question(card.question) == norm_q:
                return card
        return None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def create_flashcard(
        self,
        user_id: Union[uuid.UUID, str],
        question: str,
        answer: str,
        source_chunk_id: Optional[str] = None,
        initial_ef_adjustment: float = 0.0,
    ) -> Optional[Flashcard]:
        """
        Create a new flashcard with default SM-2 parameters.

        Performs deduplication: if the user already has a flashcard with a
        substantially similar question (case-insensitive, stripped of
        punctuation), the existing card is returned instead of creating a
        duplicate.

        Requirements: 9.2, 9.3, 9.4, 9.5, 9.6

        Args:
            user_id: UUID of the card owner (users.user_id).
            question: The question / prompt text.
            answer: The answer text.
            source_chunk_id: Optional UUID of the source chunk.

        Returns:
            The persisted Flashcard instance, or the existing duplicate.
            Returns None if the card fails basic quality checks.
        """
        # Quality gate — reject empty cards
        if not question or not answer:
            return None

        # Dedup check — look for existing card with similar question
        db = self._get_db()
        try:
            existing = self._find_duplicate(db, user_id, question)
            if existing:
                logger.info("Flashcard dedup: found existing card %s", existing.card_id)
                return existing
        finally:
            self._close_db(db)

        # Schedule the first review immediately (not +1 day) so the card
        # appears in the "due" queue as soon as it's created.  The +1 day
        # default in the Flashcard model is appropriate for cards that come
        # back after a failed review, not for brand-new cards.
        # Adaptive difficulty: adjust initial EF based on content connectivity.
        # High-connectivity concepts are easier to recall → higher EF → longer
        # initial intervals.  Isolated facts get lower EF → more frequent reviews.
        adjusted_ef = max(1.3, min(3.0, 2.5 + initial_ef_adjustment))

        card = Flashcard(
            user_id=user_id,
            question=question,
            answer=answer,
            source_chunk_id=source_chunk_id,
            easiness_factor=adjusted_ef,
            interval=1,
            repetitions=0,
            next_review_time=datetime.utcnow(),
        )

        db = self._get_db()
        try:
            db.add(card)
            db.commit()
            db.refresh(card)
            logger.info(f"Created flashcard {card.card_id} for user {user_id}")
            return card
        except Exception:
            db.rollback()
            raise
        finally:
            self._close_db(db)

    def get_flashcard(self, card_id: str) -> Optional[Flashcard]:
        """
        Retrieve a flashcard by its primary key.

        Args:
            card_id: UUID string of the card.

        Returns:
            The Flashcard or None if not found.
        """
        db = self._get_db()
        try:
            return db.query(Flashcard).filter(Flashcard.card_id == card_id).first()
        finally:
            self._close_db(db)

    def get_due_cards(self, user_id: Union[uuid.UUID, str], limit: int = 20) -> List[Flashcard]:
        """
        Get flashcards due for review for a user.

        Queries the `flashcards` table for cards where:
          - user_id matches the requesting user
          - next_review_time <= current UTC time

        Requirements: 8.1, 8.2

        Args:
            user_id: UUID of the user (users.user_id).
            limit: Maximum number of cards to return (1–100).

        Returns:
            List of due Flashcard instances ordered by next_review_time ASC.
        """
        now = datetime.utcnow()
        db = self._get_db()
        try:
            cards = (
                db.query(Flashcard)
                .filter(
                    Flashcard.user_id == user_id,
                    Flashcard.next_review_time <= now,
                )
                .order_by(Flashcard.next_review_time.asc())
                .limit(limit)
                .all()
            )
            logger.info(f"Found {len(cards)} due cards for user {user_id}")
            return cards
        finally:
            self._close_db(db)

    def update_flashcard(self, card: Flashcard) -> Flashcard:
        """
        Persist an updated flashcard back to Postgres.

        Args:
            card: The Flashcard instance with updated fields.

        Returns:
            The refreshed Flashcard instance.
        """
        db = self._get_db()
        try:
            merged = db.merge(card)
            db.commit()
            db.refresh(merged)
            logger.info(f"Updated flashcard {merged.card_id}")
            return merged
        except Exception:
            db.rollback()
            raise
        finally:
            self._close_db(db)

    def delete_flashcard(self, card_id: str) -> None:
        """
        Delete a flashcard by ID.

        Args:
            card_id: UUID string of the card to delete.
        """
        db = self._get_db()
        try:
            card = db.query(Flashcard).filter(Flashcard.card_id == card_id).first()
            if card:
                db.delete(card)
                db.commit()
                logger.info(f"Deleted flashcard {card_id}")
        except Exception:
            db.rollback()
            raise
        finally:
            self._close_db(db)

    def submit_review(
        self,
        card_id: str,
        user_id: Union[uuid.UUID, str],
        quality_rating: int,
        response_time: int,
    ) -> Flashcard:
        """
        Submit a flashcard review and update SM-2 scheduling parameters.

        Requirements: 8.3, 8.4, 8.5, 8.6, 8.7, 8.8, 8.9, 8.10, 8.11, 8.12, 8.13

        Args:
            card_id: UUID string of the card being reviewed.
            user_id: UUID of the user (users.user_id) — used to verify ownership.
            quality_rating: SM-2 quality rating 0–5.
            response_time: Time taken to answer in seconds.

        Returns:
            The updated Flashcard instance.

        Raises:
            ValueError: If the rating is out of range or the card is not found.
            PermissionError: If the card does not belong to the user.
        """
        if not 0 <= quality_rating <= 5:
            raise ValueError(f"Quality rating must be between 0 and 5, got {quality_rating}")

        db = self._get_db()
        try:
            card = db.query(Flashcard).filter(Flashcard.card_id == card_id).first()
            if not card:
                raise ValueError(f"Flashcard {card_id} not found")

            # Normalize both sides to uuid.UUID before comparing — card.user_id is
            # always a UUID object (Postgres UUID column), while user_id may arrive
            # as a string from callers that do str(current_user.user_id).
            card_owner = (
                card.user_id
                if isinstance(card.user_id, uuid.UUID)
                else uuid.UUID(str(card.user_id))
            )
            caller_uuid = user_id if isinstance(user_id, uuid.UUID) else uuid.UUID(str(user_id))
            if card_owner != caller_uuid:
                raise PermissionError(f"Flashcard {card_id} does not belong to user {user_id}")

            quality = ReviewQuality(rating=quality_rating, response_time=response_time)
            updated_card = self.scheduler.submit_review(card, quality)

            # Persist the updated scheduling fields
            card.easiness_factor = updated_card.easiness_factor
            card.interval = updated_card.interval
            card.repetitions = updated_card.repetitions
            card.next_review_time = updated_card.next_review_time
            card.last_reviewed_at = datetime.utcnow()

            db.commit()
            db.refresh(card)

            logger.info(
                f"Submitted review for card {card_id}: "
                f"quality={quality_rating}, new_interval={card.interval} days"
            )

            # Schedule a TTL-based review reminder in DynamoDB (non-fatal)
            try:
                from services.dynamodb_scheduler import get_dynamodb_scheduler

                scheduler = get_dynamodb_scheduler()
                scheduler.schedule_card(
                    user_id=str(card.user_id),
                    card_id=str(card.card_id),
                    due_at=card.next_review_time,
                    question_preview=card.question[:100] if card.question else "",
                )
            except Exception as _ddb_exc:
                logger.debug("DynamoDB scheduling skipped: %s", _ddb_exc)

            return card
        except Exception:
            db.rollback()
            raise
        finally:
            self._close_db(db)


def get_flashcard_service(db: Optional[Session] = None) -> FlashcardService:
    """Return a FlashcardService instance, optionally bound to an existing session."""
    return FlashcardService(db=db)
