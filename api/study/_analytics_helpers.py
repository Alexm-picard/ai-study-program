"""Private computation helpers for the ``/study/analytics`` endpoint.

Kept separate from :mod:`api.study.analytics` to keep that route file under
the project's hard 300-line limit. These helpers are intentionally not part
of the public surface of the package.
"""

import logging
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy.orm import Session

from api.study.schemas import RetentionDistribution, ReviewsByDayEntry

logger = logging.getLogger(__name__)


def compute_reviews_by_day(
    user_id: UUID, db: Session, today_naive: datetime
) -> list[ReviewsByDayEntry]:
    """Return flashcard review counts for the last 14 days, oldest -> newest."""
    from models.flashcard import Flashcard

    try:
        fourteen_days_ago = today_naive - timedelta(days=14)
        reviewed_cards = (
            db.query(Flashcard)
            .filter(
                Flashcard.user_id == user_id,
                Flashcard.last_reviewed_at.isnot(None),
                Flashcard.last_reviewed_at >= fourteen_days_ago,
            )
            .all()
        )
        counts: dict = {}
        for card in reviewed_cards:
            if card.last_reviewed_at is None:
                continue
            day_key = card.last_reviewed_at.date().isoformat()
            counts[day_key] = counts.get(day_key, 0) + 1

        return [
            ReviewsByDayEntry(
                date=(today_naive - timedelta(days=offset)).date().isoformat(),
                count=counts.get((today_naive - timedelta(days=offset)).date().isoformat(), 0),
            )
            for offset in range(13, -1, -1)
        ]
    except Exception as exc:
        logger.exception("Error computing reviews_by_day: %s", exc)
        return [
            ReviewsByDayEntry(
                date=(today_naive - timedelta(days=offset)).date().isoformat(),
                count=0,
            )
            for offset in range(13, -1, -1)
        ]


def compute_flashcard_aggregates(
    user_id: UUID, db: Session, today_naive: datetime
) -> tuple[RetentionDistribution, int, int, float, list]:
    """Return (retention_distribution, total_cards, due_today, avg_ef, all_cards)."""
    from models.flashcard import Flashcard

    retention = RetentionDistribution(easy=0, medium=0, hard=0)
    total_cards = 0
    due_today = 0
    avg_ef = 0.0
    all_cards: list = []
    try:
        all_cards = db.query(Flashcard).filter(Flashcard.user_id == user_id).all()
        total_cards = len(all_cards)
        easy = medium = hard = 0
        ef_sum = 0.0
        for card in all_cards:
            ef = float(card.easiness_factor or 0.0)
            ef_sum += ef
            if ef >= 2.5:
                easy += 1
            elif ef >= 1.5:
                medium += 1
            else:
                hard += 1
            if card.next_review_time is not None and card.next_review_time <= today_naive:
                due_today += 1
        retention = RetentionDistribution(easy=easy, medium=medium, hard=hard)
        avg_ef = round(ef_sum / total_cards, 2) if total_cards else 0.0
    except Exception as exc:
        logger.exception("Error computing flashcard aggregates: %s", exc)

    return retention, total_cards, due_today, avg_ef, all_cards


def compute_session_aggregates(user_id: UUID, db: Session) -> tuple[int, int, list]:
    """Return (total_sessions, total_questions, session_rows)."""
    from models.study_session import StudySession

    total_sessions = 0
    total_questions = 0
    session_rows: list = []
    try:
        session_rows = db.query(StudySession).filter(StudySession.user_id == user_id).all()
        total_sessions = len(session_rows)
        total_questions = sum(int(s.questions_asked or 0) for s in session_rows)
    except Exception as exc:
        logger.exception("Error computing session aggregates: %s", exc)

    return total_sessions, total_questions, session_rows


def compute_study_streak(session_rows: list, all_cards: list, today_naive: datetime) -> int:
    """Count consecutive calendar days ending today with any activity."""
    try:
        active_days: set = set()
        for s in session_rows:
            if s.start_time is not None:
                active_days.add(s.start_time.date())
        try:
            for card in all_cards:
                if card.last_reviewed_at is not None:
                    active_days.add(card.last_reviewed_at.date())
        except NameError as exc:
            logger.debug("all_cards not defined when building active days: %s", exc)

        today_date = today_naive.date()
        streak = 0
        cursor = today_date
        while cursor in active_days:
            streak += 1
            cursor = cursor - timedelta(days=1)
        return streak
    except Exception as exc:
        logger.exception("Error computing study streak: %s", exc)
        return 0


def compute_knowledge_gaps(user_id: UUID, db: Session) -> list[dict]:
    """Return knowledge-gap summaries or an empty list on failure."""
    knowledge_gaps: list[dict] = []
    try:
        from services.gap_detection import detect_gaps

        report = detect_gaps(user_id, db)
        weak_topics = getattr(report, "weak_topics", None)
        if weak_topics is not None:
            for t in weak_topics:
                knowledge_gaps.append(
                    {
                        "document_id": str(getattr(t, "document_id", "")),
                        "document_title": getattr(t, "document_title", ""),
                        "card_count": int(getattr(t, "card_count", 0) or 0),
                        "avg_easiness_factor": float(getattr(t, "avg_easiness_factor", 0.0) or 0.0),
                        "sample_questions": list(getattr(t, "sample_questions", []) or []),
                    }
                )
    except Exception as exc:
        logger.exception("Error detecting knowledge gaps: %s", exc)
        knowledge_gaps = []
    return knowledge_gaps
