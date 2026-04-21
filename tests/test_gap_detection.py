"""Tests for services/gap_detection.py — detect_gaps and get_struggle_ratio."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

# Use the shared engine/session from conftest (already imported via conftest.py).
# We can also re-use the db_session / test_user fixtures.


def _make_engine():
    import models  # noqa: F401
    from models.database import Base

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return engine


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _add_user(session):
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
    session.add(user)
    session.commit()
    return user


def _add_document(session, user_id):
    from models.document import Document, FileType, ProcessingStatus

    doc = Document(
        document_id=uuid.uuid4(),
        user_id=user_id,
        title="Test Document",
        file_type=FileType.TEXT,
        storage_uri="test/path.txt",
        file_size=100,
        processing_status=ProcessingStatus.COMPLETED,
        created_at=datetime.now(timezone.utc),
    )
    session.add(doc)
    session.commit()
    return doc


def _add_chunk(session, document_id, user_id):
    from models.chunk import Chunk

    chunk = Chunk(
        chunk_id=uuid.uuid4(),
        document_id=document_id,
        user_id=user_id,
        content="Some content",
        chunk_index=0,
        token_count=10,
        created_at=datetime.now(timezone.utc),
    )
    session.add(chunk)
    session.commit()
    return chunk


def _add_flashcard(session, user_id, chunk_id, easiness_factor=2.5, repetitions=1, question="Q?"):
    from models.flashcard import Flashcard

    card = Flashcard(
        card_id=uuid.uuid4(),
        user_id=user_id,
        question=question,
        answer="Answer",
        source_chunk_id=chunk_id,
        easiness_factor=easiness_factor,
        repetitions=repetitions,
        next_review_time=datetime.now(timezone.utc),
        created_at=datetime.now(timezone.utc),
    )
    session.add(card)
    session.commit()
    return card


# ---------------------------------------------------------------------------
# Tests — get_struggle_ratio
# ---------------------------------------------------------------------------


def test_get_struggle_ratio_no_cards(db_session, test_user):
    """Returns 0.0 when the user has no reviewed cards."""
    from services.gap_detection import get_struggle_ratio

    ratio = get_struggle_ratio(test_user.user_id, db_session)
    assert ratio == 0.0


def test_get_struggle_ratio_all_struggling(db_session, test_user):
    """Returns 1.0 when every reviewed card has a low easiness factor."""
    doc = _add_document(db_session, test_user.user_id)
    chunk = _add_chunk(db_session, doc.document_id, test_user.user_id)
    _add_flashcard(
        db_session, test_user.user_id, chunk.chunk_id, easiness_factor=1.5, repetitions=2
    )
    _add_flashcard(
        db_session, test_user.user_id, chunk.chunk_id, easiness_factor=1.8, repetitions=1
    )

    from services.gap_detection import get_struggle_ratio

    ratio = get_struggle_ratio(test_user.user_id, db_session)
    assert ratio == 1.0


def test_get_struggle_ratio_mixed(db_session, test_user):
    """Returns the correct fraction when some cards are fine and some are not."""
    doc = _add_document(db_session, test_user.user_id)
    chunk = _add_chunk(db_session, doc.document_id, test_user.user_id)
    # 2 struggling, 2 fine
    _add_flashcard(
        db_session, test_user.user_id, chunk.chunk_id, easiness_factor=1.5, repetitions=1
    )
    _add_flashcard(
        db_session, test_user.user_id, chunk.chunk_id, easiness_factor=1.9, repetitions=1
    )
    _add_flashcard(
        db_session, test_user.user_id, chunk.chunk_id, easiness_factor=2.6, repetitions=1
    )
    _add_flashcard(
        db_session, test_user.user_id, chunk.chunk_id, easiness_factor=3.0, repetitions=1
    )

    from services.gap_detection import get_struggle_ratio

    ratio = get_struggle_ratio(test_user.user_id, db_session)
    assert ratio == 0.5


def test_get_struggle_ratio_unreviewed_cards_excluded(db_session, test_user):
    """Cards with repetitions=0 are not counted (not yet reviewed)."""
    doc = _add_document(db_session, test_user.user_id)
    chunk = _add_chunk(db_session, doc.document_id, test_user.user_id)
    _add_flashcard(
        db_session, test_user.user_id, chunk.chunk_id, easiness_factor=1.0, repetitions=0
    )

    from services.gap_detection import get_struggle_ratio

    ratio = get_struggle_ratio(test_user.user_id, db_session)
    assert ratio == 0.0


# ---------------------------------------------------------------------------
# Tests — detect_gaps
# ---------------------------------------------------------------------------


def test_detect_gaps_empty_returns_zero_report(db_session, test_user):
    """Returns an empty GapReport when the user has no flashcards."""
    from services.gap_detection import detect_gaps

    report = detect_gaps(test_user.user_id, db_session)
    assert report.user_id == str(test_user.user_id)
    assert report.weak_topics == []
    assert report.total_cards_analyzed == 0
    assert report.struggling_card_count == 0


def test_detect_gaps_no_struggling_cards(db_session, test_user):
    """Returns a GapReport with no weak topics when all cards are doing well."""
    doc = _add_document(db_session, test_user.user_id)
    chunk = _add_chunk(db_session, doc.document_id, test_user.user_id)
    _add_flashcard(
        db_session, test_user.user_id, chunk.chunk_id, easiness_factor=3.0, repetitions=1
    )
    _add_flashcard(
        db_session, test_user.user_id, chunk.chunk_id, easiness_factor=2.8, repetitions=1
    )

    from services.gap_detection import detect_gaps

    report = detect_gaps(test_user.user_id, db_session)
    assert report.total_cards_analyzed == 2
    assert report.struggling_card_count == 0
    assert report.weak_topics == []


def test_detect_gaps_struggling_but_too_few_cards(db_session, test_user):
    """A document with only 1 struggling card (< _MIN_CARDS=2) is not reported."""
    doc = _add_document(db_session, test_user.user_id)
    chunk = _add_chunk(db_session, doc.document_id, test_user.user_id)
    _add_flashcard(
        db_session, test_user.user_id, chunk.chunk_id, easiness_factor=1.5, repetitions=1
    )

    from services.gap_detection import detect_gaps

    report = detect_gaps(test_user.user_id, db_session)
    # 1 card is struggling but _MIN_CARDS=2, so no weak topics
    assert report.struggling_card_count == 1
    assert report.weak_topics == []


def test_detect_gaps_finds_weak_topic(db_session, test_user):
    """Detects a weak topic when a document has >= 2 struggling cards."""
    doc = _add_document(db_session, test_user.user_id)
    chunk = _add_chunk(db_session, doc.document_id, test_user.user_id)
    _add_flashcard(
        db_session,
        test_user.user_id,
        chunk.chunk_id,
        easiness_factor=1.5,
        repetitions=2,
        question="What is X?",
    )
    _add_flashcard(
        db_session,
        test_user.user_id,
        chunk.chunk_id,
        easiness_factor=1.8,
        repetitions=1,
        question="What is Y?",
    )

    from services.gap_detection import detect_gaps

    report = detect_gaps(test_user.user_id, db_session)
    assert len(report.weak_topics) == 1
    topic = report.weak_topics[0]
    assert topic.document_title == "Test Document"
    assert topic.card_count == 2
    assert topic.avg_easiness_factor < 2.0
    assert len(topic.sample_questions) >= 1


def test_detect_gaps_respects_limit(db_session, test_user):
    """Limit parameter caps the number of weak topics returned."""
    for i in range(5):
        doc = _add_document(db_session, test_user.user_id)
        chunk = _add_chunk(db_session, doc.document_id, test_user.user_id)
        for _ in range(2):
            _add_flashcard(
                db_session,
                test_user.user_id,
                chunk.chunk_id,
                easiness_factor=1.5,
                repetitions=1,
            )

    from services.gap_detection import detect_gaps

    report = detect_gaps(test_user.user_id, db_session, limit=2)
    assert len(report.weak_topics) <= 2


def test_detect_gaps_unreviewed_cards_excluded(db_session, test_user):
    """Cards with repetitions=0 are not classified as struggling."""
    doc = _add_document(db_session, test_user.user_id)
    chunk = _add_chunk(db_session, doc.document_id, test_user.user_id)
    _add_flashcard(
        db_session,
        test_user.user_id,
        chunk.chunk_id,
        easiness_factor=1.0,
        repetitions=0,
    )
    _add_flashcard(
        db_session,
        test_user.user_id,
        chunk.chunk_id,
        easiness_factor=1.0,
        repetitions=0,
    )

    from services.gap_detection import detect_gaps

    report = detect_gaps(test_user.user_id, db_session)
    assert report.struggling_card_count == 0
    assert report.weak_topics == []
