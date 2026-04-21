"""
Unit tests for SQLAlchemy models.

Tests verify default field values, required fields, and model construction.
No network calls or real database required — uses SQLite in-memory session
provided by the conftest `db_session` fixture.
"""

from datetime import datetime, timezone

from models.document import Document, FileType, ProcessingStatus
from models.flashcard import Flashcard
from models.user import SubscriptionTier, User
from models.user_preferences import UserPreferences

# ---------------------------------------------------------------------------
# User model
# ---------------------------------------------------------------------------


def test_user_model_creation_sets_required_fields(db_session):
    user = User(
        email="alice@example.com",
        subscription_tier=SubscriptionTier.FREE,
        storage_used=0,
        storage_limit=104857600,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    assert user.user_id is not None
    assert user.email == "alice@example.com"
    assert user.subscription_tier == SubscriptionTier.FREE
    assert user.storage_used == 0
    assert user.deleted_at is None


def test_user_model_default_storage_limit(db_session):
    user = User(
        email="bob@example.com",
        subscription_tier=SubscriptionTier.FREE,
        storage_used=0,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    # Default is 100 MB
    assert user.storage_limit == 104857600


def test_user_model_clerk_user_id_stored_correctly(db_session):
    clerk_id = "user_2abc123def456"
    user = User(
        clerk_user_id=clerk_id,
        email="carol@example.com",
        subscription_tier=SubscriptionTier.PREMIUM,
        storage_used=0,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    assert user.clerk_user_id == clerk_id


def test_user_model_subscription_tier_values():
    assert SubscriptionTier.FREE.value == "FREE"
    assert SubscriptionTier.PREMIUM.value == "PREMIUM"
    assert SubscriptionTier.ENTERPRISE.value == "ENTERPRISE"


# ---------------------------------------------------------------------------
# UserPreferences model
# ---------------------------------------------------------------------------


def test_user_preferences_default_values(db_session, test_user):
    prefs = UserPreferences(user_id=test_user.user_id)
    db_session.add(prefs)
    db_session.commit()
    db_session.refresh(prefs)

    assert prefs.daily_flashcards_goal == 20
    assert prefs.daily_study_minutes_goal == 30
    assert prefs.daily_documents_goal == 1
    assert prefs.notifications_enabled is True
    assert prefs.pref_id is not None


def test_user_preferences_custom_values(db_session, test_user):
    prefs = UserPreferences(
        user_id=test_user.user_id,
        daily_flashcards_goal=50,
        daily_study_minutes_goal=60,
        daily_documents_goal=3,
        notifications_enabled=False,
    )
    db_session.add(prefs)
    db_session.commit()
    db_session.refresh(prefs)

    assert prefs.daily_flashcards_goal == 50
    assert prefs.daily_study_minutes_goal == 60
    assert prefs.daily_documents_goal == 3
    assert prefs.notifications_enabled is False


# ---------------------------------------------------------------------------
# Document model
# ---------------------------------------------------------------------------


def test_document_model_creation_sets_defaults(db_session, test_user):
    doc = Document(
        user_id=test_user.user_id,
        title="Lecture Notes",
        file_type=FileType.PDF,
        storage_uri="supabase://documents/path/file.pdf",
        file_size=1024,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(doc)
    db_session.commit()
    db_session.refresh(doc)

    assert doc.document_id is not None
    assert doc.processing_status == ProcessingStatus.PENDING
    assert doc.total_chunks == 0
    assert doc.retry_count == 0
    assert doc.deleted_at is None
    assert doc.error_message is None


def test_document_file_type_enum_values():
    assert FileType.PDF.value == "PDF"
    assert FileType.TEXT.value == "TEXT"
    assert FileType.DOCX.value == "DOCX"
    assert FileType.IMAGE.value == "IMAGE"
    assert FileType.AUDIO.value == "AUDIO"


def test_document_processing_status_enum_values():
    assert ProcessingStatus.PENDING.value == "PENDING"
    assert ProcessingStatus.PROCESSING.value == "PROCESSING"
    assert ProcessingStatus.COMPLETED.value == "COMPLETED"
    assert ProcessingStatus.FAILED.value == "FAILED"


# ---------------------------------------------------------------------------
# Flashcard model
# ---------------------------------------------------------------------------


def test_flashcard_model_sm2_defaults(db_session, test_user):
    card = Flashcard(
        user_id=test_user.user_id,
        question="What is photosynthesis?",
        answer="The process by which plants make food from sunlight.",
    )
    db_session.add(card)
    db_session.commit()
    db_session.refresh(card)

    assert card.card_id is not None
    assert card.easiness_factor == 2.5
    assert card.interval == 1
    assert card.repetitions == 0
    assert card.next_review_time is not None
    assert card.last_reviewed_at is None


def test_flashcard_model_next_review_time_is_immediate(db_session, test_user):
    """New flashcards are due immediately (not +1 day)."""
    before = datetime.now(timezone.utc)
    card = Flashcard(
        user_id=test_user.user_id,
        question="Q?",
        answer="A.",
    )
    after = datetime.now(timezone.utc)

    # next_review_time should be at or before 'after' (i.e. now, not tomorrow)
    assert card.next_review_time >= before
    assert card.next_review_time <= after


def test_flashcard_model_accepts_uuid_user_id(db_session, test_user):
    """Flashcard.user_id accepts a UUID object and normalises it."""
    card = Flashcard(
        user_id=test_user.user_id,
        question="Test Q",
        answer="Test A",
    )
    assert card.user_id == test_user.user_id
