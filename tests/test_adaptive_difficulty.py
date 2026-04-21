"""Tests for services/adaptive_difficulty.py — compute_difficulty_level and difficulty_hint."""

import uuid
from datetime import datetime, timezone

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _add_user(db_session):
    from models.user import SubscriptionTier, User

    user = User(
        user_id=uuid.uuid4(),
        clerk_user_id=f"clerk_{uuid.uuid4().hex[:8]}",
        email=f"{uuid.uuid4().hex[:6]}@test.com",
        subscription_tier=SubscriptionTier.FREE,
        storage_used=0,
        storage_limit=1024 * 1024,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(user)
    db_session.commit()
    return user


def _add_flashcard(db_session, user_id, easiness_factor=2.5, repetitions=1):
    from models.flashcard import Flashcard

    card = Flashcard(
        card_id=uuid.uuid4(),
        user_id=user_id,
        question="Q?",
        answer="A.",
        easiness_factor=easiness_factor,
        repetitions=repetitions,
        next_review_time=datetime.now(timezone.utc),
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(card)
    db_session.commit()
    return card


# ---------------------------------------------------------------------------
# compute_difficulty_level
# ---------------------------------------------------------------------------


def test_compute_difficulty_level_no_cards_returns_intermediate(db_session, test_user):
    """No reviewed cards → INTERMEDIATE (default for new users)."""
    from services.adaptive_difficulty import DifficultyLevel, compute_difficulty_level

    level = compute_difficulty_level(test_user.user_id, db_session)
    assert level == DifficultyLevel.INTERMEDIATE


def test_compute_difficulty_level_too_few_cards_returns_intermediate(db_session, test_user):
    """Fewer than _MIN_REVIEWED=5 reviewed cards → INTERMEDIATE regardless of EF."""
    for _ in range(3):
        _add_flashcard(db_session, test_user.user_id, easiness_factor=3.0, repetitions=1)

    from services.adaptive_difficulty import DifficultyLevel, compute_difficulty_level

    level = compute_difficulty_level(test_user.user_id, db_session)
    assert level == DifficultyLevel.INTERMEDIATE


def test_compute_difficulty_level_advanced(db_session, test_user):
    """avg EF >= 2.5 with enough reviewed cards → ADVANCED."""
    for _ in range(6):
        _add_flashcard(db_session, test_user.user_id, easiness_factor=3.0, repetitions=2)

    from services.adaptive_difficulty import DifficultyLevel, compute_difficulty_level

    level = compute_difficulty_level(test_user.user_id, db_session)
    assert level == DifficultyLevel.ADVANCED


def test_compute_difficulty_level_intermediate(db_session, test_user):
    """avg EF between 2.0 and 2.5 with enough cards → INTERMEDIATE."""
    for _ in range(6):
        _add_flashcard(db_session, test_user.user_id, easiness_factor=2.2, repetitions=1)

    from services.adaptive_difficulty import DifficultyLevel, compute_difficulty_level

    level = compute_difficulty_level(test_user.user_id, db_session)
    assert level == DifficultyLevel.INTERMEDIATE


def test_compute_difficulty_level_beginner(db_session, test_user):
    """avg EF < 2.0 with enough cards → BEGINNER."""
    for _ in range(6):
        _add_flashcard(db_session, test_user.user_id, easiness_factor=1.5, repetitions=1)

    from services.adaptive_difficulty import DifficultyLevel, compute_difficulty_level

    level = compute_difficulty_level(test_user.user_id, db_session)
    assert level == DifficultyLevel.BEGINNER


def test_compute_difficulty_level_excludes_unreviewed(db_session, test_user):
    """Cards with repetitions=0 (unreviewed) are excluded from the EF average."""
    # Add 10 unreviewed cards with a very high EF — should not push to ADVANCED
    for _ in range(10):
        _add_flashcard(db_session, test_user.user_id, easiness_factor=5.0, repetitions=0)
    # Add 6 reviewed cards with a low EF
    for _ in range(6):
        _add_flashcard(db_session, test_user.user_id, easiness_factor=1.5, repetitions=1)

    from services.adaptive_difficulty import DifficultyLevel, compute_difficulty_level

    level = compute_difficulty_level(test_user.user_id, db_session)
    assert level == DifficultyLevel.BEGINNER


# ---------------------------------------------------------------------------
# difficulty_hint
# ---------------------------------------------------------------------------


def test_difficulty_hint_beginner():
    from services.adaptive_difficulty import DifficultyLevel, difficulty_hint

    hint = difficulty_hint(DifficultyLevel.BEGINNER)
    assert "beginner" in hint.lower()
    assert isinstance(hint, str)
    assert len(hint) > 0


def test_difficulty_hint_intermediate():
    from services.adaptive_difficulty import DifficultyLevel, difficulty_hint

    hint = difficulty_hint(DifficultyLevel.INTERMEDIATE)
    assert "intermediate" in hint.lower() or "foundational" in hint.lower()
    assert isinstance(hint, str)


def test_difficulty_hint_advanced():
    from services.adaptive_difficulty import DifficultyLevel, difficulty_hint

    hint = difficulty_hint(DifficultyLevel.ADVANCED)
    assert "advanced" in hint.lower()
    assert isinstance(hint, str)


def test_difficulty_hint_all_levels_distinct():
    """All three hints are different strings."""
    from services.adaptive_difficulty import DifficultyLevel, difficulty_hint

    hints = {difficulty_hint(lvl) for lvl in DifficultyLevel}
    assert len(hints) == 3


# ---------------------------------------------------------------------------
# estimate_content_difficulty (embedding connectivity)
# ---------------------------------------------------------------------------


def test_content_difficulty_returns_zero_with_no_neighbors():
    from services.spaced_repetition import estimate_content_difficulty

    assert estimate_content_difficulty([1.0, 0.0, 0.0], []) == 0.0


def test_content_difficulty_positive_for_high_similarity():
    from services.spaced_repetition import estimate_content_difficulty

    emb = [1.0, 0.0, 0.0]
    neighbors = [[0.99, 0.01, 0.0], [0.98, 0.02, 0.0], [0.97, 0.03, 0.0]]
    adj = estimate_content_difficulty(emb, neighbors)
    assert adj > 0.0


def test_content_difficulty_negative_for_low_similarity():
    from services.spaced_repetition import estimate_content_difficulty

    emb = [1.0, 0.0, 0.0]
    neighbors = [[0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [-1.0, 0.0, 0.0]]
    adj = estimate_content_difficulty(emb, neighbors)
    assert adj < 0.0


def test_content_difficulty_clamped():
    from services.spaced_repetition import estimate_content_difficulty

    emb = [1.0] * 50
    high_sim = [emb[:] for _ in range(10)]
    low_sim = [[0.0] * 50 for _ in range(10)]
    assert -0.3 <= estimate_content_difficulty(emb, high_sim) <= 0.3
    assert -0.3 <= estimate_content_difficulty(emb, low_sim) <= 0.3
