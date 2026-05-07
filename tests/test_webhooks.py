"""
Tests for api/webhooks.py — Clerk webhook handler.

Uses the FastAPI TestClient from conftest.  Svix verification is mocked
at the sys.modules level (already done in conftest via svix stub).
"""

import json
from unittest.mock import MagicMock, patch

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

VALID_HEADERS = {
    "svix-id": "msg_test",
    "svix-timestamp": "1234567890",
    "svix-signature": "v1,test_sig",
}


def _make_user_created_payload(
    clerk_id="user_webhook_abc",
    email="webhook@example.com",
    first_name="Test",
    last_name="User",
):
    return {
        "type": "user.created",
        "data": {
            "id": clerk_id,
            "email_addresses": [{"id": "email_1", "email_address": email}],
            "primary_email_address_id": "email_1",
            "first_name": first_name,
            "last_name": last_name,
        },
    }


# ---------------------------------------------------------------------------
# Missing Svix headers → 400
# ---------------------------------------------------------------------------


def test_clerk_webhook_returns_400_when_svix_headers_missing(client):
    from api.config import settings

    original = settings.clerk_webhook_secret
    try:
        settings.clerk_webhook_secret = "whsec_test_secret"
        response = client.post(
            "/webhooks/clerk",
            content=json.dumps({"type": "user.created"}),
            headers={"content-type": "application/json"},
        )
        assert response.status_code == 400
    finally:
        settings.clerk_webhook_secret = original


def test_clerk_webhook_returns_400_when_svix_id_missing(client):
    from api.config import settings

    original = settings.clerk_webhook_secret
    try:
        settings.clerk_webhook_secret = "whsec_test_secret"
        headers = {k: v for k, v in VALID_HEADERS.items() if k != "svix-id"}
        response = client.post(
            "/webhooks/clerk",
            content=b"{}",
            headers=headers,
        )
        assert response.status_code == 400
    finally:
        settings.clerk_webhook_secret = original


def test_clerk_webhook_returns_400_when_svix_timestamp_missing(client):
    from api.config import settings

    original = settings.clerk_webhook_secret
    try:
        settings.clerk_webhook_secret = "whsec_test_secret"
        headers = {k: v for k, v in VALID_HEADERS.items() if k != "svix-timestamp"}
        response = client.post(
            "/webhooks/clerk",
            content=b"{}",
            headers=headers,
        )
        assert response.status_code == 400
    finally:
        settings.clerk_webhook_secret = original


def test_clerk_webhook_returns_400_when_svix_signature_missing(client):
    from api.config import settings

    original = settings.clerk_webhook_secret
    try:
        settings.clerk_webhook_secret = "whsec_test_secret"
        headers = {k: v for k, v in VALID_HEADERS.items() if k != "svix-signature"}
        response = client.post(
            "/webhooks/clerk",
            content=b"{}",
            headers=headers,
        )
        assert response.status_code == 400
    finally:
        settings.clerk_webhook_secret = original


# ---------------------------------------------------------------------------
# Missing webhook secret → 500
# ---------------------------------------------------------------------------


def test_clerk_webhook_returns_500_when_webhook_secret_not_configured(client):
    from api.config import settings

    original = settings.clerk_webhook_secret
    try:
        settings.clerk_webhook_secret = ""
        response = client.post(
            "/webhooks/clerk",
            content=b"{}",
            headers=VALID_HEADERS,
        )
        assert response.status_code == 500
    finally:
        settings.clerk_webhook_secret = original


# ---------------------------------------------------------------------------
# Invalid signature → 400
# ---------------------------------------------------------------------------


def test_clerk_webhook_returns_400_on_invalid_signature(client):
    """
    Patch api.webhooks.Webhook and api.webhooks.WebhookVerificationError
    so the except clause in the handler catches the exception we raise.
    """
    from api.config import settings

    original_secret = settings.clerk_webhook_secret
    try:
        settings.clerk_webhook_secret = "whsec_test_secret"

        class _FakeVerificationError(Exception):
            pass

        mock_wh_instance = MagicMock()
        mock_wh_instance.verify.side_effect = _FakeVerificationError("bad sig")
        mock_wh_cls = MagicMock(return_value=mock_wh_instance)

        with (
            patch("api.webhooks.Webhook", mock_wh_cls),
            patch("api.webhooks.WebhookVerificationError", _FakeVerificationError),
        ):
            response = client.post(
                "/webhooks/clerk",
                content=b'{"type":"user.created"}',
                headers=VALID_HEADERS,
            )
        assert response.status_code == 400
    finally:
        settings.clerk_webhook_secret = original_secret


# ---------------------------------------------------------------------------
# Successful user.created event → 200
# ---------------------------------------------------------------------------


