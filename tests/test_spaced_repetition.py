"""
Unit tests for the SM-2 spaced repetition algorithm.

These are pure unit tests — no database, no network calls, no fixtures needed.
The SpacedRepetitionScheduler operates entirely on in-memory Flashcard objects.
"""

from datetime import datetime, timezone

import pytest

from models.flashcard import Flashcard
from services.spaced_repetition import ReviewQuality, SpacedRepetitionScheduler

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_card(
    easiness_factor: float = 2.5,
    interval: int = 1,
    repetitions: int = 0,
) -> Flashcard:
    """Return a Flashcard instance with custom SM-2 fields (no DB)."""
    import uuid

    card = Flashcard(
        user_id=uuid.uuid4(),
        question="Test question?",
        answer="Test answer.",
        easiness_factor=easiness_factor,
        interval=interval,
        repetitions=repetitions,
        next_review_time=datetime.now(timezone.utc),
    )
    return card


@pytest.fixture
def scheduler():
    return SpacedRepetitionScheduler()


# ---------------------------------------------------------------------------
# Easiness factor
# ---------------------------------------------------------------------------


def test_perfect_rating_increases_easiness_factor(scheduler):
    card = _make_card(easiness_factor=2.5, repetitions=2, interval=6)
    quality = ReviewQuality(rating=5, response_time=10)
    updated = scheduler.submit_review(card, quality)
    assert updated.easiness_factor > 2.5


def test_low_rating_decreases_easiness_factor(scheduler):
    card = _make_card(easiness_factor=2.5, repetitions=2, interval=6)
    quality = ReviewQuality(rating=1, response_time=10)
    updated = scheduler.submit_review(card, quality)
    # EF should decrease or be clipped at 1.3
    assert updated.easiness_factor <= 2.5


def test_easiness_factor_never_drops_below_1_3_when_rating_0(scheduler):
    card = _make_card(easiness_factor=1.3, repetitions=5, interval=10)
    quality = ReviewQuality(rating=0, response_time=10)
    updated = scheduler.submit_review(card, quality)
    assert updated.easiness_factor >= 1.3


def test_easiness_factor_never_drops_below_1_3_after_repeated_failures(scheduler):
    card = _make_card(easiness_factor=2.5, repetitions=0, interval=1)
    for _ in range(10):
        quality = ReviewQuality(rating=0, response_time=5)
        card = scheduler.submit_review(card, quality)
    assert card.easiness_factor >= 1.3


# ---------------------------------------------------------------------------
# Interval resets on failure
# ---------------------------------------------------------------------------


def test_rating_below_3_resets_interval_to_1(scheduler):
    card = _make_card(easiness_factor=2.5, repetitions=5, interval=30)
    quality = ReviewQuality(rating=2, response_time=10)
    updated = scheduler.submit_review(card, quality)
    assert updated.interval == 1


def test_rating_of_0_resets_interval_to_1(scheduler):
    card = _make_card(easiness_factor=2.5, repetitions=3, interval=15)
    quality = ReviewQuality(rating=0, response_time=5)
    updated = scheduler.submit_review(card, quality)
    assert updated.interval == 1


# ---------------------------------------------------------------------------
# Interval progression on success
# ---------------------------------------------------------------------------


def test_first_successful_review_sets_interval_to_1(scheduler):
    card = _make_card(repetitions=0, interval=1)
    quality = ReviewQuality(rating=4, response_time=10)
    updated = scheduler.submit_review(card, quality)
    assert updated.interval == 1
    assert updated.repetitions == 1


def test_second_successful_review_sets_interval_to_6(scheduler):
    card = _make_card(repetitions=1, interval=1)
    quality = ReviewQuality(rating=4, response_time=10)
    updated = scheduler.submit_review(card, quality)
    assert updated.interval == 6
    assert updated.repetitions == 2


def test_third_successful_review_multiplies_by_easiness_factor(scheduler):
    card = _make_card(easiness_factor=2.5, repetitions=2, interval=6)
    quality = ReviewQuality(rating=5, response_time=10)
    updated = scheduler.submit_review(card, quality)
    # interval should be roughly 6 * 2.5 = 15 (rounded)
    assert updated.interval >= 13
    assert updated.repetitions == 3


# ---------------------------------------------------------------------------
# Repetitions counter
# ---------------------------------------------------------------------------


def test_repetitions_increments_on_successful_review(scheduler):
    card = _make_card(repetitions=2, interval=6)
    quality = ReviewQuality(rating=3, response_time=5)
    updated = scheduler.submit_review(card, quality)
    assert updated.repetitions == 3


def test_repetitions_resets_to_0_on_failure(scheduler):
    card = _make_card(repetitions=5, interval=30)
    quality = ReviewQuality(rating=1, response_time=5)
    updated = scheduler.submit_review(card, quality)
    assert updated.repetitions == 0


# ---------------------------------------------------------------------------
# Minimum interval
# ---------------------------------------------------------------------------


def test_interval_never_drops_below_1(scheduler):
    card = _make_card(easiness_factor=1.3, repetitions=2, interval=1)
    quality = ReviewQuality(rating=3, response_time=100)  # slow response too
    updated = scheduler.submit_review(card, quality)
    assert updated.interval >= 1


# ---------------------------------------------------------------------------
# Response time penalty
# ---------------------------------------------------------------------------


def test_slow_response_reduces_interval(scheduler):
    card_fast = _make_card(repetitions=2, interval=6)
    card_slow = _make_card(repetitions=2, interval=6)

    fast_updated = scheduler.submit_review(card_fast, ReviewQuality(rating=4, response_time=5))
    slow_updated = scheduler.submit_review(card_slow, ReviewQuality(rating=4, response_time=100))

    # Slow response should produce an equal or smaller interval
    assert slow_updated.interval <= fast_updated.interval


# ---------------------------------------------------------------------------
# next_review_time
# ---------------------------------------------------------------------------


def test_next_review_time_is_in_future_after_successful_review(scheduler):
    before = datetime.now(timezone.utc)
    card = _make_card(repetitions=2, interval=6)
    quality = ReviewQuality(rating=4, response_time=5)
    updated = scheduler.submit_review(card, quality)
    assert updated.next_review_time > before


# ---------------------------------------------------------------------------
# Invalid rating
# ---------------------------------------------------------------------------


def test_invalid_rating_raises_value_error(scheduler):
    card = _make_card()
    with pytest.raises(ValueError):
        scheduler.calculate_next_interval(card, ReviewQuality(rating=6, response_time=5))
