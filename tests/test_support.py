"""
Tests for api/support.py — support ticket endpoint.

Uses the FastAPI TestClient from conftest. httpx calls are mocked via
respx or unittest.mock.
"""

from unittest.mock import AsyncMock, MagicMock, patch

# ---------------------------------------------------------------------------
# Support not configured → 503
# ---------------------------------------------------------------------------


def test_create_support_ticket_returns_503_when_not_configured(client):
    from api.config import settings

    original_token = settings.github_token
    original_repo = settings.github_repo
    try:
        settings.github_token = ""
        settings.github_repo = ""
        response = client.post(
            "/support/ticket",
            json={
                "title": "My issue title here",
                "description": "This is a long enough description.",
            },
        )
        assert response.status_code == 503
    finally:
        settings.github_token = original_token
        settings.github_repo = original_repo


# ---------------------------------------------------------------------------
# Validation errors → 422
# ---------------------------------------------------------------------------


def test_create_support_ticket_returns_422_when_title_too_short(client):
    from api.config import settings

    settings.github_token = "ghp_test"
    settings.github_repo = "owner/repo"
    response = client.post(
        "/support/ticket",
        json={"title": "Hi", "description": "This description is long enough to pass validation."},
    )
    assert response.status_code == 422


def test_create_support_ticket_returns_422_when_description_too_short(client):
    from api.config import settings

    settings.github_token = "ghp_test"
    settings.github_repo = "owner/repo"
    response = client.post(
        "/support/ticket",
        json={"title": "Valid ticket title", "description": "Short"},
    )
    assert response.status_code == 422


def test_create_support_ticket_returns_422_when_title_missing(client):
    response = client.post(
        "/support/ticket",
        json={"description": "A long enough description for the ticket to be valid."},
    )
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# Successful ticket creation → 201
# ---------------------------------------------------------------------------


def test_create_support_ticket_returns_201_on_success(client):
    from api.config import settings

    original_token = settings.github_token
    original_repo = settings.github_repo
    try:
        settings.github_token = "ghp_testtoken"
        settings.github_repo = "owner/test-repo"

        mock_response = MagicMock()
        mock_response.status_code = 201
        mock_response.json.return_value = {
            "number": 42,
            "html_url": "https://github.com/owner/test-repo/issues/42",
        }
        mock_response.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_response
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)

        with patch("api.support.httpx.AsyncClient", return_value=mock_client):
            response = client.post(
                "/support/ticket",
                json={
                    "title": "Test issue title",
                    "description": "This is a detailed description of the issue.",
                },
            )

        assert response.status_code == 201
        data = response.json()
        assert data["issue_number"] == 42
        assert "github.com" in data["issue_url"]
        assert "submitted" in data["message"]
    finally:
        settings.github_token = original_token
        settings.github_repo = original_repo


# ---------------------------------------------------------------------------
# GitHub API error → 502
# ---------------------------------------------------------------------------


def test_create_support_ticket_returns_502_on_github_http_error(client):
    import httpx

    from api.config import settings

    original_token = settings.github_token
    original_repo = settings.github_repo
    try:
        settings.github_token = "ghp_testtoken"
        settings.github_repo = "owner/test-repo"

        mock_response = MagicMock()
        mock_response.status_code = 403
        http_error = httpx.HTTPStatusError("Forbidden", request=MagicMock(), response=mock_response)

        mock_client = AsyncMock()
        mock_client.post.side_effect = http_error
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)

        with patch("api.support.httpx.AsyncClient", return_value=mock_client):
            response = client.post(
                "/support/ticket",
                json={
                    "title": "Test issue title",
                    "description": "This is a detailed description of the issue.",
                },
            )

        assert response.status_code == 502
    finally:
        settings.github_token = original_token
        settings.github_repo = original_repo


def test_create_support_ticket_returns_502_on_connection_error(client):
    import httpx

    from api.config import settings

    original_token = settings.github_token
    original_repo = settings.github_repo
    try:
        settings.github_token = "ghp_testtoken"
        settings.github_repo = "owner/test-repo"

        request_error = httpx.RequestError("Connection refused", request=MagicMock())

        mock_client = AsyncMock()
        mock_client.post.side_effect = request_error
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)

        with patch("api.support.httpx.AsyncClient", return_value=mock_client):
            response = client.post(
                "/support/ticket",
                json={
                    "title": "Test issue title",
                    "description": "This is a detailed description of the issue.",
                },
            )

        assert response.status_code == 502
    finally:
        settings.github_token = original_token
        settings.github_repo = original_repo