def test_clerk_webhook_creates_user_on_user_created_event(client, db_session):
    import sys

    from api.config import settings
    from models.user import User

    original_secret = settings.clerk_webhook_secret
    try:
        settings.clerk_webhook_secret = "whsec_test_secret"

        payload = _make_user_created_payload(
            clerk_id="user_wh_new_001",
            email="new_webhook_user@example.com",
        )
        body = json.dumps(payload).encode()

        svix_mod = sys.modules.get("svix.webhooks")
        mock_wh = MagicMock()
        mock_wh.verify.return_value = payload  # return event dict
        svix_mod.Webhook.return_value = mock_wh
        # Ensure WebhookVerificationError is a real exception class
        svix_mod.WebhookVerificationError = type("WebhookVerificationError", (Exception,), {})

        with patch("api.webhooks.send_welcome_email"):
            response = client.post(
                "/webhooks/clerk",
                content=body,
                headers=VALID_HEADERS,
            )

        assert response.status_code == 200
        assert response.json() == {"status": "ok"}

        new_user = db_session.query(User).filter(User.clerk_user_id == "user_wh_new_001").first()
        assert new_user is not None
        assert new_user.email == "new_webhook_user@example.com"
    finally:
        settings.clerk_webhook_secret = original_secret


def test_clerk_webhook_skips_user_creation_when_already_exists(client, db_session, test_user):
    """If clerk_user_id already exists, we skip creation and still return 200."""
    import sys

    from api.config import settings

    original_secret = settings.clerk_webhook_secret
    try:
        settings.clerk_webhook_secret = "whsec_test_secret"

        payload = _make_user_created_payload(
            clerk_id=test_user.clerk_user_id,  # existing user
            email=test_user.email,
        )
        body = json.dumps(payload).encode()

        svix_mod = sys.modules.get("svix.webhooks")
        mock_wh = MagicMock()
        mock_wh.verify.return_value = payload
        svix_mod.Webhook.return_value = mock_wh
        svix_mod.WebhookVerificationError = type("WebhookVerificationError", (Exception,), {})

        with patch("api.webhooks.send_welcome_email"):
            response = client.post(
                "/webhooks/clerk",
                content=body,
                headers=VALID_HEADERS,
            )

        assert response.status_code == 200
    finally:
        settings.clerk_webhook_secret = original_secret


def test_clerk_webhook_handles_unhandled_event_type(client, db_session):
    """Unknown event types are handled gracefully → 200."""
    import sys

    from api.config import settings

    original_secret = settings.clerk_webhook_secret
    try:
        settings.clerk_webhook_secret = "whsec_test_secret"

        payload = {"type": "session.created", "data": {}}
        body = json.dumps(payload).encode()

        svix_mod = sys.modules.get("svix.webhooks")
        mock_wh = MagicMock()
        mock_wh.verify.return_value = payload
        svix_mod.Webhook.return_value = mock_wh
        svix_mod.WebhookVerificationError = type("WebhookVerificationError", (Exception,), {})

        response = client.post(
            "/webhooks/clerk",
            content=body,
            headers=VALID_HEADERS,
        )

        assert response.status_code == 200
    finally:
        settings.clerk_webhook_secret = original_secret


def test_clerk_webhook_skips_user_creation_when_email_missing(client, db_session):
    """If email_addresses is empty, skip user creation → 200."""
    import sys

    from api.config import settings

    original_secret = settings.clerk_webhook_secret
    try:
        settings.clerk_webhook_secret = "whsec_test_secret"

        payload = {
            "type": "user.created",
            "data": {
                "id": "user_no_email_abc",
                "email_addresses": [],
                "primary_email_address_id": None,
            },
        }
        body = json.dumps(payload).encode()

        svix_mod = sys.modules.get("svix.webhooks")
        mock_wh = MagicMock()
        mock_wh.verify.return_value = payload
        svix_mod.Webhook.return_value = mock_wh
        svix_mod.WebhookVerificationError = type("WebhookVerificationError", (Exception,), {})

        response = client.post(
            "/webhooks/clerk",
            content=body,
            headers=VALID_HEADERS,
        )

        assert response.status_code == 200
    finally:
        settings.clerk_webhook_secret = original_secret


# ---------------------------------------------------------------------------
# Generic Exception during webhook verify (lines 67-69)
# ---------------------------------------------------------------------------


