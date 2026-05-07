"""Private computation helpers for the ``/study/analytics`` endpoint.

Kept separate from :mod:`api.study.analytics` to keep that route file under
the project's hard 300-line limit. These helpers are intentionally not part
of the public surface of the package.

All aggregations are pushed down to SQL. The previous implementation
``.all()``-ed the full ``flashcards`` and ``study_sessions`` tables for the
current user and iterated in Python — which meant an analytics dashboard
hit for a user with 10k+ cards would transfer the whole row set over the
wire on every request. The refactored helpers do the bucketing, counting,
and averaging in Postgres and return a small tuple plus the minimal date
lists the streak computation needs.
"""

import logging
from datetime import date, datetime, timedelta
from uuid import UUID

from sqlalchemy import case, func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from api.study.schemas import RetentionDistribution, ReviewsByDayEntry

logger = logging.getLogger(__name__)


def compute_reviews_by_day(
    user_id: UUID, db: Session, today_naive: datetime
) -> list[ReviewsByDayEntry]:
    """Return flashcard review counts for the last 14 days, oldest -> newest.

    Group-by-date in SQL rather than loading every reviewed card into Python.
    Uses ``func.date()`` which both Postgres and SQLite support; SQLite in
    tests returns the date as a string, Postgres returns a ``date`` — both
    pass through ``.isoformat()`` via ``str()``/``date.isoformat()``.
    """
    from models.flashcard import Flashcard

    try:
        fourteen_days_ago = today_naive - timedelta(days=14)
        day_col = func.date(Flashcard.last_reviewed_at).label("day")
        rows = (
            db.query(day_col, func.count().label("count"))
            .filter(
                Flashcard.user_id == user_id,
                Flashcard.last_reviewed_at.isnot(None),
                Flashcard.last_reviewed_at >= fourteen_days_ago,
            )
            .group_by(day_col)
            .all()
        )
        counts: dict[str, int] = {}
        for d, c in rows:
            if d is None:
                continue
            # Postgres yields date, SQLite yields str — normalise to ISO.
            key = d if isinstance(d, str) else d.isoformat()
            counts[key] = int(c)

        return [
            ReviewsByDayEntry(
                date=(today_naive - timedelta(days=offset)).date().isoformat(),
                count=counts.get((today_naive - timedelta(days=offset)).date().isoformat(), 0),
            )
            for offset in range(13, -1, -1)
        ]
    except SQLAlchemyError as exc:
        logger.exception("DB error computing reviews_by_day: %s", exc)
        return [
            ReviewsByDayEntry(
                date=(today_naive - timedelta(days=offset)).date().isoformat(),
                count=0,
            )
            for offset in range(13, -1, -1)
        ]


def compute_flashcard_aggregates(
    user_id: UUID, db: Session, today_naive: datetime
) -> tuple[RetentionDistribution, int, int, float, list[date]]:
    """Return (retention_distribution, total_cards, due_today, avg_ef, review_dates).

    ``review_dates`` is the list of distinct ``last_reviewed_at`` dates fed
    into :func:`compute_study_streak` — small enough to transfer even for
    power users and sufficient for streak computation.
    """
    from models.flashcard import Flashcard

    retention = RetentionDistribution(easy=0, medium=0, hard=0)
    total_cards = 0
    due_today = 0
    avg_ef = 0.0
    review_dates: list[date] = []

    try:
        # SM-2 retention buckets computed in SQL via CASE. Same thresholds
        # as the pre-refactor Python loop so no behaviour change for callers.
        ef = Flashcard.easiness_factor
        bucket = case(
            (ef >= 2.5, "easy"),
            (ef >= 1.5, "medium"),
            else_="hard",
        ).label("bucket")
        due_expr = case(
            (
                (Flashcard.next_review_time.isnot(None))
                & (Flashcard.next_review_time <= today_naive),
                1,
            ),
            else_=0,
        )

        agg_row = (
            db.query(
                func.count().label("total"),
                func.coalesce(func.avg(ef), 0.0).label("avg_ef"),
                func.coalesce(func.sum(due_expr), 0).label("due_today"),
            )
            .filter(Flashcard.user_id == user_id)
            .one()
        )
        total_cards = int(agg_row.total or 0)
        avg_ef = round(float(agg_row.avg_ef or 0.0), 2)
        due_today = int(agg_row.due_today or 0)

        bucket_rows = (
            db.query(bucket, func.count().label("n"))
            .filter(Flashcard.user_id == user_id)
            .group_by(bucket)
            .all()
        )
        counts = {b: int(n) for b, n in bucket_rows}
        retention = RetentionDistribution(
            easy=counts.get("easy", 0),
            medium=counts.get("medium", 0),
            hard=counts.get("hard", 0),
        )

        # Only pull the dates that matter for the streak computation.
        date_rows = (
            db.query(func.date(Flashcard.last_reviewed_at).label("day"))
            .filter(
                Flashcard.user_id == user_id,
                Flashcard.last_reviewed_at.isnot(None),
            )
            .distinct()
            .all()
        )
        for (d,) in date_rows:
            if d is None:
                continue
            if isinstance(d, str):
                review_dates.append(date.fromisoformat(d))
            else:
                review_dates.append(d)
    except SQLAlchemyError as exc:
        logger.exception("DB error computing flashcard aggregates: %s", exc)

    return retention, total_cards, due_today, avg_ef, review_dates


def compute_session_aggregates(user_id: UUID, db: Session) -> tuple[int, int, list[date]]:
    """Return (total_sessions, total_questions, session_dates).

    ``session_dates`` is the distinct list of ``start_time`` dates across the
    user's study sessions, used by :func:`compute_study_streak`.
    """
    from models.study_session import StudySession

    total_sessions = 0
    total_questions = 0
    session_dates: list[date] = []

    try:
        row = (
            db.query(
                func.count().label("sessions"),
                func.coalesce(func.sum(StudySession.questions_asked), 0).label("questions"),
            )
            .filter(StudySession.user_id == user_id)
            .one()
        )
        total_sessions = int(row.sessions or 0)
        total_questions = int(row.questions or 0)

        date_rows = (
            db.query(func.date(StudySession.start_time).label("day"))
            .filter(
                StudySession.user_id == user_id,
                StudySession.start_time.isnot(None),
            )
            .distinct()
            .all()
        )
        for (d,) in date_rows:
            if d is None:
                continue
            if isinstance(d, str):
                session_dates.append(date.fromisoformat(d))
            else:
                session_dates.append(d)
    except SQLAlchemyError as exc:
        logger.exception("DB error computing session aggregates: %s", exc)

    return total_sessions, total_questions, session_dates


def compute_study_streak(
    session_dates: list[date], review_dates: list[date], today_naive: datetime
) -> int:
    """Count consecutive calendar days ending today with any activity.

    Consumes the pre-aggregated date lists returned by the two helpers
    above so no further DB access is needed and the caller does not need
    to hand over ORM entities.
    """
    active_days: set[date] = set(session_dates) | set(review_dates)

    today_date = today_naive.date()
    streak = 0
    cursor = today_date
    while cursor in active_days:
        streak += 1
        cursor = cursor - timedelta(days=1)
    return streak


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
        # Gap detection wraps DB + embedding service calls; we deliberately
        # catch broadly here because this is a dashboard best-effort — a
        # transient embedding outage must not fail the whole /analytics
        # response. Logged with full traceback so Sentry picks it up.
        logger.exception("Error detecting knowledge gaps: %s", exc)
        knowledge_gaps = []
    return knowledge_gaps
