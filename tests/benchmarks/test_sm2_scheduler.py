"""Benchmark the SM-2 scheduler update path.

``SpacedRepetitionScheduler.calculate_next_interval`` runs on every
flashcard review submission (POST /study/flashcards/review). It's
simple arithmetic but on the user-facing critical path, so any
regression is directly visible to end users.
"""

from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from services.spaced_repetition import (
    ReviewQuality,
    get_spaced_repetition_scheduler,
)


@pytest.fixture(scope="module")
def scheduler():
    return get_spaced_repetition_scheduler()


def _fake_card(easiness_factor: float = 2.5, interval: int = 6, repetitions: int = 3) -> MagicMock:
    card = MagicMock()
    card.easiness_factor = easiness_factor
    card.interval = interval
    card.repetitions = repetitions
    card.last_reviewed_at = datetime.now(timezone.utc)
    return card


def test_sm2_perfect_recall(benchmark, scheduler) -> None:
    """Quality=5 (perfect recall): interval grows, EF stable."""
    card = _fake_card()
    quality = ReviewQuality(rating=5, response_time=3)
    result = benchmark(scheduler.calculate_next_interval, card, quality)
    assert result.new_interval > 6
    assert result.new_easiness_factor >= 1.3


def test_sm2_blackout_resets(benchmark, scheduler) -> None:
    """Quality=0 (complete blackout): interval resets to 1."""
    card = _fake_card(repetitions=5, interval=30)
    quality = ReviewQuality(rating=0, response_time=20)
    result = benchmark(scheduler.calculate_next_interval, card, quality)
    assert result.new_repetitions == 0
    assert result.new_interval == 1


def test_sm2_hesitation_typical_case(benchmark, scheduler) -> None:
    """Quality=3 (correct but difficult): mid-range update — the most common case."""
    card = _fake_card(easiness_factor=2.3, interval=4, repetitions=2)
    quality = ReviewQuality(rating=3, response_time=8)
    result = benchmark(scheduler.calculate_next_interval, card, quality)
    assert result.new_interval >= 1
    assert result.new_easiness_factor >= 1.3
