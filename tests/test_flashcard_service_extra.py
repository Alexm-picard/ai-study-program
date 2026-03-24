"""
Additional tests for services/flashcard_service.py to push coverage above 80%.

Covers the branches where no db session is injected (FlashcardService(db=None))
so the service opens its own SessionLocal. We mock SessionLocal to return the
test session to keep operations in-memory.
"""

import uuid
from unittest.mock import patch


from services.flashcard_service import FlashcardService, get_flashcard_service


# ---------------------------------------------------------------------------
# get_flashcard (via injected session to cover that branch)
# ---------------------------------------------------------------------------


def test_get_flashcard_returns_card_when_found(db_session, test_user):
    svc = FlashcardService(db=db_session)
    card = svc.create_flashcard(
        user_id=test_user.user_id,
        question="Get me?",
        answer="Yes.",
    )
    fetched = svc.get_flashcard(str(card.card_id))
    assert fetched is not None
    assert fetched.question == "Get me?"


def test_get_flashcard_returns_none_for_nonexistent_card(db_session):
    svc = FlashcardService(db=db_session)
    result = svc.get_flashcard(str(uuid.uuid4()))
    assert result is None


# ---------------------------------------------------------------------------
# update_flashcard
# ---------------------------------------------------------------------------


def test_update_flashcard_persists_changes(db_session, test_user):
    svc = FlashcardService(db=db_session)
    card = svc.create_flashcard(
        user_id=test_user.user_id,
        question="Old Q?",
        answer="Old A.",
    )
    card.question = "New Q?"
    updated = svc.update_flashcard(card)
    assert updated.question == "New Q?"


# ---------------------------------------------------------------------------
# delete_flashcard
# ---------------------------------------------------------------------------


def test_delete_flashcard_removes_record(db_session, test_user):
    svc = FlashcardService(db=db_session)
    card = svc.create_flashcard(
        user_id=test_user.user_id,
        question="Delete me?",
        answer="Yes.",
    )
    card_id = str(card.card_id)
    svc.delete_flashcard(card_id)
    assert svc.get_flashcard(card_id) is None


def test_delete_flashcard_does_not_raise_for_nonexistent_card(db_session):
    svc = FlashcardService(db=db_session)
    svc.delete_flashcard(str(uuid.uuid4()))  # Should not raise


# ---------------------------------------------------------------------------
# FlashcardService without injected session (db=None path)
# _get_db opens SessionLocal() and _close_db closes it
# ---------------------------------------------------------------------------


def test_get_db_opens_new_session_when_none_injected(db_session):
    """When db=None, _get_db returns a new SessionLocal() session."""
    svc = FlashcardService(db=None)
    with patch("services.flashcard_service.SessionLocal", return_value=db_session):
        session = svc._get_db()
    assert session is db_session


def test_close_db_closes_when_no_injected_session(db_session):
    """_close_db calls db.close() when the service opened the session itself."""
    svc = FlashcardService(db=None)
    mock_db = db_session
    closed = []

    original_close = mock_db.close

    def _track_close():
        closed.append(True)
        # Don't actually close the test session

    mock_db.close = _track_close

    try:
        svc._close_db(mock_db)
        assert len(closed) == 1
    finally:
        mock_db.close = original_close


def test_close_db_does_not_close_when_injected_session(db_session):
    """_close_db is a no-op when the session was injected by the caller."""
    svc = FlashcardService(db=db_session)
    closed = []

    original_close = db_session.close

    def _track_close():
        closed.append(True)

    db_session.close = _track_close

    try:
        svc._close_db(db_session)
        assert len(closed) == 0
    finally:
        db_session.close = original_close


def test_create_flashcard_via_session_local(db_session, test_user):
    """create_flashcard should work even when no session is injected."""
    svc = FlashcardService(db=None)
    with patch("services.flashcard_service.SessionLocal", return_value=db_session):
        # prevent the service from closing the test session
        with patch.object(svc, "_close_db"):
            card = svc.create_flashcard(
                user_id=test_user.user_id,
                question="Standalone Q?",
                answer="Standalone A.",
            )
    assert card.card_id is not None


# ---------------------------------------------------------------------------
# submit_review — additional coverage for string user_id comparison
# ---------------------------------------------------------------------------


def test_submit_review_accepts_string_user_id(db_session, test_user):
    """user_id as string should be normalised to UUID before comparison."""
    svc = FlashcardService(db=db_session)
    card = svc.create_flashcard(
        user_id=test_user.user_id,
        question="String user Q?",
        answer="A.",
    )
    updated = svc.submit_review(
        card_id=str(card.card_id),
        user_id=str(test_user.user_id),  # pass as string
        quality_rating=4,
        response_time=5,
    )
    assert updated.last_reviewed_at is not None


# ---------------------------------------------------------------------------
# get_flashcard_service factory
# ---------------------------------------------------------------------------


def test_get_flashcard_service_with_session(db_session):
    svc = get_flashcard_service(db=db_session)
    assert isinstance(svc, FlashcardService)
    assert svc._db is db_session


def test_get_flashcard_service_without_session():
    svc = get_flashcard_service()
    assert isinstance(svc, FlashcardService)
    assert svc._db is None
