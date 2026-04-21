"""Tests for services/study_session_service.py."""

import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from services.study_session_service import (
    SessionStats,
    StudySessionService,
    get_study_session_service,
)

# ---------------------------------------------------------------------------
# In-memory DB fixture
# ---------------------------------------------------------------------------


@pytest.fixture()
def db():
    import models  # noqa: F401
    from models.database import Base

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


@pytest.fixture()
def user_id():
    return uuid.uuid4()


# ---------------------------------------------------------------------------
# get_or_create_active_session
# ---------------------------------------------------------------------------


def test_creates_new_session_when_none_exists(db, user_id):
    svc = StudySessionService()
    session = svc.get_or_create_active_session(user_id, db)
    assert session is not None
    assert session.user_id == user_id
    assert session.end_time is None


def test_returns_existing_open_session(db, user_id):
    svc = StudySessionService()
    s1 = svc.get_or_create_active_session(user_id, db)
    db.flush()
    s2 = svc.get_or_create_active_session(user_id, db)
    # Should return the same session object (both refer to the same row)
    assert s1.user_id == s2.user_id
    assert s1.start_time == s2.start_time


def test_creates_new_session_if_all_sessions_are_closed(db, user_id):
    from models.study_session import StudySession

    # Insert a closed session manually
    closed = StudySession(
        user_id=user_id,
        start_time=datetime.now(timezone.utc),
        end_time=datetime.now(timezone.utc),
        questions_asked=3,
        flashcards_reviewed=1,
        average_confidence=0.7,
        topics_discussed=[],
    )
    db.add(closed)
    db.commit()

    svc = StudySessionService()
    session = svc.get_or_create_active_session(user_id, db)
    assert session.end_time is None
    assert session.questions_asked == 0


# ---------------------------------------------------------------------------
# record_query
# ---------------------------------------------------------------------------


def test_record_query_increments_question_count(db, user_id):
    svc = StudySessionService()
    session = svc.get_or_create_active_session(user_id, db)
    assert session.questions_asked == 0

    svc.record_query(session, confidence=0.8, db=db)
    assert session.questions_asked == 1


def test_record_query_running_average_first_question(db, user_id):
    svc = StudySessionService()
    session = svc.get_or_create_active_session(user_id, db)
    svc.record_query(session, confidence=0.6, db=db)
    assert abs(session.average_confidence - 0.6) < 1e-6


def test_record_query_running_average_multiple_questions(db, user_id):
    svc = StudySessionService()
    session = svc.get_or_create_active_session(user_id, db)
    svc.record_query(session, confidence=0.5, db=db)
    svc.record_query(session, confidence=1.0, db=db)
    # average of 0.5 and 1.0 = 0.75
    assert abs(session.average_confidence - 0.75) < 1e-6


def test_record_query_perfect_confidence(db, user_id):
    svc = StudySessionService()
    session = svc.get_or_create_active_session(user_id, db)
    svc.record_query(session, confidence=1.0, db=db)
    svc.record_query(session, confidence=1.0, db=db)
    assert abs(session.average_confidence - 1.0) < 1e-6


# ---------------------------------------------------------------------------
# record_flashcard_review
# ---------------------------------------------------------------------------


def test_record_flashcard_review_increments_count(db, user_id):
    svc = StudySessionService()
    session = svc.get_or_create_active_session(user_id, db)
    assert session.flashcards_reviewed == 0

    svc.record_flashcard_review(session, db)
    assert session.flashcards_reviewed == 1

    svc.record_flashcard_review(session, db)
    assert session.flashcards_reviewed == 2


# ---------------------------------------------------------------------------
# compute_stats
# ---------------------------------------------------------------------------


def test_compute_stats_returns_frozen_snapshot(db, user_id):
    svc = StudySessionService()
    session = svc.get_or_create_active_session(user_id, db)
    svc.record_query(session, confidence=0.9, db=db)
    svc.record_flashcard_review(session, db)

    stats = svc.compute_stats(session)
    assert isinstance(stats, SessionStats)
    assert stats.questions_asked == 1
    assert stats.flashcards_reviewed == 1
    assert abs(stats.average_confidence - 0.9) < 1e-6


def test_compute_stats_initial_session(db, user_id):
    svc = StudySessionService()
    session = svc.get_or_create_active_session(user_id, db)
    stats = svc.compute_stats(session)
    assert stats.questions_asked == 0
    assert stats.flashcards_reviewed == 0
    assert stats.average_confidence == 0.0


# ---------------------------------------------------------------------------
# Singleton
# ---------------------------------------------------------------------------


def test_get_study_session_service_returns_same_instance():
    s1 = get_study_session_service()
    s2 = get_study_session_service()
    assert s1 is s2


def test_singleton_is_study_session_service_instance():
    svc = get_study_session_service()
    assert isinstance(svc, StudySessionService)
