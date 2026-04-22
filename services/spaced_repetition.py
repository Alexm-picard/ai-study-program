"""Spaced repetition scheduler using modified SM-2 algorithm."""

import logging
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

from models.flashcard import Flashcard

logger = logging.getLogger(__name__)


class ReviewQuality(NamedTuple):
    """Review quality rating from user."""

    rating: int  # 0-5
    response_time: int  # seconds


class ScheduleUpdate(NamedTuple):
    """Updated scheduling parameters after review."""

    new_interval: int  # days
    new_easiness_factor: float
    new_repetitions: int
    next_review_time: datetime


class SpacedRepetitionScheduler:
    """
    Modified SM-2 algorithm for spaced repetition scheduling.

    The SM-2 algorithm adjusts review intervals based on:
    - Quality of recall (0-5 rating)
    - Current easiness factor (difficulty)
    - Number of successful repetitions
    - Response time (optional adjustment)

    Quality ratings:
    - 0: Complete blackout
    - 1: Incorrect, but recognized answer
    - 2: Incorrect, but easy to recall
    - 3: Correct, but difficult
    - 4: Correct, with hesitation
    - 5: Perfect recall
    """

    MIN_EASINESS_FACTOR = 1.3
    RESPONSE_TIME_THRESHOLD = 30  # seconds
    RESPONSE_TIME_PENALTY = 0.9  # 10% reduction

    def calculate_next_interval(self, card: Flashcard, quality: ReviewQuality) -> ScheduleUpdate:
        """
        Calculate next review interval using modified SM-2 algorithm.

        Algorithm:
        1. Update easiness factor based on quality rating
        2. Ensure easiness factor >= 1.3
        3. Calculate interval based on repetitions and quality
        4. Apply response time adjustment if needed
        5. Ensure minimum interval of 1 day

        Args:
            card: The flashcard being reviewed
            quality: The review quality (rating and response time)

        Returns:
            ScheduleUpdate with new parameters
        """
        # Validate quality rating
        if not 0 <= quality.rating <= 5:
            raise ValueError(f"Quality rating must be between 0 and 5, got {quality.rating}")

        # Step 1: Update easiness factor using SM-2 formula
        # EF' = EF + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
        new_ef = card.easiness_factor + (
            0.1 - (5 - quality.rating) * (0.08 + (5 - quality.rating) * 0.02)
        )

        # Step 2: Ensure easiness factor never falls below 1.3
        if new_ef < self.MIN_EASINESS_FACTOR:
            new_ef = self.MIN_EASINESS_FACTOR

        # Step 3: Calculate interval based on quality
        if quality.rating < 3:
            # Incorrect response - reset interval and repetitions
            new_interval = 1
            new_repetitions = 0
        else:
            # Correct response - increase interval
            if card.repetitions == 0:
                new_interval = 1
            elif card.repetitions == 1:
                new_interval = 6
            else:
                # For repetitions >= 2, multiply previous interval by easiness factor
                new_interval = round(card.interval * new_ef)

            new_repetitions = card.repetitions + 1

        # Step 4: Apply response time adjustment
        if quality.response_time > self.RESPONSE_TIME_THRESHOLD:
            # Slow response - reduce interval by 10%
            new_interval = round(new_interval * self.RESPONSE_TIME_PENALTY)

        # Step 5: Ensure minimum interval of 1 day
        if new_interval < 1:
            new_interval = 1

        # Calculate next review time
        next_review_time = datetime.now(timezone.utc) + timedelta(days=new_interval)

        logger.info(
            "SM-2 calc card=%s quality=%s old_interval=%s new_interval=%s old_ef=%.2f new_ef=%.2f reps=%s",
            card.card_id,
            quality.rating,
            card.interval,
            new_interval,
            card.easiness_factor,
            new_ef,
            new_repetitions,
        )

        return ScheduleUpdate(
            new_interval=new_interval,
            new_easiness_factor=new_ef,
            new_repetitions=new_repetitions,
            next_review_time=next_review_time,
        )

    def submit_review(self, card: Flashcard, quality: ReviewQuality) -> Flashcard:
        """
        Submit a review and update the card's scheduling parameters.

        Args:
            card: The flashcard being reviewed
            quality: The review quality

        Returns:
            Updated flashcard with new scheduling parameters
        """
        # Calculate new scheduling parameters
        update = self.calculate_next_interval(card, quality)

        # Update card
        card.easiness_factor = update.new_easiness_factor
        card.interval = update.new_interval
        card.repetitions = update.new_repetitions
        card.next_review_time = update.next_review_time
        card.last_reviewed_at = datetime.now(timezone.utc)

        return card


