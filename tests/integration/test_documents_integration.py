"""Integration tests for the Document model against real Postgres/pgvector.

These tests use the ``pg_session`` fixture from ``tests/integration/conftest.py``
which is backed by a testcontainers Postgres instance with pgvector + full
Alembic migrations applied. They verify that real SQLAlchemy + Postgres
behaviour (UUID PKs, enum types, JSONB columns, soft delete semantics)
matches what the app expects — behaviour that the SQLite unit-test path
monkey-patches and therefore cannot catch.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest

# Skip the whole module gracefully if testcontainers is not installed.
pytest.importorskip("testcontainers")

from models.document import ChunkingStrategy, Document, FileType, ProcessingStatus  # noqa: E402
from models.user import SubscriptionTier, User  # noqa: E402

pytestmark = pytest.mark.integration


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_user(db, *, email: str | None = None) -> User:
    """Create and persist a throwaway user for FK references."""
    user = User(
        user_id=uuid.uuid4(),
        clerk_user_id=f"user_test_{uuid.uuid4().hex[:12]}",
        email=email or f"{uuid.uuid4().hex[:8]}@example.com",
        subscription_tier=SubscriptionTier.FREE,
        storage_used=0,
        storage_limit=104857600,
        created_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_document_insert_persists_when_user_fk_is_valid(pg_session):
    """A document with a valid user FK should round-trip through Postgres
    with all fields intact.
    """
    user = _make_user(pg_session)
    doc = Document(
        document_id=uuid.uuid4(),
        user_id=user.user_id,
        title="Integration Doc",
        file_type=FileType.PDF,
        storage_uri="s3://bucket/integration.pdf",
        file_size=2048,
        processing_status=ProcessingStatus.PENDING,
        chunking_strategy=ChunkingStrategy.FIXED_SIZE,
        total_chunks=0,
        retry_count=0,
        created_at=datetime.now(timezone.utc),
    )
    pg_session.add(doc)
    pg_session.commit()
    pg_session.refresh(doc)

    assert doc.document_id is not None
    assert isinstance(doc.document_id, uuid.UUID)
    assert doc.user_id == user.user_id
    assert doc.processing_status == ProcessingStatus.PENDING
    assert doc.file_type == FileType.PDF
    assert doc.preview_status == "pending"


def test_document_query_returns_row_when_filtered_by_user_id(pg_session):
    """Querying documents by user_id should return only that user's docs."""
    user_a = _make_user(pg_session)
    user_b = _make_user(pg_session)

    doc_a = Document(
        document_id=uuid.uuid4(),
        user_id=user_a.user_id,
        title="Owned by A",
        file_type=FileType.TEXT,
        storage_uri="s3://bucket/a.txt",
        file_size=100,
        processing_status=ProcessingStatus.COMPLETED,
        chunking_strategy=ChunkingStrategy.SEMANTIC_PARAGRAPH,
        total_chunks=3,
        retry_count=0,
        created_at=datetime.now(timezone.utc),
    )
    doc_b = Document(
        document_id=uuid.uuid4(),
        user_id=user_b.user_id,
        title="Owned by B",
        file_type=FileType.TEXT,
        storage_uri="s3://bucket/b.txt",
        file_size=200,
        processing_status=ProcessingStatus.COMPLETED,
        chunking_strategy=ChunkingStrategy.SEMANTIC_PARAGRAPH,
        total_chunks=1,
        retry_count=0,
        created_at=datetime.now(timezone.utc),
    )
    pg_session.add_all([doc_a, doc_b])
    pg_session.commit()

    results = pg_session.query(Document).filter(Document.user_id == user_a.user_id).all()

    assert len(results) == 1
    assert results[0].document_id == doc_a.document_id
    assert results[0].title == "Owned by A"


def test_document_status_update_persists_when_transitioning_pending_to_completed(pg_session):
    """Updating processing_status should persist across a commit + reload."""
    user = _make_user(pg_session)
    doc = Document(
        document_id=uuid.uuid4(),
        user_id=user.user_id,
        title="Status transition",
        file_type=FileType.DOCX,
        storage_uri="s3://bucket/status.docx",
        file_size=512,
        processing_status=ProcessingStatus.PENDING,
        chunking_strategy=ChunkingStrategy.SEMANTIC_PARAGRAPH,
        total_chunks=0,
        retry_count=0,
        created_at=datetime.now(timezone.utc),
    )
    pg_session.add(doc)
    pg_session.commit()
    doc_id = doc.document_id

    doc.processing_status = ProcessingStatus.COMPLETED
    doc.total_chunks = 7
    doc.processed_at = datetime.now(timezone.utc)
    pg_session.commit()

    pg_session.expire_all()
    reloaded = pg_session.query(Document).filter(Document.document_id == doc_id).one()
    assert reloaded.processing_status == ProcessingStatus.COMPLETED
    assert reloaded.total_chunks == 7
    assert reloaded.processed_at is not None


def test_document_soft_delete_sets_deleted_at_when_marked_deleted(pg_session):
    """Soft-delete flow: setting ``deleted_at`` (instead of DELETE) should
    persist and be filterable by non-NULL ``deleted_at``.
    """
    user = _make_user(pg_session)
    doc = Document(
        document_id=uuid.uuid4(),
        user_id=user.user_id,
        title="Will be soft deleted",
        file_type=FileType.TEXT,
        storage_uri="s3://bucket/soft.txt",
        file_size=10,
        processing_status=ProcessingStatus.COMPLETED,
        chunking_strategy=ChunkingStrategy.FIXED_SIZE,
        total_chunks=1,
        retry_count=0,
        created_at=datetime.now(timezone.utc),
    )
    pg_session.add(doc)
    pg_session.commit()

    now = datetime.now(timezone.utc)
    doc.deleted_at = now
    doc.permanent_delete_at = now + timedelta(days=30)
    pg_session.commit()

    pg_session.expire_all()
    reloaded = pg_session.query(Document).filter(Document.document_id == doc.document_id).one()
    assert reloaded.deleted_at is not None
    assert reloaded.permanent_delete_at is not None
    assert reloaded.permanent_delete_at > reloaded.deleted_at

    # Active-doc query (deleted_at IS NULL) should exclude this document.
    active_count = (
        pg_session.query(Document)
        .filter(Document.user_id == user.user_id, Document.deleted_at.is_(None))
        .count()
    )
    assert active_count == 0


def test_document_preview_jsonb_persists_when_stored_as_dict(pg_session):
    """``preview_data`` is a JSONB column — verify dict round-trips through
    real Postgres JSONB (not SQLite TEXT).
    """
    user = _make_user(pg_session)
    preview_payload = {
        "pages": 3,
        "thumbnail_url": "https://example.com/thumb.png",
        "extracted_text": "Hello world",
    }
    doc = Document(
        document_id=uuid.uuid4(),
        user_id=user.user_id,
        title="With preview",
        file_type=FileType.PDF,
        storage_uri="s3://bucket/preview.pdf",
        file_size=1234,
        processing_status=ProcessingStatus.COMPLETED,
        chunking_strategy=ChunkingStrategy.FIXED_SIZE,
        total_chunks=5,
        retry_count=0,
        created_at=datetime.now(timezone.utc),
        preview_status="ready",
        preview_type="image",
        preview_data=preview_payload,
    )
    pg_session.add(doc)
    pg_session.commit()

    pg_session.expire_all()
    reloaded = pg_session.query(Document).filter(Document.document_id == doc.document_id).one()
    assert reloaded.preview_data == preview_payload
    assert reloaded.preview_data["pages"] == 3
    assert reloaded.preview_type == "image"
    assert reloaded.preview_status == "ready"
