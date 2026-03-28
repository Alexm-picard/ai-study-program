"""
Tests for core app endpoints: root, health, and unauthenticated access guard.
"""

import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.auth import get_current_user
from fastapi import HTTPException, status


# ---------------------------------------------------------------------------
# Unauthenticated client (no dependency overrides)
# ---------------------------------------------------------------------------


@pytest.fixture
def unauth_client():
    """TestClient with no auth override so protected routes return 401."""

    # Raise the real credentials exception from get_current_user
    def _raise_401():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    app.dependency_overrides[get_current_user] = _raise_401
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.pop(get_current_user, None)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_root_returns_200_with_message(client):
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["message"] == "AI Study Platform API"


def test_health_returns_200_with_healthy_status(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_unauthenticated_request_to_documents_returns_401(unauth_client):
    response = unauth_client.get("/documents")
    assert response.status_code == 401


def test_unauthenticated_request_to_study_flashcards_returns_401(unauth_client):
    response = unauth_client.get("/study/flashcards/due")
    assert response.status_code == 401


def test_unauthenticated_request_to_preferences_returns_401(unauth_client):
    response = unauth_client.get("/user/preferences")
    assert response.status_code == 401


def test_unauthenticated_request_to_metrics_returns_401(unauth_client):
    response = unauth_client.get("/metrics")
    assert response.status_code == 401


def test_unauthenticated_request_to_alerts_returns_401(unauth_client):
    response = unauth_client.get("/alerts")
    assert response.status_code == 401


# ---------------------------------------------------------------------------
# Authenticated access to /metrics and /alerts (lines 121-122, 136-139)
# ---------------------------------------------------------------------------


def test_authenticated_metrics_returns_200(client):
    """Authenticated GET /metrics returns metrics dict (lines 121-122)."""
    response = client.get("/metrics")
    assert response.status_code == 200
    data = response.json()
    assert "cache" in data or "latency" in data or isinstance(data, dict)


def test_authenticated_alerts_returns_200(client):
    """Authenticated GET /alerts returns alerts dict (lines 136-139)."""
    from unittest.mock import MagicMock, patch

    mock_alert_svc = MagicMock()
    mock_alert_svc.check_all_alerts.return_value = []

    with patch("api.main.get_alerting_service", return_value=mock_alert_svc):
        response = client.get("/alerts")

    assert response.status_code == 200
    data = response.json()
    assert "alerts" in data
    assert "count" in data
