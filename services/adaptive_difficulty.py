"""Adaptive difficulty service — adjusts tutoring complexity to user performance.

Computes a difficulty level from the user's SM-2 flashcard data so the RAG
engine can calibrate explanation depth and vocabulary accordingly.
"""

import logging
from enum import Enum
from uuid import UUID

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


class DifficultyLevel(str, Enum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


# Thresholds based on SM-2 easiness factor
# Average EF > 2.5 → advanced; 2.0–2.5 → intermediate; < 2.0 → beginner
_ADVANCED_EF = 2.5
_INTERMEDIATE_EF = 2.0
# Minimum reviewed cards before we trust the computed level
_MIN_REVIEWED = 5


def compute_difficulty_level(user_id: UUID, db: Session) -> DifficultyLevel:
    """Return the difficulty level that best matches the user's current performance.

    Uses the average SM-2 easiness factor across all reviewed flashcards as a
    proxy for mastery.  New users (fewer than ``_MIN_REVIEWED`` reviewed cards)
    default to INTERMEDIATE so they receive clear but not dumbed-down explanations.

    Args:
        user_id: UUID of the authenticated user.
        db: Active SQLAlchemy session.

    Returns:
        DifficultyLevel enum value.
    """
    from sqlalchemy import func

    from models.flashcard import Flashcard

    row = (
        db.query(
            func.count(Flashcard.card_id).label("reviewed"),
            func.avg(Flashcard.easiness_factor).label("avg_ef"),
        )
        .filter(Flashcard.user_id == user_id, Flashcard.repetitions > 0)
        .one()
    )

    reviewed = row.reviewed or 0
    avg_ef = float(row.avg_ef or 2.5)

    if reviewed < _MIN_REVIEWED:
        return DifficultyLevel.INTERMEDIATE

    if avg_ef >= _ADVANCED_EF:
        return DifficultyLevel.ADVANCED
    if avg_ef >= _INTERMEDIATE_EF:
        return DifficultyLevel.INTERMEDIATE
    return DifficultyLevel.BEGINNER


def difficulty_hint(level: DifficultyLevel) -> str:
    """Return a one-sentence instruction to embed in the system prompt."""
    hints = {
        DifficultyLevel.BEGINNER: (
            "The student is a beginner — use simple language, short sentences, "
            "and concrete examples. Avoid jargon."
        ),
        DifficultyLevel.INTERMEDIATE: (
            "The student has foundational knowledge — use clear explanations "
            "and introduce terminology with brief definitions."
        ),
        DifficultyLevel.ADVANCED: (
            "The student is advanced — use precise technical language, assume "
            "domain familiarity, and favour depth over breadth."
        ),
    }
    return hints[level]
