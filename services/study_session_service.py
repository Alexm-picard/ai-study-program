"""
Study session management service.

Extracts session lifecycle and stats logic from route handlers into a
dedicated service layer.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from models.study_session import StudySession

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SessionStats:
    """Aggregated stats for a study session."""

    questions_asked: int
    flashcards_reviewed: int
    average_confidence: float


class StudySessionService:
    """Manages study session lifecycle and statistics."""

    def get_or_create_active_session(
        self,
        user_id: str,
        db: Session,
    ) -> StudySession:
        """Find an open session for the user, or create one."""
        active_session = (
            db.query(StudySession)
            .filter(
                StudySession.user_id == user_id,
                StudySession.end_time.is_(None),
            )
            .first()
        )
        if not active_session:
            active_session = StudySession(
                user_id=user_id,
                start_time=datetime.now(timezone.utc),
                questions_asked=0,
                flashcards_reviewed=0,
                average_confidence=0.0,
                topics_discussed=[],
            )
            db.add(active_session)
        return active_session

    def record_query(
        self,
        session: StudySession,
        confidence: float,
        db: Session,
    ) -> None:
        """Increment question count and update running average confidence."""
        session.questions_asked += 1
        total_conf = session.average_confidence * (session.questions_asked - 1) + confidence
        session.average_confidence = total_conf / session.questions_asked
        db.commit()

    def record_flashcard_review(
        self,
        session: StudySession,
        db: Session,
    ) -> None:
        """Increment flashcard review count."""
        session.flashcards_reviewed += 1
        db.commit()

    def compute_stats(self, session: StudySession) -> SessionStats:
        """Return a read-only snapshot of session metrics."""
        return SessionStats(
            questions_asked=session.questions_asked,
            flashcards_reviewed=session.flashcards_reviewed,
            average_confidence=session.average_confidence,
        )


# Singleton
_session_service: StudySessionService | None = None


def get_study_session_service() -> StudySessionService:
    global _session_service
    if _session_service is None:
        _session_service = StudySessionService()
    return _session_service
