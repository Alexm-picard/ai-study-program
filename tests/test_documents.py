"""
Tests for the /documents API endpoints.

External services (Supabase Storage, QStash, audit logger, analytics) are
already stubbed in conftest.py at module level.
"""

import io
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from models.document import ChunkingStrategy, Document, FileType, ProcessingStatus

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_doc(db_session, user, title="Lecture Notes", status=ProcessingStatus.COMPLETED):
    doc = Document(
        user_id=user.user_id,
        title=title,
        file_type=FileType.PDF,
        storage_uri=f"supabase://documents/{user.user_id}/{uuid.uuid4()}/file.pdf",
        file_size=1024,
        processing_status=status,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(doc)
    db_session.commit()
    db_session.refresh(doc)
    return doc


# ---------------------------------------------------------------------------
# GET /documents — list documents
# ---------------------------------------------------------------------------


def test_list_documents_returns_200_with_array(client, db_session, test_user):
    _make_doc(db_session, test_user)
    response = client.get("/documents")
    assert response.status_code == 200
    data = response.json()
    assert "documents" in data
    assert isinstance(data["documents"], list)


def test_list_documents_returns_only_current_user_docs(client, db_session, test_user):
    from models.user import SubscriptionTier, User

    other = User(
        email="other@example.com",
        subscription_tier=SubscriptionTier.FREE,
        storage_used=0,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(other)
    db_session.commit()

    _make_doc(db_session, test_user, title="My Doc")
    _make_doc(db_session, other, title="Their Doc")

    response = client.get("/documents")
    assert response.status_code == 200
    titles = [d["title"] for d in response.json()["documents"]]
    assert "My Doc" in titles
    assert "Their Doc" not in titles


def test_list_documents_excludes_soft_deleted(client, db_session, test_user):
    doc = _make_doc(db_session, test_user, title="Deleted Doc")
    doc.deleted_at = datetime.now(timezone.utc)
    db_session.commit()

    response = client.get("/documents")
    titles = [d["title"] for d in response.json()["documents"]]
    assert "Deleted Doc" not in titles


def test_list_documents_search_filters_by_title(client, db_session, test_user):
    _make_doc(db_session, test_user, title="Biology Notes")
    _make_doc(db_session, test_user, title="Chemistry Notes")

    response = client.get("/documents?search=Biology")
    assert response.status_code == 200
    data = response.json()
    assert len(data["documents"]) >= 1
    assert all("biology" in d["title"].lower() for d in data["documents"])


def test_list_documents_pagination_returns_correct_page_size(client, db_session, test_user):
    for i in range(5):
        _make_doc(db_session, test_user, title=f"Doc {i}")

    response = client.get("/documents?page=1&page_size=3")
    assert response.status_code == 200
    data = response.json()
    assert len(data["documents"]) <= 3
    assert data["page"] == 1
    assert data["page_size"] == 3


def test_list_documents_returns_total_count(client, db_session, test_user):
    for i in range(3):
        _make_doc(db_session, test_user, title=f"Doc {i}")

    response = client.get("/documents")
    assert response.json()["total"] >= 3


def test_list_documents_invalid_page_returns_400(client):
    response = client.get("/documents?page=0")
    assert response.status_code == 400


def test_list_documents_invalid_page_size_returns_400(client):
    response = client.get("/documents?page_size=200")
    assert response.status_code == 400


# ---------------------------------------------------------------------------
# Keyset pagination (?cursor=...)
# ---------------------------------------------------------------------------


def test_list_documents_returns_next_cursor_when_more_results_available(
    client, db_session, test_user
):
    for i in range(5):
        _make_doc(db_session, test_user, title=f"Doc {i}")

    response = client.get("/documents?page_size=2")
    assert response.status_code == 200
    data = response.json()
    assert data["next_cursor"], "next_cursor should be set when more rows remain"


def test_list_documents_next_cursor_is_null_on_final_page(client, db_session, test_user):
    for i in range(2):
        _make_doc(db_session, test_user, title=f"Doc {i}")

    response = client.get("/documents?page_size=10")
    data = response.json()
    assert data["next_cursor"] is None


def test_list_documents_cursor_paginates_correctly_without_duplicates(
    client, db_session, test_user
):
    for i in range(6):
        _make_doc(db_session, test_user, title=f"Doc {i}")

    first = client.get("/documents?page_size=2").json()
    assert len(first["documents"]) == 2
    cursor = first["next_cursor"]
    assert cursor

    second = client.get(f"/documents?page_size=2&cursor={cursor}").json()
    assert len(second["documents"]) == 2

    first_ids = {d["document_id"] for d in first["documents"]}
    second_ids = {d["document_id"] for d in second["documents"]}
    assert not (
        first_ids & second_ids
    ), "Keyset pagination must not return overlapping rows across pages"


def test_list_documents_malformed_cursor_falls_back_to_first_page(client, db_session, test_user):
    for i in range(3):
        _make_doc(db_session, test_user, title=f"Doc {i}")

    response = client.get("/documents?cursor=not-a-real-cursor")
    assert response.status_code == 200
    data = response.json()
    # Should return the first page rather than 400 — cursors are opaque,
    # old clients should degrade gracefully to the start of the list.
    assert len(data["documents"]) >= 1


# ---------------------------------------------------------------------------
# GET /documents/{id}/status
# ---------------------------------------------------------------------------


def test_get_document_status_returns_200(client, db_session, test_user):
    doc = _make_doc(db_session, test_user)
    response = client.get(f"/documents/{doc.document_id}/status")
    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "Lecture Notes"


def test_get_document_status_returns_404_for_nonexistent(client):
    response = client.get(f"/documents/{uuid.uuid4()}/status")
    assert response.status_code == 404


def test_get_document_status_returns_404_for_other_user_doc(client, db_session, test_user):
    from models.user import SubscriptionTier, User

    other = User(
        email="other2@example.com",
        subscription_tier=SubscriptionTier.FREE,
        storage_used=0,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(other)
    db_session.commit()
    doc = _make_doc(db_session, other, title="Other's Doc")

    response = client.get(f"/documents/{doc.document_id}/status")
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# POST /documents/upload
# ---------------------------------------------------------------------------


def test_upload_document_with_valid_txt_file_returns_202(client):
    """Upload a TXT file — storage and QStash are stubbed in conftest."""
    file_content = b"This is test content for a text document."
    response = client.post(
        "/documents/upload",
        files={"file": ("notes.txt", io.BytesIO(file_content), "text/plain")},
    )
    assert response.status_code == 202
    data = response.json()
    assert "document_id" in data
    assert "status" in data
    assert data["status"] == "PENDING"


def test_upload_document_with_pdf_returns_202(client):
    file_content = b"%PDF-1.4 test content"
    response = client.post(
        "/documents/upload",
        files={"file": ("lecture.pdf", io.BytesIO(file_content), "application/pdf")},
    )
    assert response.status_code == 202


def test_upload_document_with_docx_returns_202(client):
    # The content scanner (api.security.scan_file_content) now opens DOCX
    # uploads as a ZIP archive to detect macros/ActiveX/embedded exes. A
    # bare 4-byte signature is no longer accepted — build a minimal valid
    # ZIP with one benign member so both validators pass.
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", b"<document>hello</document>")
    file_content = buf.getvalue()

    response = client.post(
        "/documents/upload",
        files={
            "file": (
                "essay.docx",
                io.BytesIO(file_content),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert response.status_code == 202


def test_upload_document_without_filename_returns_error(client):
    # When an empty filename is sent, the endpoint returns 400 (our guard) or
    # 422 (FastAPI multipart validation). Both are acceptable client errors.
    response = client.post(
        "/documents/upload",
        files={"file": ("", io.BytesIO(b"content"), "text/plain")},
    )
    assert response.status_code in (400, 422)


def test_upload_document_with_unsupported_extension_returns_400(client):
    response = client.post(
        "/documents/upload",
        files={"file": ("file.exe", io.BytesIO(b"content"), "text/plain")},
    )
    assert response.status_code == 400


def test_upload_document_image_returns_202(client):
    """PNG files are now supported via OCR — should return 202."""
    # magic-byte check needs the PNG signature + enough body bytes (>= 10)
    response = client.post(
        "/documents/upload",
        files={
            "file": ("photo.png", io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100), "image/png")
        },
    )
    assert response.status_code == 202


def test_upload_document_exceeds_storage_quota_returns_413(client, test_user, db_session):
    """Simulate a user who has used all their storage."""
    test_user.storage_used = test_user.storage_limit  # exactly at limit
    db_session.commit()

    response = client.post(
        "/documents/upload",
        files={"file": ("notes.txt", io.BytesIO(b"some content"), "text/plain")},
    )
    assert response.status_code == 413


def test_upload_returns_estimated_processing_time(client):
    file_content = b"test content"
    response = client.post(
        "/documents/upload",
        files={"file": ("notes.txt", io.BytesIO(file_content), "text/plain")},
    )
    assert response.status_code == 202
    assert "estimated_processing_time" in response.json()


# ---------------------------------------------------------------------------
# Chunking strategy selection (pure function)
# ---------------------------------------------------------------------------


def test_choose_chunking_strategy_txt_returns_semantic_embedding():
    from api.documents import _choose_chunking_strategy

    assert _choose_chunking_strategy(FileType.TEXT) == ChunkingStrategy.SEMANTIC_EMBEDDING


def test_choose_chunking_strategy_docx_returns_semantic_embedding():
    from api.documents import _choose_chunking_strategy

    assert _choose_chunking_strategy(FileType.DOCX) == ChunkingStrategy.SEMANTIC_EMBEDDING


def test_choose_chunking_strategy_pdf_returns_fixed_size():
    from api.documents import _choose_chunking_strategy

    assert _choose_chunking_strategy(FileType.PDF) == ChunkingStrategy.FIXED_SIZE


# ---------------------------------------------------------------------------
# DELETE /documents/{id}
# ---------------------------------------------------------------------------


def test_delete_document_soft_deletes_and_returns_200(client, db_session, test_user):
    doc = _make_doc(db_session, test_user, title="To Delete")
    response = client.delete(f"/documents/{doc.document_id}")
    assert response.status_code == 200
    data = response.json()
    assert "deleted_at" in data
    assert data["recovery_period_days"] == 30


def test_delete_document_returns_404_for_nonexistent(client):
    response = client.delete(f"/documents/{uuid.uuid4()}")
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# POST /documents/{id}/reprocess
# ---------------------------------------------------------------------------


def test_reprocess_document_returns_202_for_failed_document(client, db_session, test_user):
    doc = _make_doc(db_session, test_user, title="Failed Doc", status=ProcessingStatus.FAILED)
    doc.storage_uri = f"supabase://documents/{test_user.user_id}/{doc.document_id}/file.pdf"
    db_session.commit()

    response = client.post(f"/documents/{doc.document_id}/reprocess")
    assert response.status_code == 202
    data = response.json()
    assert "re-triggered" in data["message"].lower() or "reprocessing" in data["message"].lower()


def test_reprocess_document_returns_200_for_already_completed_document(
    client, db_session, test_user
):
    doc = _make_doc(db_session, test_user, title="Complete Doc", status=ProcessingStatus.COMPLETED)
    response = client.post(f"/documents/{doc.document_id}/reprocess")
    assert response.status_code == 202
    data = response.json()
    assert "already processed" in data["message"].lower()


def test_reprocess_document_returns_404_for_nonexistent(client):
    response = client.post(f"/documents/{uuid.uuid4()}/reprocess")
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# GET /documents/{id}/chunks
# ---------------------------------------------------------------------------


def test_get_document_chunks_returns_200(client, db_session, test_user):
    from models.chunk import Chunk

    doc = _make_doc(db_session, test_user, title="Chunked Doc")

    # Add a chunk
    chunk = Chunk(
        document_id=doc.document_id,
        user_id=test_user.user_id,
        content="This is chunk text content",
        chunk_index=0,
        token_count=10,
    )
    db_session.add(chunk)
    db_session.commit()

    response = client.get(f"/documents/{doc.document_id}/chunks")
    assert response.status_code == 200
    data = response.json()
    assert "chunks" in data
    assert len(data["chunks"]) == 1
    assert data["chunks"][0]["content"] == "This is chunk text content"


def test_get_document_chunks_returns_404_for_nonexistent(client):
    response = client.get(f"/documents/{uuid.uuid4()}/chunks")
    assert response.status_code == 404


def test_get_document_chunks_returns_empty_list_when_no_chunks(client, db_session, test_user):
    doc = _make_doc(db_session, test_user, title="No Chunks Doc")
    response = client.get(f"/documents/{doc.document_id}/chunks")
    assert response.status_code == 200
    data = response.json()
    assert data["chunks"] == []


# ---------------------------------------------------------------------------
# GET /documents/{id}/download-url
# ---------------------------------------------------------------------------


def test_get_download_url_returns_signed_url(client, db_session, test_user):
    doc = _make_doc(db_session, test_user, title="Download Test")
    doc.storage_uri = f"supabase://documents/{test_user.user_id}/{doc.document_id}/file.pdf"
    db_session.commit()

    response = client.get(f"/documents/{doc.document_id}/download-url")
    assert response.status_code == 200
    data = response.json()
    assert "signed_url" in data
    assert "file_type" in data


def test_get_download_url_returns_404_for_nonexistent(client):
    response = client.get(f"/documents/{uuid.uuid4()}/download-url")
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# get_file_size_limit helper
# ---------------------------------------------------------------------------


def test_get_file_size_limit_free_tier():
    from api.documents import get_file_size_limit
    from models.user import SubscriptionTier

    limit = get_file_size_limit(SubscriptionTier.FREE)
    assert limit == 50 * 1024 * 1024


def test_get_file_size_limit_premium_tier():
    from api.documents import get_file_size_limit
    from models.user import SubscriptionTier

    limit = get_file_size_limit(SubscriptionTier.PREMIUM)
    assert limit == 500 * 1024 * 1024


def test_get_file_size_limit_enterprise_tier():
    from api.documents import get_file_size_limit
    from models.user import SubscriptionTier

    limit = get_file_size_limit(SubscriptionTier.ENTERPRISE)
    assert limit == 500 * 1024 * 1024


# ---------------------------------------------------------------------------
# validate_file_type helper
# ---------------------------------------------------------------------------


def test_validate_file_type_raises_for_unknown_extension(client):
    response = client.post(
        "/documents/upload",
        files={"file": ("test.xyz", b"content", "application/octet-stream")},
    )
    assert response.status_code == 400


def test_validate_file_type_accepts_mp3():
    from api.documents import validate_file_type

    ft = validate_file_type("audio.mp3", "audio/mpeg")
    assert ft == FileType.AUDIO


def test_validate_file_type_accepts_png():
    from api.documents import validate_file_type

    ft = validate_file_type("image.png", "image/png")
    assert ft == FileType.IMAGE


# ---------------------------------------------------------------------------
# _process_document_background
# ---------------------------------------------------------------------------


def test_process_document_background_handles_exception(db_session):
    """_process_document_background should not raise; it logs the error."""
    from unittest.mock import MagicMock, patch

    from api.documents import _process_document_background

    with (
        patch("api.documents.upload.process_document_message", side_effect=Exception("DB down")),
        patch("api.documents.upload.SessionLocal") as mock_session_cls,
    ):
        mock_db = MagicMock()
        # context manager protocol: SessionLocal() is used as `with SessionLocal() as db:`
        mock_session_cls.return_value.__enter__ = MagicMock(return_value=mock_db)
        mock_session_cls.return_value.__exit__ = MagicMock(return_value=False)
        # Should not raise
        _process_document_background({"document_id": "test-id"})


# ---------------------------------------------------------------------------
# Upload validation: content-type, file-size, duplicate
# ---------------------------------------------------------------------------


def test_upload_document_returns_400_when_content_type_unsupported(client):
    """Unsupported content-type on an otherwise-valid file extension returns 400."""
    response = client.post(
        "/documents/upload",
        files={"file": ("test.pdf", b"%PDF content", "application/octet-stream")},
    )
    assert response.status_code == 400


def test_upload_document_returns_409_when_duplicate_file(client, db_session, test_user):
    """Uploading a file with an identical SHA-256 hash returns 409 Conflict."""
    import hashlib

    # Keep content UTF-8-decodable so the magic-byte validator accepts it as TEXT
    content = f"Unique content {uuid.uuid4().hex}".encode()
    file_hash = hashlib.sha256(content).hexdigest()

    # Insert existing document with that hash
    existing = Document(
        user_id=test_user.user_id,
        title="Existing Document",
        file_type=FileType.TEXT,
        storage_uri=f"supabase://documents/{test_user.user_id}/existing/file.txt",
        file_size=len(content),
        file_hash=file_hash,
        processing_status=ProcessingStatus.COMPLETED,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(existing)
    db_session.commit()

    response = client.post(
        "/documents/upload",
        files={"file": ("test.txt", content, "text/plain")},
    )
    assert response.status_code == 409


def test_upload_document_returns_400_when_file_too_large_for_size_limit(
    client, test_user, db_session
):
    """File that is exactly over the size limit returns 400."""
    from api.documents import get_file_size_limit

    size_limit = get_file_size_limit(test_user.subscription_tier)
    # Create content 1 byte over the limit
    large_content = b"x" * (size_limit + 1)

    response = client.post(
        "/documents/upload",
        files={"file": ("large.txt", large_content, "text/plain")},
    )
    assert response.status_code == 400


def test_upload_returns_500_on_storage_upload_failure(client):
    """StorageUploadError during upload returns 500."""
    from tests.conftest import StorageUploadError as MockStorageUploadError

    with patch("services.document_upload_service.get_storage_client") as mock_storage_factory:
        mock_sc = MagicMock()
        mock_sc.upload.side_effect = MockStorageUploadError("S3 unavailable")
        mock_storage_factory.return_value = mock_sc

        response = client.post(
            "/documents/upload",
            files={"file": ("test.txt", b"content here", "text/plain")},
        )
    assert response.status_code == 500


# ---------------------------------------------------------------------------
# Document recover endpoint (soft-deleted)
# ---------------------------------------------------------------------------


def test_recover_document_returns_404_for_nonexistent(client):
    response = client.post(f"/documents/{uuid.uuid4()}/recover")
    assert response.status_code == 404


def test_recover_document_returns_200_for_soft_deleted_document(client, db_session, test_user):
    from datetime import timedelta

    doc = _make_doc(db_session, test_user, title="Recoverable")
    doc.deleted_at = datetime.now(timezone.utc) - timedelta(days=1)
    doc.permanent_delete_at = datetime.now(timezone.utc) + timedelta(days=29)
    doc.file_size = 1024
    # User has room for recovery
    test_user.storage_used = 0
    db_session.commit()

    response = client.post(f"/documents/{doc.document_id}/recover")
    assert response.status_code == 200


def test_recover_document_returns_410_when_recovery_period_expired(client, db_session, test_user):
    from datetime import timedelta

    doc = _make_doc(db_session, test_user, title="Expired Recovery")
    doc.deleted_at = datetime.now(timezone.utc) - timedelta(days=31)
    doc.permanent_delete_at = datetime.now(timezone.utc) - timedelta(days=1)
    doc.file_size = 1024
    db_session.commit()

    response = client.post(f"/documents/{doc.document_id}/recover")
    assert response.status_code == 410


def test_recover_document_returns_413_when_storage_quota_exceeded(client, db_session, test_user):
    """Recovering a document that would exceed storage quota returns 413 (line 665)."""
    from datetime import timedelta

    doc = _make_doc(db_session, test_user, title="Quota Test")
    doc.deleted_at = datetime.now(timezone.utc) - timedelta(days=1)
    doc.permanent_delete_at = datetime.now(timezone.utc) + timedelta(days=29)
    doc.file_size = 10 * 1024 * 1024  # 10 MB

    # Set user storage to just under limit so document would push it over
    test_user.storage_used = test_user.storage_limit  # already at limit
    db_session.commit()

    response = client.post(f"/documents/{doc.document_id}/recover")
    assert response.status_code == 413


# ---------------------------------------------------------------------------
# validate_file_type — extension/content-type mismatch (line 182)
# ---------------------------------------------------------------------------


def test_upload_document_returns_400_when_extension_content_type_mismatch(client):
    """Extension says PDF but Content-Type says image → 400 mismatch error (line 182)."""
    response = client.post(
        "/documents/upload",
        files={"file": ("document.pdf", b"fake content", "image/png")},
    )
    assert response.status_code == 400


# ---------------------------------------------------------------------------
# Upload — no filename (line 221)
# ---------------------------------------------------------------------------


def test_upload_document_returns_400_or_422_when_no_filename(client):
    """Multipart upload without a filename — either Pydantic 422 or handler 400."""
    # When filename is empty string, Pydantic may catch it as invalid or handler does
    response = client.post(
        "/documents/upload",
        files={"file": ("", b"content", "text/plain")},
    )
    # 400 from handler guard OR 422 from Pydantic — both are valid rejections
    assert response.status_code in (400, 422)


# ---------------------------------------------------------------------------
# Upload — semantic cache invalidation logged when entries cleared (lines 315-319)
# ---------------------------------------------------------------------------


def test_upload_logs_cache_invalidation_when_entries_cleared(client):
    """Upload triggers cache invalidation; if entries > 0, a log message is emitted."""
    mock_cache = MagicMock()
    mock_cache.invalidate_user_cache.return_value = 5  # 5 entries cleared

    with patch("api.documents.upload.get_semantic_cache_manager", return_value=mock_cache):
        response = client.post(
            "/documents/upload",
            files={"file": ("notes.txt", b"Some study content", "text/plain")},
        )

    # Upload should still succeed; cache invalidation is informational only
    assert response.status_code == 202
    mock_cache.invalidate_user_cache.assert_called_once()


# ---------------------------------------------------------------------------
# Upload — queue backend exception path (non-fatal)
# ---------------------------------------------------------------------------


def test_upload_succeeds_even_when_queue_backend_raises(client):
    """Queue backend publish error is non-fatal; upload still returns 202."""
    with patch(
        "api.documents.upload._publish_to_queue_backend", side_effect=RuntimeError("queue down")
    ):
        response = client.post(
            "/documents/upload",
            files={"file": ("essay.txt", b"Essay content here", "text/plain")},
        )

    assert response.status_code == 202


# ---------------------------------------------------------------------------
# GET /documents/{id}/download-url — storage error returns 500 (lines 774-776)
# ---------------------------------------------------------------------------


def test_download_url_returns_500_when_storage_raises(client, db_session, test_user):
    """Storage.get_signed_url raising → 500 response (lines 774-776)."""
    doc = _make_doc(db_session, test_user, title="Signable Doc")

    with patch("api.documents.crud.get_storage_client") as mock_storage_factory:
        mock_storage = MagicMock()
        mock_storage.get_signed_url.side_effect = RuntimeError("storage down")
        mock_storage_factory.return_value = mock_storage

        response = client.get(f"/documents/{doc.document_id}/download-url")

    assert response.status_code == 500
