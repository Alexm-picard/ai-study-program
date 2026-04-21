"""Tests for api/preview.py — GET /documents/{id}/preview endpoint."""

import json
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from models.document import Document, FileType, ProcessingStatus


def _add_document(db_session, user_id, preview_status="completed", preview_data=None):
    doc = Document(
        document_id=uuid.uuid4(),
        user_id=user_id,
        title="Test Doc",
        file_type=FileType.TEXT,
        storage_uri="test/path.txt",
        file_size=100,
        processing_status=ProcessingStatus.COMPLETED,
        preview_status=preview_status,
        preview_data=preview_data or {"type": "text", "content": ["line 1"]},
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(doc)
    db_session.commit()
    return doc


# ---------------------------------------------------------------------------
# Happy paths
# ---------------------------------------------------------------------------


def test_preview_completed_returns_200(client, db_session, test_user):
    doc = _add_document(db_session, test_user.user_id, preview_status="completed")
    res = client.get(f"/documents/{doc.document_id}/preview")
    assert res.status_code == 200
    data = res.json()
    assert data["document_id"] == str(doc.document_id)
    assert data["status"] == "completed"


def test_preview_failed_returns_200_with_error_status(client, db_session, test_user):
    doc = _add_document(
        db_session, test_user.user_id, preview_status="failed", preview_data={"error": "corrupt"}
    )
    res = client.get(f"/documents/{doc.document_id}/preview")
    assert res.status_code == 200
    assert res.json()["status"] == "failed"


def test_preview_pending_returns_202(client, db_session, test_user):
    doc = _add_document(db_session, test_user.user_id, preview_status="pending")
    res = client.get(f"/documents/{doc.document_id}/preview")
    assert res.status_code == 202
    assert res.json()["status"] == "processing"


def test_preview_processing_returns_202(client, db_session, test_user):
    doc = _add_document(db_session, test_user.user_id, preview_status="processing")
    res = client.get(f"/documents/{doc.document_id}/preview")
    assert res.status_code == 202


def test_preview_null_status_treated_as_pending(client, db_session, test_user):
    """Document with preview_status=None is treated as pending."""
    doc = _add_document(db_session, test_user.user_id, preview_status=None)
    res = client.get(f"/documents/{doc.document_id}/preview")
    assert res.status_code == 202


# ---------------------------------------------------------------------------
# Authorization / not found
# ---------------------------------------------------------------------------


def test_preview_404_for_unknown_document(client):
    res = client.get(f"/documents/{uuid.uuid4()}/preview")
    assert res.status_code == 404


def test_preview_404_for_other_users_document(client, db_session):
    """A document owned by another user is not visible."""
    from models.user import SubscriptionTier, User

    other = User(
        user_id=uuid.uuid4(),
        clerk_user_id=f"clerk_{uuid.uuid4().hex[:6]}",
        email="other@example.com",
        subscription_tier=SubscriptionTier.FREE,
        storage_used=0,
        storage_limit=1024 * 1024,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(other)
    db_session.commit()

    doc = _add_document(db_session, other.user_id, preview_status="completed")
    res = client.get(f"/documents/{doc.document_id}/preview")
    assert res.status_code == 404


# ---------------------------------------------------------------------------
# Redis cache paths
# ---------------------------------------------------------------------------


def test_preview_redis_cache_hit_returns_cached_response(client):
    """When Redis has a cached entry, it is returned directly (no DB lookup needed)."""
    fake_doc_id = str(uuid.uuid4())
    cached_payload = {
        "document_id": fake_doc_id,
        "status": "completed",
        "type": "text",
        "preview": {"content": ["cached line"]},
    }
    mock_redis = MagicMock()
    mock_redis.get.return_value = json.dumps(cached_payload)

    with patch("api.preview._get_redis_client", return_value=mock_redis):
        res = client.get(f"/documents/{fake_doc_id}/preview")

    assert res.status_code == 200
    assert res.json()["status"] == "completed"


def test_preview_completed_writes_result_to_redis(client, db_session, test_user):
    """Completed preview response is written to Redis cache via setex."""
    doc = _add_document(db_session, test_user.user_id, preview_status="completed")
    mock_redis = MagicMock()
    mock_redis.get.return_value = None  # cache miss

    with patch("api.preview._get_redis_client", return_value=mock_redis):
        res = client.get(f"/documents/{doc.document_id}/preview")

    assert res.status_code == 200
    mock_redis.setex.assert_called_once()


def test_preview_redis_read_exception_is_non_fatal(client, db_session, test_user):
    """Redis get() raising an exception falls through to the DB path."""
    doc = _add_document(db_session, test_user.user_id, preview_status="completed")
    mock_redis = MagicMock()
    mock_redis.get.side_effect = Exception("Redis connection lost")

    with patch("api.preview._get_redis_client", return_value=mock_redis):
        res = client.get(f"/documents/{doc.document_id}/preview")

    assert res.status_code == 200
    assert res.json()["status"] == "completed"
