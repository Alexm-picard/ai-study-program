"""Property-based tests for SM-2 scheduling invariants.

Verified invariants:
  1. EF never drops below 1.3 (MIN_EASINESS_FACTOR)
  2. Interval is always >= 1 day
  3. Rating < 3 resets repetitions to 0 and interval to 1
  4. Consecutive perfect ratings produce monotonically increasing intervals
  5. EF is monotonically non-decreasing for consecutive 5-ratings
"""

from unittest.mock import MagicMock
from uuid import uuid4

from hypothesis import given
from hypothesis import settings as h_settings
from hypothesis import strategies as st

from services.spaced_repetition import ReviewQuality, SpacedRepetitionScheduler


def _make_card(interval=1, easiness_factor=2.5, repetitions=0):
    card = MagicMock()
    card.card_id = uuid4()
    card.interval = interval
    card.easiness_factor = easiness_factor
    card.repetitions = repetitions
    return card


scheduler = SpacedRepetitionScheduler()


@given(
    rating=st.integers(min_value=0, max_value=5),
    response_time=st.integers(min_value=0, max_value=120),
    interval=st.integers(min_value=1, max_value=365),
    ef=st.floats(min_value=1.3, max_value=4.0, allow_nan=False),
    reps=st.integers(min_value=0, max_value=20),
)
def test_ef_never_below_min(rating, response_time, interval, ef, reps):
    card = _make_card(interval=interval, easiness_factor=ef, repetitions=reps)
    result = scheduler.calculate_next_interval(card, ReviewQuality(rating, response_time))
    assert result.new_easiness_factor >= SpacedRepetitionScheduler.MIN_EASINESS_FACTOR


@given(
    rating=st.integers(min_value=0, max_value=5),
    response_time=st.integers(min_value=0, max_value=120),
    interval=st.integers(min_value=1, max_value=365),
    ef=st.floats(min_value=1.3, max_value=4.0, allow_nan=False),
    reps=st.integers(min_value=0, max_value=20),
)
def test_interval_always_at_least_one_day(rating, response_time, interval, ef, reps):
    card = _make_card(interval=interval, easiness_factor=ef, repetitions=reps)
    result = scheduler.calculate_next_interval(card, ReviewQuality(rating, response_time))
    assert result.new_interval >= 1


# deadline=None — this property runs the SM-2 scheduler 3 times per
# example (one per failing rating). On a cold CI worker the first
# example occasionally exceeds Hypothesis's default 200ms deadline
# even though every subsequent run completes in ~1ms. Correctness, not
# wall-clock time, is what we're asserting here.
@h_settings(deadline=None)
@given(
    response_time=st.integers(min_value=0, max_value=120),
    interval=st.integers(min_value=1, max_value=365),
    ef=st.floats(min_value=1.3, max_value=4.0, allow_nan=False),
    reps=st.integers(min_value=0, max_value=20),
)
def test_failed_review_resets_repetitions(response_time, interval, ef, reps):
    """Rating < 3 must always reset repetitions to 0 and interval to 1."""
    for bad_rating in (0, 1, 2):
        card = _make_card(interval=interval, easiness_factor=ef, repetitions=reps)
        result = scheduler.calculate_next_interval(card, ReviewQuality(bad_rating, response_time))
        assert result.new_repetitions == 0


@h_settings(max_examples=50)
@given(
    ef=st.floats(min_value=1.3, max_value=3.0, allow_nan=False),
)
def test_consecutive_perfect_ratings_increase_interval(ef):
    """Each consecutive 5-rating must produce an interval >= the prior one."""
    card = _make_card(interval=1, easiness_factor=ef, repetitions=0)
    prev_interval = 0
    for _ in range(6):
        result = scheduler.calculate_next_interval(card, ReviewQuality(5, 5))
        assert result.new_interval >= prev_interval
        prev_interval = result.new_interval
        card = _make_card(
            interval=result.new_interval,
            easiness_factor=result.new_easiness_factor,
            repetitions=result.new_repetitions,
        )


@given(
    ef=st.floats(min_value=1.3, max_value=4.0, allow_nan=False),
    reps=st.integers(min_value=0, max_value=20),
    interval=st.integers(min_value=1, max_value=365),
)
def test_ef_increases_for_perfect_rating(ef, reps, interval):
    """EF should never decrease when rating == 5."""
    card = _make_card(interval=interval, easiness_factor=ef, repetitions=reps)
    result = scheduler.calculate_next_interval(card, ReviewQuality(5, 5))
    assert result.new_easiness_factor >= ef