def estimate_content_difficulty(
    chunk_embedding: list[float],
    neighbor_embeddings: list[list[float]],
) -> float:
    """Estimate content difficulty from embedding connectivity.

    Concepts that are highly connected to many other chunks (high average
    cosine similarity) are easier to recall because the student has more
    mental anchors.  Isolated facts (low connectivity) are harder.

    Returns an initial easiness factor adjustment in [-0.3, +0.3] that should
    be added to the default EF of 2.5.

    Args:
        chunk_embedding: Embedding of the flashcard's source chunk.
        neighbor_embeddings: Embeddings of other chunks from the same document.

    Returns:
        Float adjustment to add to the default 2.5 EF.
    """
    if not neighbor_embeddings:
        return 0.0

    import math

    def _cosine(a: list[float], b: list[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b, strict=False))
        na = math.sqrt(sum(x * x for x in a))
        nb = math.sqrt(sum(x * x for x in b))
        if na == 0 or nb == 0:
            return 0.0
        return dot / (na * nb)

    similarities = [_cosine(chunk_embedding, n) for n in neighbor_embeddings]
    avg_sim = sum(similarities) / len(similarities)

    # Map avg similarity to EF adjustment:
    # High connectivity (avg_sim > 0.7) → easier → +0.3
    # Low connectivity (avg_sim < 0.3) → harder → -0.3
    # Linear interpolation between
    adjustment = (avg_sim - 0.5) * 1.5  # maps 0.3→-0.3, 0.5→0, 0.7→+0.3
    return max(-0.3, min(0.3, adjustment))


def get_spaced_repetition_scheduler() -> SpacedRepetitionScheduler:
    """Get singleton instance of SpacedRepetitionScheduler."""
    return SpacedRepetitionScheduler()


def compute_ef_adjustment(chunk_id: str, db) -> float:
    """Compute adaptive EF adjustment from a source chunk's embedding connectivity.

    Looks up the chunk embedding in the DB, fetches sibling chunks from the
    same document, and uses cosine similarity as a proxy for concept
    connectivity.  Returns 0.0 on any error (non-fatal).

    Args:
        chunk_id: UUID string of the source chunk.
        db: SQLAlchemy session.

    Returns:
        Float adjustment to add to the default 2.5 EF, in [-0.3, +0.3].
    """
    from sqlalchemy import text as sa_text

    from services.pgvector_utils import parse_embedding_text

    try:
        row = db.execute(
            sa_text(
                "SELECT document_id, embedding::text AS emb_text "
                "FROM chunks WHERE chunk_id = :cid AND embedding IS NOT NULL"
            ),
            {"cid": chunk_id},
        ).fetchone()
        if not row or not row.emb_text:
            return 0.0

        chunk_emb = parse_embedding_text(row.emb_text)
        if chunk_emb is None:
            return 0.0

        neighbors = db.execute(
            sa_text(
                "SELECT embedding::text AS emb_text FROM chunks "
                "WHERE document_id = :did AND chunk_id != :cid "
                "AND embedding IS NOT NULL LIMIT 20"
            ),
            {"did": str(row.document_id), "cid": chunk_id},
        ).fetchall()

        neighbor_embs = [
            e for n in neighbors if (e := parse_embedding_text(n.emb_text)) is not None
        ]

        return estimate_content_difficulty(chunk_emb, neighbor_embs)
    except Exception as exc:
        logger.debug("compute_ef_adjustment failed (non-fatal): %s", exc)
        return 0.0
