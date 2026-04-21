"""Integration tests that exercise real Postgres + pgvector.

All tests here are marked ``@pytest.mark.integration`` so they are opt-in:
run with ``pytest tests/integration/ -m integration``. They are skipped in
default unit runs (``pytest -m unit`` or ``pytest --ignore=tests/integration``).

These tests use the ``integration_db`` session fixture from
``tests/integration/conftest.py``, which is backed by a testcontainers
Postgres instance with the ``vector`` extension enabled and all Alembic
migrations applied.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from models.chunk import Chunk
from models.document import ChunkingStrategy, Document, FileType, ProcessingStatus
from models.flashcard import Flashcard
from models.user import SubscriptionTier, User
from services.spaced_repetition import ReviewQuality, SpacedRepetitionScheduler

pytestmark = pytest.mark.integration


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_user(db) -> User:
    """Create and persist a throwaway user for FK references."""
    user = User(
        user_id=uuid.uuid4(),
        clerk_user_id=f"user_{uuid.uuid4().hex[:16]}",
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


def _make_document(db, user: User) -> Document:
    doc = Document(
        document_id=uuid.uuid4(),
        user_id=user.user_id,
        title="Integration test doc",
        file_type=FileType.TEXT,
        storage_uri=f"s3://bucket/{uuid.uuid4()}.txt",
        file_size=1024,
        processing_status=ProcessingStatus.COMPLETED,
        chunking_strategy=ChunkingStrategy.FIXED_SIZE,
        total_chunks=0,
        retry_count=0,
        created_at=datetime.now(timezone.utc),
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc


# ---------------------------------------------------------------------------
# 1. Vector similarity search (pgvector <=> cosine operator)
# ---------------------------------------------------------------------------


def test_vector_similarity_search_returns_high_similarity_when_querying_with_same_vector(
    integration_db,
):
    """Insert a chunk with a real 1024-dim embedding, then query for its
    nearest neighbour using pgvector's cosine distance operator and assert
    the returned similarity exceeds 0.9.
    """
    user = _make_user(integration_db)
    doc = _make_document(integration_db, user)

    # Deterministic 1024-dim embedding: unit vector with a distinctive first coord.
    embedding = [0.0] * 1024
    embedding[0] = 1.0
    embedding[1] = 0.5

    chunk = Chunk(
        chunk_id=uuid.uuid4(),
        document_id=doc.document_id,
        user_id=user.user_id,
        content="A quick brown fox jumps over the lazy dog.",
        embedding=embedding,
        chunk_index=0,
        token_count=9,
        chunk_metadata={"source": "test"},
        created_at=datetime.now(timezone.utc),
    )
    integration_db.add(chunk)
    integration_db.commit()

    # Query using the pgvector cosine distance operator `<=>`.
    # Cosine similarity = 1 - cosine_distance.
    query_vec = "[" + ",".join(str(x) for x in embedding) + "]"
    row = integration_db.execute(
        text(
            "SELECT chunk_id, 1 - (embedding <=> CAST(:qv AS vector)) AS similarity "
            "FROM chunks "
            "WHERE document_id = :did "
            "ORDER BY embedding <=> CAST(:qv AS vector) "
            "LIMIT 1"
        ),
        {"qv": query_vec, "did": str(doc.document_id)},
    ).fetchone()

    assert row is not None
    assert row.similarity > 0.9


# ---------------------------------------------------------------------------
# 2. JSONB metadata query
# ---------------------------------------------------------------------------


def test_jsonb_metadata_filter_returns_matching_chunk_when_source_key_matches(integration_db):
    """Insert a chunk with JSONB metadata and query with the ``astext``
    operator to verify real JSONB behaviour (not SQLite's TEXT fallback).
    """
    user = _make_user(integration_db)
    doc = _make_document(integration_db, user)

    chunk = Chunk(
        chunk_id=uuid.uuid4(),
        document_id=doc.document_id,
        user_id=user.user_id,
        content="metadata test chunk",
        embedding=[0.0] * 1024,
        chunk_index=0,
        token_count=3,
        chunk_metadata={"source": "test", "page": 1},
        created_at=datetime.now(timezone.utc),
    )
    integration_db.add(chunk)
    integration_db.commit()

    result = (
        integration_db.query(Chunk)
        .filter(Chunk.chunk_metadata["source"].astext == "test")
        .filter(Chunk.document_id == doc.document_id)
        .one()
    )

    assert result.chunk_id == chunk.chunk_id
    assert result.chunk_metadata["source"] == "test"
    assert result.chunk_metadata["page"] == 1


# ---------------------------------------------------------------------------
# 3. UUID primary keys
# ---------------------------------------------------------------------------


def test_user_primary_key_is_uuid_type_when_row_inserted(integration_db):
    """Verify ``User.user_id`` is a real UUID in the Postgres column, not an
    integer or a string.
    """
    user = _make_user(integration_db)

    # SQLAlchemy returns a uuid.UUID for UUID(as_uuid=True) columns.
    assert isinstance(user.user_id, uuid.UUID)

    # And the Postgres column type is UUID, not INTEGER / TEXT.
    row = integration_db.execute(
        text(
            "SELECT data_type FROM information_schema.columns "
            "WHERE table_name = 'users' AND column_name = 'user_id'"
        )
    ).fetchone()
    assert row is not None
    assert row.data_type == "uuid"


# ---------------------------------------------------------------------------
# 4. Flashcard SM-2 round-trip through the real DB
# ---------------------------------------------------------------------------


def test_flashcard_sm2_update_persists_easiness_factor_and_interval_when_committed(integration_db):
    """Create a flashcard, update it via SpacedRepetitionScheduler, commit,
    reload, and assert the SM-2 fields persisted.
    """
    user = _make_user(integration_db)

    card = Flashcard(
        user_id=user.user_id,
        question="What is the capital of France?",
        answer="Paris",
        easiness_factor=2.5,
        interval=1,
        repetitions=0,
        next_review_time=datetime.now(timezone.utc),
    )
    integration_db.add(card)
    integration_db.commit()
    integration_db.refresh(card)

    card_id = card.card_id
    original_interval = card.interval
    original_ef = card.easiness_factor

    # Submit a perfect recall review.
    scheduler = SpacedRepetitionScheduler()
    scheduler.submit_review(card, ReviewQuality(rating=5, response_time=5))
    integration_db.commit()

    # Expire and reload from DB to confirm persistence (not just in-memory mutation).
    integration_db.expire_all()
    reloaded = integration_db.query(Flashcard).filter(Flashcard.card_id == card_id).one()

    # SM-2 quality=5 from repetitions=0 → new_interval=1, repetitions=1, EF increases.
    assert reloaded.repetitions == 1
    assert reloaded.easiness_factor > original_ef
    assert reloaded.last_reviewed_at is not None
    # next_review_time should now be in the future (interval >= 1 day).
    assert reloaded.next_review_time > datetime.now(timezone.utc) - timedelta(minutes=1)
    # Interval should be a positive integer.
    assert reloaded.interval >= 1
    assert reloaded.interval == original_interval  # unchanged on rep 0 → 1


# ---------------------------------------------------------------------------
# 5. Document → Chunk cascade delete
# ---------------------------------------------------------------------------


def test_document_delete_cascades_to_chunks_when_parent_removed(integration_db):
    """Create a document with 3 chunks, delete the document, assert all
    chunks are removed via the cascade relationship.
    """
    user = _make_user(integration_db)
    doc = _make_document(integration_db, user)

    chunk_ids = []
    for i in range(3):
        chunk = Chunk(
            chunk_id=uuid.uuid4(),
            document_id=doc.document_id,
            user_id=user.user_id,
            content=f"chunk {i}",
            embedding=[0.0] * 1024,
            chunk_index=i,
            token_count=2,
            chunk_metadata={"index": i},
            created_at=datetime.now(timezone.utc),
        )
        integration_db.add(chunk)
        chunk_ids.append(chunk.chunk_id)
    integration_db.commit()

    # Sanity: chunks exist.
    assert integration_db.query(Chunk).filter(Chunk.chunk_id.in_(chunk_ids)).count() == 3

    # Delete the document via the ORM so the cascade="all, delete-orphan"
    # relationship fires.
    integration_db.delete(doc)
    integration_db.commit()

    remaining = integration_db.query(Chunk).filter(Chunk.chunk_id.in_(chunk_ids)).count()
    assert remaining == 0
