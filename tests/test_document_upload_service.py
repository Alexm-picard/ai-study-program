"""Tests for services/document_upload_service.py — validation and persistence."""

import uuid
from unittest.mock import MagicMock, patch

import pytest

from models.document import ChunkingStrategy, Document, FileType
from models.user import SubscriptionTier, User
from services.document_upload_service import (
    FILE_SIZE_LIMITS,
    DocumentUploadService,
    DuplicateFileError,
    StorageQuotaExceededError,
    UploadValidationError,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def svc():
    return DocumentUploadService()


@pytest.fixture
def free_user(db_session):
    """A free-tier user with plenty of storage quota."""
    from tests.conftest import _make_user

    return _make_user(db_session)


def _make_user(db_session, storage_used=0, storage_limit=500 * 1024 * 1024):
    user = User(
        user_id=uuid.uuid4(),
        clerk_user_id=f"clerk_{uuid.uuid4().hex[:8]}",
        email=f"{uuid.uuid4().hex[:6]}@test.com",
        subscription_tier=SubscriptionTier.FREE,
        storage_used=storage_used,
        storage_limit=storage_limit,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


# ---------------------------------------------------------------------------
# validate_upload — happy path
# ---------------------------------------------------------------------------


def test_validate_upload_returns_result_on_valid_input(svc, db_session):
    user = _make_user(db_session)
    result = svc.validate_upload(
        file_content=b"Hello world content",
        file_type=FileType.TEXT,
        filename="notes.txt",
        title="My Notes",
        user=user,
        db=db_session,
    )
    assert result.file_type == FileType.TEXT
    assert result.file_size == len(b"Hello world content")
    assert result.sanitized_title == "My Notes"
    assert len(result.file_hash) == 64  # SHA-256 hex


def test_validate_upload_uses_filename_when_title_is_none(svc, db_session):
    user = _make_user(db_session)
    result = svc.validate_upload(
        file_content=b"data",
        file_type=FileType.TEXT,
        filename="readme.txt",
        title=None,
        user=user,
        db=db_session,
    )
    assert "readme" in result.sanitized_title.lower()


# ---------------------------------------------------------------------------
# validate_upload — duplicate detection
# ---------------------------------------------------------------------------


def test_validate_upload_raises_on_duplicate_file(svc, db_session):
    user = _make_user(db_session)
    content = b"duplicate content here"

    # First upload succeeds
    svc.validate_upload(
        file_content=content,
        file_type=FileType.TEXT,
        filename="first.txt",
        title="First",
        user=user,
        db=db_session,
    )
    # Persist a document with that hash so the second call detects it
    import hashlib

    doc = Document(
        document_id=uuid.uuid4(),
        user_id=user.user_id,
        title="First",
        file_type=FileType.TEXT,
        storage_uri="supabase://test-bucket/test-path",
        file_size=len(content),
        file_hash=hashlib.sha256(content).hexdigest(),
    )
    db_session.add(doc)
    db_session.commit()

    with pytest.raises(DuplicateFileError) as exc_info:
        svc.validate_upload(
            file_content=content,
            file_type=FileType.TEXT,
            filename="second.txt",
            title="Second",
            user=user,
            db=db_session,
        )
    assert exc_info.value.status_code == 409


# ---------------------------------------------------------------------------
# validate_upload — size limit
# ---------------------------------------------------------------------------


def test_validate_upload_raises_on_oversized_file(svc, db_session):
    user = _make_user(db_session)
    limit = FILE_SIZE_LIMITS[SubscriptionTier.FREE]
    big_content = b"x" * (limit + 1)

    with pytest.raises(UploadValidationError) as exc_info:
        svc.validate_upload(
            file_content=big_content,
            file_type=FileType.TEXT,
            filename="huge.txt",
            title="Huge",
            user=user,
            db=db_session,
        )
    assert exc_info.value.status_code == 400


# ---------------------------------------------------------------------------
# validate_upload — storage quota
# ---------------------------------------------------------------------------


def test_validate_upload_raises_on_storage_quota_exceeded(svc, db_session):
    user = _make_user(db_session, storage_used=100, storage_limit=100)

    with pytest.raises(StorageQuotaExceededError) as exc_info:
        svc.validate_upload(
            file_content=b"any content",
            file_type=FileType.TEXT,
            filename="over.txt",
            title="Over",
            user=user,
            db=db_session,
        )
    assert exc_info.value.status_code == 413


# ---------------------------------------------------------------------------
# persist_and_enqueue
# ---------------------------------------------------------------------------


def test_persist_and_enqueue_creates_document_row(svc, db_session):
    user = _make_user(db_session)
    validated = svc.validate_upload(
        file_content=b"persist me",
        file_type=FileType.TEXT,
        filename="persist.txt",
        title="Persist",
        user=user,
        db=db_session,
    )

    with patch("services.document_upload_service.get_storage_client") as mock_sc:
        mock_sc.return_value = MagicMock()
        result = svc.persist_and_enqueue(
            validated=validated,
            file_content=b"persist me",
            content_type="text/plain",
            user=user,
            chunking_strategy=ChunkingStrategy.FIXED_SIZE,
            db=db_session,
        )

    assert result.document.title == "Persist"
    assert result.document.file_type == FileType.TEXT
    assert result.processing_message["file_type"] == "TEXT"
    # Document should be in DB
    doc = (
        db_session.query(Document)
        .filter(Document.document_id == result.document.document_id)
        .first()
    )
    assert doc is not None


def test_persist_and_enqueue_updates_user_storage_used(svc, db_session):
    user = _make_user(db_session, storage_used=0)
    content = b"some bytes here"
    validated = svc.validate_upload(
        file_content=content,
        file_type=FileType.TEXT,
        filename="track.txt",
        title="Track",
        user=user,
        db=db_session,
    )

    with patch("services.document_upload_service.get_storage_client") as mock_sc:
        mock_sc.return_value = MagicMock()
        svc.persist_and_enqueue(
            validated=validated,
            file_content=content,
            content_type="text/plain",
            user=user,
            chunking_strategy=ChunkingStrategy.FIXED_SIZE,
            db=db_session,
        )

    db_session.refresh(user)
    assert user.storage_used == len(content)
