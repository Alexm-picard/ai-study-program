"""Tests for workers/preview_worker.py.

The conftest stubs workers.preview_worker as a plain ModuleType, so we must
load the real module via importlib to exercise the actual code.
"""

import importlib.util
import os
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from models.document import Document, FileType, ProcessingStatus

_ROOT = os.path.dirname(os.path.dirname(__file__))


@pytest.fixture()
def real_pw():
    """Load the real workers/preview_worker.py, bypassing the conftest stub."""
    file_path = os.path.join(_ROOT, "workers", "preview_worker.py")
    spec = importlib.util.spec_from_file_location("workers._real_preview_worker", file_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _make_doc(db_session, user_id):
    doc = Document(
        document_id=uuid.uuid4(),
        user_id=user_id,
        title="Test Doc",
        file_type=FileType.TEXT,
        storage_uri="supabase://bucket/users/123/docid/file.txt",
        file_size=100,
        processing_status=ProcessingStatus.COMPLETED,
        preview_status="pending",
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(doc)
    db_session.commit()
    return doc


# ---------------------------------------------------------------------------
# _get_redis_client
# ---------------------------------------------------------------------------


def test_get_redis_client_calls_from_url(real_pw):
    """_get_redis_client uses secrets manager to build the redis URL."""
    mock_secrets = MagicMock()
    mock_secrets.get_redis_config.return_value = {"url": "redis://myhost:6379/1"}
    mock_redis_mod = MagicMock()

    with (
        patch.object(real_pw, "get_secrets_manager", return_value=mock_secrets),
        patch.object(real_pw, "redis", mock_redis_mod),
    ):
        real_pw._get_redis_client()
        mock_redis_mod.from_url.assert_called_once_with(
            "redis://myhost:6379/1", decode_responses=True
        )


def test_get_redis_client_uses_default_url_when_key_missing(real_pw):
    """Falls back to localhost when config has no 'url' key."""
    mock_secrets = MagicMock()
    mock_secrets.get_redis_config.return_value = {}
    mock_redis_mod = MagicMock()

    with (
        patch.object(real_pw, "get_secrets_manager", return_value=mock_secrets),
        patch.object(real_pw, "redis", mock_redis_mod),
    ):
        real_pw._get_redis_client()
        call_url = mock_redis_mod.from_url.call_args[0][0]
        assert "localhost" in call_url


# ---------------------------------------------------------------------------
# _try_claim_preview
# ---------------------------------------------------------------------------


def test_try_claim_preview_returns_true_when_claimed(real_pw):
    """Returns True when Redis SETNX succeeds."""
    mock_client = MagicMock()
    mock_client.set.return_value = True

    with patch.object(real_pw, "_get_redis_client", return_value=mock_client):
        assert real_pw._try_claim_preview("doc-123") is True


def test_try_claim_preview_returns_false_when_already_claimed(real_pw):
    """Returns False when Redis SETNX returns None (key already exists)."""
    mock_client = MagicMock()
    mock_client.set.return_value = None

    with patch.object(real_pw, "_get_redis_client", return_value=mock_client):
        assert real_pw._try_claim_preview("doc-999") is False


def test_try_claim_preview_returns_true_when_redis_unavailable(real_pw):
    """When Redis raises, returns True (proceed anyway — idempotent)."""
    with patch.object(real_pw, "_get_redis_client", side_effect=Exception("redis down")):
        assert real_pw._try_claim_preview("doc-abc") is True


def test_try_claim_preview_sets_correct_key(real_pw):
    """The idempotency key is preview:{document_id}."""
    mock_client = MagicMock()
    mock_client.set.return_value = True

    with patch.object(real_pw, "_get_redis_client", return_value=mock_client):
        real_pw._try_claim_preview("my-doc-id")
        key = mock_client.set.call_args[0][0]
        assert key == "preview:my-doc-id"


# ---------------------------------------------------------------------------
# _invalidate_preview_cache
# ---------------------------------------------------------------------------


def test_invalidate_preview_cache_deletes_key(real_pw):
    """Deletes preview_result:{id} from Redis."""
    mock_client = MagicMock()

    with patch.object(real_pw, "_get_redis_client", return_value=mock_client):
        real_pw._invalidate_preview_cache("doc-xyz")
        mock_client.delete.assert_called_once_with("preview_result:doc-xyz")


def test_invalidate_preview_cache_non_fatal_on_get_error(real_pw):
    """Redis error in _get_redis_client is swallowed."""
    with patch.object(real_pw, "_get_redis_client", side_effect=Exception("redis down")):
        real_pw._invalidate_preview_cache("doc-xyz")  # must not raise


def test_invalidate_preview_cache_non_fatal_on_delete_error(real_pw):
    """Redis client.delete() raising is also non-fatal."""
    mock_client = MagicMock()
    mock_client.delete.side_effect = Exception("connection lost")

    with patch.object(real_pw, "_get_redis_client", return_value=mock_client):
        real_pw._invalidate_preview_cache("doc-xyz")  # must not raise


# ---------------------------------------------------------------------------
# process_preview
# ---------------------------------------------------------------------------


def test_process_preview_skips_when_already_claimed(real_pw, db_session):
    """Exits early when _try_claim_preview returns False."""
    with patch.object(real_pw, "_try_claim_preview", return_value=False):
        real_pw.process_preview("irrelevant-id", db_session)


def test_process_preview_exits_when_doc_not_found(real_pw, db_session):
    """Exits gracefully when document row doesn't exist."""
    with patch.object(real_pw, "_try_claim_preview", return_value=True):
        real_pw.process_preview(str(uuid.uuid4()), db_session)


def test_process_preview_happy_path(real_pw, db_session, test_user):
    """Full happy path: marks completed and stores preview_data."""
    doc = _make_doc(db_session, test_user.user_id)
    doc_id = str(doc.document_id)

    mock_storage = MagicMock()
    mock_storage.download.return_value = b"file content bytes"

    mock_result = MagicMock()
    mock_result.preview_type = "text"
    mock_result.content = ["line 1", "line 2"]
    mock_result.metadata = {"lines_shown": 2}
    mock_handler = MagicMock(return_value=mock_result)

    with (
        patch.object(real_pw, "_try_claim_preview", return_value=True),
        patch.object(real_pw, "get_storage_client", return_value=mock_storage),
        patch.object(real_pw, "detect_mime", return_value="text/plain"),
        patch.object(real_pw, "get_preview_handler", return_value=mock_handler),
        patch.object(real_pw, "_invalidate_preview_cache"),
    ):
        real_pw.process_preview(doc_id, db_session)

    db_session.refresh(doc)
    assert doc.preview_status == "completed"
    assert doc.preview_data["type"] == "text"


def test_process_preview_empty_file_sets_failed(real_pw, db_session, test_user):
    """Empty download marks preview_status = failed."""
    doc = _make_doc(db_session, test_user.user_id)
    doc_id = str(doc.document_id)

    mock_storage = MagicMock()
    mock_storage.download.return_value = b""

    with (
        patch.object(real_pw, "_try_claim_preview", return_value=True),
        patch.object(real_pw, "get_storage_client", return_value=mock_storage),
    ):
        real_pw.process_preview(doc_id, db_session)

    db_session.refresh(doc)
    assert doc.preview_status == "failed"


def test_process_preview_no_handler_sets_failed(real_pw, db_session, test_user):
    """No handler for MIME type → preview_status = failed with unsupported_type."""
    doc = _make_doc(db_session, test_user.user_id)
    doc_id = str(doc.document_id)

    mock_storage = MagicMock()
    mock_storage.download.return_value = b"file content"

    with (
        patch.object(real_pw, "_try_claim_preview", return_value=True),
        patch.object(real_pw, "get_storage_client", return_value=mock_storage),
        patch.object(real_pw, "detect_mime", return_value="application/x-unknown"),
        patch.object(real_pw, "get_preview_handler", return_value=None),
    ):
        real_pw.process_preview(doc_id, db_session)

    db_session.refresh(doc)
    assert doc.preview_status == "failed"
    assert doc.preview_data["error"] == "unsupported_type"
    assert doc.preview_data["mime"] == "application/x-unknown"


def test_process_preview_handler_exception_sets_failed(real_pw, db_session, test_user):
    """Handler exception marks preview_status = failed with error message."""
    doc = _make_doc(db_session, test_user.user_id)
    doc_id = str(doc.document_id)

    mock_storage = MagicMock()
    mock_storage.download.return_value = b"content"
    mock_handler = MagicMock(side_effect=RuntimeError("corrupt file"))

    with (
        patch.object(real_pw, "_try_claim_preview", return_value=True),
        patch.object(real_pw, "get_storage_client", return_value=mock_storage),
        patch.object(real_pw, "detect_mime", return_value="text/plain"),
        patch.object(real_pw, "get_preview_handler", return_value=mock_handler),
    ):
        real_pw.process_preview(doc_id, db_session)

    db_session.refresh(doc)
    assert doc.preview_status == "failed"
    assert "corrupt file" in doc.preview_data["error"]


def test_process_preview_storage_error_sets_failed(real_pw, db_session, test_user):
    """Storage download failure marks preview_status = failed."""
    doc = _make_doc(db_session, test_user.user_id)
    doc_id = str(doc.document_id)

    mock_storage = MagicMock()
    mock_storage.download.side_effect = Exception("storage unavailable")

    with (
        patch.object(real_pw, "_try_claim_preview", return_value=True),
        patch.object(real_pw, "get_storage_client", return_value=mock_storage),
    ):
        real_pw.process_preview(doc_id, db_session)

    db_session.refresh(doc)
    assert doc.preview_status == "failed"


# ---------------------------------------------------------------------------
# process_preview_background
# ---------------------------------------------------------------------------


def test_process_preview_background_calls_process_preview_and_closes_session(real_pw):
    """Creates a session, calls process_preview, then closes in finally."""
    mock_db = MagicMock()

    with (
        patch.object(real_pw, "process_preview") as mock_process,
        patch("models.database.SessionLocal", return_value=mock_db),
    ):
        real_pw.process_preview_background("doc-abc-123")

    mock_process.assert_called_once_with("doc-abc-123", mock_db)
    mock_db.close.assert_called_once()


def test_process_preview_background_closes_session_on_exception(real_pw):
    """Session is closed even when process_preview raises."""
    mock_db = MagicMock()

    with (
        patch.object(real_pw, "process_preview", side_effect=RuntimeError("boom")),
        patch("models.database.SessionLocal", return_value=mock_db),
    ):
        real_pw.process_preview_background("doc-xyz")  # must not propagate

    mock_db.close.assert_called_once()
