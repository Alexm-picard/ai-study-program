"""
Tests for core app endpoints: root, health, and unauthenticated access guard.
"""

import pytest
from fastapi import HTTPException, status
from fastapi.testclient import TestClient

from api.auth import get_current_user
from api.main import app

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


def test_unauthenticated_request_to_metrics_returns_200(unauth_client):
    # /metrics is publicly readable — only aggregate counters/histograms, no PII.
    response = unauth_client.get("/metrics")
    assert response.status_code == 200
    assert "text/plain" in response.headers.get("content-type", "")


def test_unauthenticated_request_to_alerts_returns_404(unauth_client):
    # /alerts endpoint was removed — alerting moved to Prometheus/Sentry
    response = unauth_client.get("/alerts")
    assert response.status_code == 404


def test_metrics_returns_200_for_any_caller(client):
    """GET /metrics is publicly readable — aggregate metrics only, no auth gate."""
    response = client.get("/metrics")
    assert response.status_code == 200