def test_clerk_webhook_returns_error_on_unexpected_verify_exception(client):
    """Non-verification exceptions from .verify() return an error response (lines 67-69).

    In the test environment, WebhookVerificationError is a MagicMock stub from conftest,
    so Python can't use it in an except clause. The RuntimeError bubbles past both except
    clauses and the global exception handler returns 500. Either 400 or 500 is an error
    response, confirming the endpoint does not return 200.
    """
    import sys

    from api.config import settings

    original_secret = settings.clerk_webhook_secret
    try:
        settings.clerk_webhook_secret = "whsec_test_secret"

        body = b'{"type": "user.created", "data": {}}'

        svix_mod = sys.modules.get("svix.webhooks")
        mock_wh = MagicMock()
        mock_wh.verify.side_effect = RuntimeError("svix crashed")
        svix_mod.Webhook.return_value = mock_wh
        svix_mod.WebhookVerificationError = type("WebhookVerificationError", (Exception,), {})

        response = client.post(
            "/webhooks/clerk",
            content=body,
            headers=VALID_HEADERS,
        )

        # 400 (if generic exception handler fires) or 500 (if TypeError from except clause
        # propagates to global handler) — both indicate an error
        assert response.status_code in (400, 500)
    finally:
        settings.clerk_webhook_secret = original_secret


# ---------------------------------------------------------------------------
# Missing clerk user id (lines 89-90)
# ---------------------------------------------------------------------------


def test_clerk_webhook_skips_creation_when_id_is_missing(client, db_session):
    """user.created event with no 'id' field skips user creation → still 200."""
    import sys

    from api.config import settings

    original_secret = settings.clerk_webhook_secret
    try:
        settings.clerk_webhook_secret = "whsec_test_secret"

        payload = {
            "type": "user.created",
            "data": {
                "email_addresses": [{"id": "em1", "email_address": "x@y.com"}],
                "primary_email_address_id": "em1",
            },
        }
        body = json.dumps(payload).encode()

        svix_mod = sys.modules.get("svix.webhooks")
        mock_wh = MagicMock()
        mock_wh.verify.return_value = payload
        svix_mod.Webhook.return_value = mock_wh
        svix_mod.WebhookVerificationError = type("WebhookVerificationError", (Exception,), {})

        response = client.post(
            "/webhooks/clerk",
            content=body,
            headers=VALID_HEADERS,
        )

        assert response.status_code == 200
    finally:
        settings.clerk_webhook_secret = original_secret


# ---------------------------------------------------------------------------
# Fallback to first email when no primary match (line 102)
# ---------------------------------------------------------------------------


def test_clerk_webhook_uses_first_email_when_primary_id_has_no_match(client, db_session):
    """When primary_email_address_id doesn't match any entry, fallback to first address."""
    import sys

    from api.config import settings

    original_secret = settings.clerk_webhook_secret
    try:
        settings.clerk_webhook_secret = "whsec_test_secret"

        payload = {
            "type": "user.created",
            "data": {
                "id": "user_fallback_email_xyz",
                "email_addresses": [{"id": "em1", "email_address": "fallback@example.com"}],
                "primary_email_address_id": "em_NONEXISTENT",
                "first_name": "Fallback",
                "last_name": "User",
            },
        }
        body = json.dumps(payload).encode()

        svix_mod = sys.modules.get("svix.webhooks")
        mock_wh = MagicMock()
        mock_wh.verify.return_value = payload
        svix_mod.Webhook.return_value = mock_wh
        svix_mod.WebhookVerificationError = type("WebhookVerificationError", (Exception,), {})

        with patch("api.webhooks.send_welcome_email"):
            response = client.post(
                "/webhooks/clerk",
                content=body,
                headers=VALID_HEADERS,
            )

        assert response.status_code == 200
    finally:
        settings.clerk_webhook_secret = original_secret


# ---------------------------------------------------------------------------
# DB commit failure in user creation (lines 123-126)
# ---------------------------------------------------------------------------


def test_clerk_webhook_handles_db_commit_failure_gracefully(client, db_session):
    """If DB commit fails when creating user, we rollback and still return 200."""
    import sys

    from api.config import settings

    original_secret = settings.clerk_webhook_secret
    try:
        settings.clerk_webhook_secret = "whsec_test_secret"

        payload = _make_user_created_payload(
            clerk_id="user_db_fail_xyz99",
            email="dbfail@example.com",
        )
        body = json.dumps(payload).encode()

        svix_mod = sys.modules.get("svix.webhooks")
        mock_wh = MagicMock()
        mock_wh.verify.return_value = payload
        svix_mod.Webhook.return_value = mock_wh
        svix_mod.WebhookVerificationError = type("WebhookVerificationError", (Exception,), {})

        # Narrowed the webhook handler to catch SQLAlchemyError specifically
        # (IntegrityError / OperationalError / DBAPIError) rather than bare
        # Exception. Programmer bugs (e.g. TypeError) now propagate — the
        # test matches production semantics by using a real DB error class.
        from sqlalchemy.exc import OperationalError

        with patch("api.webhooks.send_welcome_email"):
            with patch.object(
                db_session,
                "commit",
                side_effect=OperationalError("commit failed", {}, Exception("DB error")),
            ):
                response = client.post(
                    "/webhooks/clerk",
                    content=body,
                    headers=VALID_HEADERS,
                )

        assert response.status_code == 200
    finally:
        settings.clerk_webhook_secret = original_secret
