"""Gap detection service — identifies weak knowledge areas from flashcard performance.

Analyzes SM-2 scheduling data to surface topics where the student consistently
struggles (low easiness factor or repeated failures), grouped by source document.
"""

import logging
from dataclasses import dataclass, field
from typing import List
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

# SM-2 easiness factors below this threshold indicate consistent difficulty
_STRUGGLE_THRESHOLD = 2.0
# Minimum cards per document to report a gap (avoids noise from single-card docs)
_MIN_CARDS = 2


@dataclass
class WeakTopic:
    """A weak area within a specific document."""

    document_id: str
    document_title: str
    card_count: int
    avg_easiness_factor: float
    sample_questions: List[str]


@dataclass
class GapReport:
    """Aggregated gap report for a user."""

    user_id: str
    weak_topics: List[WeakTopic] = field(default_factory=list)
    total_cards_analyzed: int = 0
    struggling_card_count: int = 0


def detect_gaps(user_id: UUID, db: Session, limit: int = 10) -> GapReport:
    """Identify documents where the user's flashcard performance is weakest.

    Queries flashcards with easiness_factor below the struggle threshold,
    joins through source_chunk_id → chunks → documents to group by document,
    and returns the top ``limit`` weak areas sorted by average easiness factor
    ascending (worst first).

    Args:
        user_id: UUID of the authenticated user.
        db: Active SQLAlchemy session.
        limit: Maximum number of weak topics to return.

    Returns:
        GapReport summarising weak areas with sample questions.
    """
    from models.flashcard import Flashcard
    from models.chunk import Chunk
    from models.document import Document

    total_cards = (
        db.query(func.count(Flashcard.card_id)).filter(Flashcard.user_id == user_id).scalar() or 0
    )

    # Cards the user is struggling with (low easiness factor, has been reviewed)
    struggling = (
        db.query(
            Document.document_id,
            Document.title,
            func.count(Flashcard.card_id).label("card_count"),
            func.avg(Flashcard.easiness_factor).label("avg_ef"),
        )
        .join(Chunk, Chunk.chunk_id == Flashcard.source_chunk_id)
        .join(Document, Document.document_id == Chunk.document_id)
        .filter(
            Flashcard.user_id == user_id,
            Flashcard.easiness_factor < _STRUGGLE_THRESHOLD,
            Flashcard.repetitions > 0,
        )
        .group_by(Document.document_id, Document.title)
        .having(func.count(Flashcard.card_id) >= _MIN_CARDS)
        .order_by(func.avg(Flashcard.easiness_factor).asc())
        .limit(limit)
        .all()
    )

    struggling_total = (
        db.query(func.count(Flashcard.card_id))
        .filter(
            Flashcard.user_id == user_id,
            Flashcard.easiness_factor < _STRUGGLE_THRESHOLD,
            Flashcard.repetitions > 0,
        )
        .scalar()
        or 0
    )

    weak_topics: List[WeakTopic] = []
    for row in struggling:
        # Fetch up to 3 sample questions for this document
        sample_cards = (
            db.query(Flashcard.question)
            .join(Chunk, Chunk.chunk_id == Flashcard.source_chunk_id)
            .filter(
                Flashcard.user_id == user_id,
                Chunk.document_id == row.document_id,
                Flashcard.easiness_factor < _STRUGGLE_THRESHOLD,
            )
            .limit(3)
            .all()
        )
        sample_questions = [r.question for r in sample_cards]

        weak_topics.append(
            WeakTopic(
                document_id=str(row.document_id),
                document_title=row.title,
                card_count=row.card_count,
                avg_easiness_factor=round(float(row.avg_ef), 3),
                sample_questions=sample_questions,
            )
        )

    return GapReport(
        user_id=str(user_id),
        weak_topics=weak_topics,
        total_cards_analyzed=total_cards,
        struggling_card_count=struggling_total,
    )


def get_struggle_ratio(user_id: UUID, db: Session) -> float:
    """Return the fraction of reviewed cards where the user is struggling (0.0–1.0)."""
    from models.flashcard import Flashcard

    total = (
        db.query(func.count(Flashcard.card_id))
        .filter(Flashcard.user_id == user_id, Flashcard.repetitions > 0)
        .scalar()
        or 0
    )
    if total == 0:
        return 0.0

    struggling = (
        db.query(func.count(Flashcard.card_id))
        .filter(
            Flashcard.user_id == user_id,
            Flashcard.repetitions > 0,
            Flashcard.easiness_factor < _STRUGGLE_THRESHOLD,
        )
        .scalar()
        or 0
    )
    return round(struggling / total, 3)
