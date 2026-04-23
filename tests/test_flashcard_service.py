"""
Unit tests for FlashcardService.

Uses the SQLite in-memory DB from conftest.  All SM-2 scheduling is handled
by the real SpacedRepetitionScheduler so we don't accidentally test a mock.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from models.flashcard import Flashcard
from services.flashcard_service import FlashcardService

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _service(db_session) -> FlashcardService:
    return FlashcardService(db=db_session)


# ---------------------------------------------------------------------------
# create_flashcard
# ---------------------------------------------------------------------------


def test_create_flashcard_sets_due_date_to_now(db_session, test_user):
    """New flashcards must be immediately due — not scheduled for tomorrow."""
    before = datetime.now(timezone.utc)
    svc = _service(db_session)
    card = svc.create_flashcard(
        user_id=test_user.user_id,
        question="What is the capital of France?",
        answer="Paris",
    )
    after = datetime.now(timezone.utc)

    # SQLite stores datetimes without timezone — strip tz for comparison
    nrt = card.next_review_time
    assert nrt >= before.replace(tzinfo=None)
    assert nrt <= after.replace(tzinfo=None)


def test_create_flashcard_sets_sm2_defaults(db_session, test_user):
    svc = _service(db_session)
    card = svc.create_flashcard(
        user_id=test_user.user_id,
        question="Q?",
        answer="A.",
    )
    assert card.easiness_factor == 2.5
    assert card.interval == 1
    assert card.repetitions == 0


def test_create_flashcard_persists_to_db(db_session, test_user):
    svc = _service(db_session)
    card = svc.create_flashcard(
        user_id=test_user.user_id,
        question="Persistent?",
        answer="Yes.",
    )
    fetched = db_session.query(Flashcard).filter(Flashcard.card_id == card.card_id).first()
    assert fetched is not None
    assert fetched.question == "Persistent?"


def test_create_flashcard_with_source_chunk_id(db_session, test_user):
    chunk_id = str(uuid.uuid4())
    svc = _service(db_session)
    card = svc.create_flashcard(
        user_id=test_user.user_id,
        question="Q?",
        answer="A.",
        source_chunk_id=chunk_id,
    )
    assert card.source_chunk_id == uuid.UUID(chunk_id)


# ---------------------------------------------------------------------------
# get_due_cards
# ---------------------------------------------------------------------------


def test_get_due_cards_returns_cards_due_now(db_session, test_user):
    svc = _service(db_session)
    # Create two cards that are due now
    for i in range(2):
        card = Flashcard(
            user_id=test_user.user_id,
            question=f"Q{i}",
            answer=f"A{i}",
            next_review_time=datetime.now(timezone.utc) - timedelta(seconds=1),
        )
        db_session.add(card)
    db_session.commit()

    due = svc.get_due_cards(user_id=test_user.user_id)
    assert len(due) >= 2


def test_get_due_cards_excludes_future_cards(db_session, test_user):
    svc = _service(db_session)
    future_card = Flashcard(
        user_id=test_user.user_id,
        question="Future Q",
        answer="Future A",
        next_review_time=datetime.now(timezone.utc) + timedelta(days=7),
    )
    db_session.add(future_card)
    db_session.commit()

    due = svc.get_due_cards(user_id=test_user.user_id)
    card_ids = [str(c.card_id) for c in due]
    assert str(future_card.card_id) not in card_ids


def test_get_due_cards_respects_user_isolation(db_session, test_user):
    """Cards belonging to another user must not be returned."""
    from models.user import SubscriptionTier, User

    other_user = User(
        email="other@example.com",
        subscription_tier=SubscriptionTier.FREE,
        storage_used=0,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(other_user)
    db_session.commit()

    other_card = Flashcard(
        user_id=other_user.user_id,
        question="Other Q",
        answer="Other A",
        next_review_time=datetime.now(timezone.utc) - timedelta(seconds=1),
    )
    db_session.add(other_card)
    db_session.commit()

    svc = _service(db_session)
    due = svc.get_due_cards(user_id=test_user.user_id)
    card_ids = [str(c.card_id) for c in due]
    assert str(other_card.card_id) not in card_ids


def test_get_due_cards_orders_by_next_review_time_ascending(db_session, test_user):
    svc = _service(db_session)
    for hours_ago in [3, 1, 2]:
        card = Flashcard(
            user_id=test_user.user_id,
            question=f"Q-{hours_ago}h",
            answer="A",
            next_review_time=datetime.now(timezone.utc) - timedelta(hours=hours_ago),
        )
        db_session.add(card)
    db_session.commit()

    due = svc.get_due_cards(user_id=test_user.user_id)
    times = [c.next_review_time for c in due]
    assert times == sorted(times)


# ---------------------------------------------------------------------------
# submit_review
# ---------------------------------------------------------------------------


def test_submit_review_updates_scheduling_fields(db_session, test_user):
    svc = _service(db_session)
    card = svc.create_flashcard(
        user_id=test_user.user_id,
        question="Q?",
        answer="A.",
    )

    updated = svc.submit_review(
        card_id=str(card.card_id),
        user_id=test_user.user_id,
        quality_rating=5,
        response_time=10,
    )
    assert updated.last_reviewed_at is not None
    # After a perfect rating (5), the next_review_time should be in the future
    assert updated.next_review_time > datetime.now(timezone.utc).replace(tzinfo=None)


def test_submit_review_raises_value_error_when_card_not_found(db_session, test_user):
    svc = _service(db_session)
    with pytest.raises(ValueError, match="not found"):
        svc.submit_review(
            card_id=str(uuid.uuid4()),
            user_id=test_user.user_id,
            quality_rating=4,
            response_time=10,
        )


def test_submit_review_raises_permission_error_for_wrong_user(db_session, test_user):
    from models.user import SubscriptionTier, User

    other_user = User(
        email="hacker@example.com",
        subscription_tier=SubscriptionTier.FREE,
        storage_used=0,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(other_user)
    db_session.commit()

    svc = _service(db_session)
    card = svc.create_flashcard(
        user_id=test_user.user_id,
        question="Q?",
        answer="A.",
    )

    with pytest.raises(PermissionError):
        svc.submit_review(
            card_id=str(card.card_id),
            user_id=other_user.user_id,
            quality_rating=5,
            response_time=5,
        )


def test_submit_review_raises_value_error_for_invalid_rating(db_session, test_user):
    svc = _service(db_session)
    card = svc.create_flashcard(
        user_id=test_user.user_id,
        question="Q?",
        answer="A.",
    )
    with pytest.raises(ValueError):
        svc.submit_review(
            card_id=str(card.card_id),
            user_id=test_user.user_id,
            quality_rating=9,
            response_time=5,
        )


# ---------------------------------------------------------------------------
# DB rollback exception paths (lines 101-103, 175-177, 195-197)
# ---------------------------------------------------------------------------


def test_create_flashcard_rolls_back_and_reraises_on_commit_error(db_session, test_user):
    """When db.commit() raises in create_flashcard, rollback is called and error re-raised."""
    from unittest.mock import patch

    svc = _service(db_session)
    with patch.object(db_session, "commit", side_effect=Exception("DB full")):
        with pytest.raises(Exception, match="DB full"):
            svc.create_flashcard(
                user_id=test_user.user_id,
                question="Test Q?",
                answer="Test A.",
            )


def test_create_flashcard_returns_existing_on_unique_index_race(db_session, test_user):
    """IntegrityError on the (user_id, lower(question)) unique index should be
    treated as a concurrent-creation race: rollback, re-read the winner, and
    return it. This preserves the caller contract that create_flashcard returns
    either the fresh row or the existing duplicate — never raises on a legitimate
    dedup race.
    """
    from unittest.mock import patch

    from sqlalchemy.exc import IntegrityError

    from models.flashcard import Flashcard

    svc = _service(db_session)

    # Simulate the "winning" row that another process persisted — build it as
    # a detached instance so the re-fetch path doesn't need live session state.
    winner = Flashcard(
        user_id=test_user.user_id,
        question="Race Q?",
        answer="Race A — winner.",
    )

    # Simulate the losing race: pre-check dedup misses (None), commit trips
    # the DB-level unique index, and the post-rollback re-fetch finds winner.
    with (
        patch.object(svc, "_find_duplicate", side_effect=[None, winner]),
        patch.object(
            db_session, "commit", side_effect=IntegrityError("stmt", {}, Exception("dup"))
        ),
    ):
        result = svc.create_flashcard(
            user_id=test_user.user_id,
            question="Race Q?",
            answer="Race A — loser.",
        )

    assert result is winner


def test_update_flashcard_rolls_back_and_reraises_on_commit_error(db_session, test_user):
    """When db.commit() raises in update_flashcard, rollback is called and error re-raised."""
    from unittest.mock import patch

    svc = _service(db_session)
    card = svc.create_flashcard(
        user_id=test_user.user_id,
        question="Q?",
        answer="A.",
    )
    card.question = "Updated Q?"

    with patch.object(db_session, "commit", side_effect=Exception("Write failure")):
        with pytest.raises(Exception, match="Write failure"):
            svc.update_flashcard(card)


def test_delete_flashcard_rolls_back_and_reraises_on_commit_error(db_session, test_user):
    """When db.commit() raises in delete_flashcard, rollback is called and error re-raised."""
    from unittest.mock import patch

    svc = _service(db_session)
    card = svc.create_flashcard(
        user_id=test_user.user_id,
        question="Delete Q?",
        answer="Delete A.",
    )

    with patch.object(db_session, "commit", side_effect=Exception("Delete failure")):
        with pytest.raises(Exception, match="Delete failure"):
            svc.delete_flashcard(str(card.card_id))
