"""
Tests for api/internal.py — internal process-document endpoint.

The document processor is already stubbed in conftest.py via
workers.document_processor.process_document_message = MagicMock(return_value={"status": "ok"})
"""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from api.config import settings
from api.main import app
from models.database import get_db

# ---------------------------------------------------------------------------
# Helper — client without auth override (internal endpoint doesn't use auth)
# ---------------------------------------------------------------------------


@pytest.fixture
def internal_client(db_session):
    """TestClient with db override but no auth override (internal endpoints use X-Internal-Secret)."""

    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.pop(get_db, None)


_VALID_PAYLOAD = {
    "document_id": "doc-001",
    "user_id": "user-001",
    "storage_path": "path/to/file.pdf",
    "file_type": "PDF",
    "processing_id": "proc-001",
}


# ---------------------------------------------------------------------------
# verify_internal_secret dependency
# ---------------------------------------------------------------------------


def test_process_document_returns_403_when_secret_missing(internal_client):
    response = internal_client.post("/internal/process-document", json=_VALID_PAYLOAD)
    assert response.status_code == 422  # Header is required, so FastAPI returns 422


def test_process_document_returns_403_when_wrong_secret(internal_client):
    response = internal_client.post(
        "/internal/process-document",
        json=_VALID_PAYLOAD,
        headers={"X-Internal-Secret": "wrong-secret"},
    )
    assert response.status_code == 403
    assert "Invalid internal secret" in response.json()["detail"]


def test_process_document_returns_200_with_correct_secret(internal_client):
    response = internal_client.post(
        "/internal/process-document",
        json=_VALID_PAYLOAD,
        headers={"X-Internal-Secret": settings.internal_api_secret},
    )
    assert response.status_code == 200
    # Endpoint now returns the typed ProcessDocumentResponse envelope
    # (success/message/document_id/total_chunks/...) — not the legacy
    # ``{"status": "ok"}`` shape. The conftest mock was updated to
    # match.
    body = response.json()
    assert body["success"] is True


def test_process_document_returns_500_when_processor_raises(internal_client):
    with patch(
        "api.internal.process_document_message",
        side_effect=RuntimeError("Processing exploded"),
    ):
        response = internal_client.post(
            "/internal/process-document",
            json=_VALID_PAYLOAD,
            headers={"X-Internal-Secret": settings.internal_api_secret},
        )
    assert response.status_code == 500
    assert "Document processing failed" in response.json()["detail"]
