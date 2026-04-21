"""Integration tests for the Flashcard model against real Postgres.

Exercises the SM-2 column round-trip, due-queue query semantics, and FK
cascade behaviour against a live Postgres instance (not SQLite).
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest

# Skip the whole module gracefully if testcontainers is not installed.
pytest.importorskip("testcontainers")

from models.flashcard import Flashcard  # noqa: E402
from models.user import SubscriptionTier, User  # noqa: E402

pytestmark = pytest.mark.integration


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_user(db) -> User:
    user = User(
        user_id=uuid.uuid4(),
        clerk_user_id=f"user_test_{uuid.uuid4().hex[:12]}",
        email=f"{uuid.uuid4().hex[:8]}@example.com",
        subscription_tier=SubscriptionTier.FREE,
        storage_used=0,
        storage_limit=104857600,
        created_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _make_flashcard(db, user: User, *, next_review_time: datetime | None = None) -> Flashcard:
    card = Flashcard(
        user_id=user.user_id,
        question=f"Q-{uuid.uuid4().hex[:6]}",
        answer=f"A-{uuid.uuid4().hex[:6]}",
        easiness_factor=2.5,
        interval=1,
        repetitions=0,
        next_review_time=next_review_time or datetime.now(timezone.utc),
    )
    db.add(card)
    db.commit()
    db.refresh(card)
    return card


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_flashcard_insert_persists_when_user_fk_is_valid(pg_session):
    """A flashcard with a valid user FK should round-trip with SM-2 defaults."""
    user = _make_user(pg_session)
    card = _make_flashcard(pg_session, user)

    assert isinstance(card.card_id, uuid.UUID)
    assert card.user_id == user.user_id
    assert card.easiness_factor == 2.5
    assert card.interval == 1
    assert card.repetitions == 0
    assert card.next_review_time is not None


def test_flashcard_due_query_returns_card_when_next_review_time_is_past(pg_session):
    """Querying for due cards (next_review_time <= now) should return cards
    whose review time is in the past and exclude cards scheduled in the
    future.
    """
    user = _make_user(pg_session)
    now = datetime.now(timezone.utc)

    due_card = _make_flashcard(pg_session, user, next_review_time=now - timedelta(hours=1))
    future_card = _make_flashcard(pg_session, user, next_review_time=now + timedelta(days=7))

    due = (
        pg_session.query(Flashcard)
        .filter(
            Flashcard.user_id == user.user_id,
            Flashcard.next_review_time <= datetime.now(timezone.utc),
        )
        .all()
    )
    due_ids = {c.card_id for c in due}

    assert due_card.card_id in due_ids
    assert future_card.card_id not in due_ids


def test_flashcard_sm2_update_persists_easiness_and_repetitions_when_committed(pg_session):
    """Manually apply an SM-2-style update (bumping easiness_factor,
    repetitions, interval, and next_review_time) and verify the values
    persist across a session expire + reload.
    """
    user = _make_user(pg_session)
    card = _make_flashcard(pg_session, user)
    card_id = card.card_id

    # Simulate a "quality=5" SM-2 update: EF +0.1, repetitions +1, interval grows.
    new_ef = round(card.easiness_factor + 0.1, 4)
    new_reps = card.repetitions + 1
    new_interval = 6  # SM-2 jumps to 6 days after the second successful review
    new_next_review = datetime.now(timezone.utc) + timedelta(days=new_interval)

    card.easiness_factor = new_ef
    card.repetitions = new_reps
    card.interval = new_interval
    card.next_review_time = new_next_review
    card.last_reviewed_at = datetime.now(timezone.utc)
    pg_session.commit()

    pg_session.expire_all()
    reloaded = pg_session.query(Flashcard).filter(Flashcard.card_id == card_id).one()

    assert reloaded.easiness_factor == pytest.approx(new_ef)
    assert reloaded.repetitions == new_reps
    assert reloaded.interval == new_interval
    assert reloaded.last_reviewed_at is not None
    # next_review_time should be in the future now.
    assert reloaded.next_review_time > datetime.now(timezone.utc)


def test_flashcard_cascade_delete_removes_cards_when_user_deleted(pg_session):
    """Deleting the parent user should cascade via the FK ``ondelete=CASCADE``
    and remove all associated flashcards.
    """
    user = _make_user(pg_session)
    card_ids = [_make_flashcard(pg_session, user).card_id for _ in range(3)]

    # Sanity: all three cards exist.
    assert pg_session.query(Flashcard).filter(Flashcard.card_id.in_(card_ids)).count() == 3

    # Delete the parent user via the ORM so cascade="all, delete-orphan" fires.
    pg_session.delete(user)
    pg_session.commit()

    remaining = pg_session.query(Flashcard).filter(Flashcard.card_id.in_(card_ids)).count()
    assert remaining == 0
