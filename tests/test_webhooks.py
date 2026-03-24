"""
Tests for api/webhooks.py — Clerk and Stripe webhook handlers.

Svix and Stripe signature verification are mocked at the module level so
no real cryptographic operations are needed.
"""

import json
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.config import settings
from models.database import get_db
from models.user import User, SubscriptionTier


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def webhook_client(db_session):
    """TestClient with only db override — webhooks have their own auth."""

    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.pop(get_db, None)


# ---------------------------------------------------------------------------
# Clerk webhook — /webhooks/clerk
# ---------------------------------------------------------------------------

_CLERK_HEADERS = {
    "svix-id": "msg_test",
    "svix-timestamp": "1234567890",
    "svix-signature": "v1,fakesig",
}


def _clerk_payload(event_type: str, data: dict) -> bytes:
    return json.dumps({"type": event_type, "data": data}).encode()


def test_clerk_webhook_returns_500_when_secret_not_configured(webhook_client):
    original = settings.clerk_webhook_secret
    try:
        settings.clerk_webhook_secret = ""
        response = webhook_client.post(
            "/webhooks/clerk",
            content=_clerk_payload("user.created", {}),
            headers=_CLERK_HEADERS,
        )
        assert response.status_code == 500
        assert "CLERK_WEBHOOK_SECRET" in response.json()["detail"]
    finally:
        settings.clerk_webhook_secret = original


def test_clerk_webhook_returns_400_when_svix_headers_missing(webhook_client):
    original = settings.clerk_webhook_secret
    try:
        settings.clerk_webhook_secret = "whsec_test"
        response = webhook_client.post(
            "/webhooks/clerk",
            content=_clerk_payload("user.created", {}),
            # No svix headers
        )
        assert response.status_code == 400
        assert "Svix" in response.json()["detail"]
    finally:
        settings.clerk_webhook_secret = original


def test_clerk_webhook_returns_400_when_signature_invalid(webhook_client):
    original = settings.clerk_webhook_secret
    try:
        settings.clerk_webhook_secret = "whsec_test"

        # Create a real exception that the except clause can catch.
        # WebhookVerificationError is a stub MagicMock in conftest; we need a real
        # subclass that isinstance-checks work with.
        class FakeWebhookVerificationError(Exception):
            pass

        import api.webhooks as webhooks_mod

        with (
            patch("api.webhooks.Webhook") as mock_wh_cls,
            patch.object(webhooks_mod, "WebhookVerificationError", FakeWebhookVerificationError),
        ):
            mock_wh = MagicMock()
            mock_wh.verify.side_effect = FakeWebhookVerificationError("bad sig")
            mock_wh_cls.return_value = mock_wh

            response = webhook_client.post(
                "/webhooks/clerk",
                content=_clerk_payload("user.created", {}),
                headers=_CLERK_HEADERS,
            )
        assert response.status_code == 400
        assert "signature" in response.json()["detail"].lower()
    finally:
        settings.clerk_webhook_secret = original


def _mock_verify_clerk(event_type: str, data: dict):
    """Return a patcher that makes Webhook.verify return the given event."""
    event = {"type": event_type, "data": data}
    mock_wh = MagicMock()
    mock_wh.verify.return_value = event
    mock_wh_cls = MagicMock(return_value=mock_wh)
    return patch("api.webhooks.Webhook", mock_wh_cls)


def test_clerk_webhook_creates_user_on_user_created(webhook_client, db_session):
    original = settings.clerk_webhook_secret
    try:
        settings.clerk_webhook_secret = "whsec_test"

        user_data = {
            "id": "clerk_new_webhook_user",
            "email_addresses": [{"id": "ea1", "email_address": "new@example.com"}],
            "primary_email_address_id": "ea1",
            "first_name": "New",
            "last_name": "User",
        }

        with (
            _mock_verify_clerk("user.created", user_data),
            patch("api.webhooks.send_welcome_email") as mock_email,
        ):
            response = webhook_client.post(
                "/webhooks/clerk",
                content=_clerk_payload("user.created", user_data),
                headers=_CLERK_HEADERS,
            )

        assert response.status_code == 200
        assert response.json() == {"status": "ok"}

        user = db_session.query(User).filter(User.clerk_user_id == "clerk_new_webhook_user").first()
        assert user is not None
        assert user.email == "new@example.com"
        mock_email.assert_called_once_with("new@example.com", "New User")
    finally:
        settings.clerk_webhook_secret = original


def test_clerk_webhook_skips_duplicate_user_creation(webhook_client, db_session, test_user):
    original = settings.clerk_webhook_secret
    try:
        settings.clerk_webhook_secret = "whsec_test"

        # test_user already has clerk_user_id = "user_test_clerk_123"
        user_data = {
            "id": test_user.clerk_user_id,
            "email_addresses": [{"id": "ea1", "email_address": test_user.email}],
            "primary_email_address_id": "ea1",
        }

        with (
            _mock_verify_clerk("user.created", user_data),
            patch("api.webhooks.send_welcome_email"),
        ):
            response = webhook_client.post(
                "/webhooks/clerk",
                content=_clerk_payload("user.created", user_data),
                headers=_CLERK_HEADERS,
            )

        assert response.status_code == 200
        # Should not create a second user
        count = db_session.query(User).filter(User.clerk_user_id == test_user.clerk_user_id).count()
        assert count == 1
    finally:
        settings.clerk_webhook_secret = original


def test_clerk_webhook_handles_unhandled_event_type(webhook_client):
    original = settings.clerk_webhook_secret
    try:
        settings.clerk_webhook_secret = "whsec_test"

        with _mock_verify_clerk("user.deleted", {"id": "clerk_del_user"}):
            response = webhook_client.post(
                "/webhooks/clerk",
                content=_clerk_payload("user.deleted", {}),
                headers=_CLERK_HEADERS,
            )

        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
    finally:
        settings.clerk_webhook_secret = original


def test_handle_clerk_user_created_skips_when_no_email(webhook_client, db_session):
    from api.webhooks import _handle_clerk_user_created

    data = {
        "id": "clerk_no_email_user",
        "email_addresses": [],
        "primary_email_address_id": None,
    }
    _handle_clerk_user_created(data, db_session)

    user = db_session.query(User).filter(User.clerk_user_id == "clerk_no_email_user").first()
    assert user is None


def test_handle_clerk_user_created_skips_when_no_id(webhook_client, db_session):
    from api.webhooks import _handle_clerk_user_created

    data = {"id": "", "email_addresses": [], "primary_email_address_id": None}
    _handle_clerk_user_created(data, db_session)
    # No exception raised, nothing committed


def test_handle_clerk_user_created_uses_first_email_when_no_primary(db_session):
    from api.webhooks import _handle_clerk_user_created

    data = {
        "id": "clerk_no_primary",
        "email_addresses": [
            {"id": "ea99", "email_address": "fallback@example.com"},
        ],
        "primary_email_address_id": "ea_nonexistent",
    }

    with patch("api.webhooks.send_welcome_email"):
        _handle_clerk_user_created(data, db_session)

    user = db_session.query(User).filter(User.clerk_user_id == "clerk_no_primary").first()
    assert user is not None
    assert user.email == "fallback@example.com"


# ---------------------------------------------------------------------------
# Stripe webhook — /webhooks/stripe
# ---------------------------------------------------------------------------


def test_stripe_webhook_returns_400_when_no_signature_header(webhook_client):
    response = webhook_client.post(
        "/webhooks/stripe",
        content=b"{}",
    )
    assert response.status_code == 400
    assert "Stripe-Signature" in response.json()["detail"]


def test_stripe_webhook_returns_500_when_secret_not_configured(webhook_client):
    original = settings.stripe_webhook_secret
    try:
        settings.stripe_webhook_secret = ""
        response = webhook_client.post(
            "/webhooks/stripe",
            content=b"{}",
            headers={"stripe-signature": "t=1,v1=fakesig"},
        )
        assert response.status_code == 500
        assert "STRIPE_WEBHOOK_SECRET" in response.json()["detail"]
    finally:
        settings.stripe_webhook_secret = original


def test_stripe_webhook_returns_400_when_signature_invalid(webhook_client):
    original = settings.stripe_webhook_secret
    try:
        settings.stripe_webhook_secret = "whsec_stripe_test"

        import api.webhooks as webhooks_mod

        class FakeStripeSignatureError(Exception):
            pass

        with (
            patch(
                "api.webhooks.stripe.Webhook.construct_event",
                side_effect=FakeStripeSignatureError("bad sig"),
            ),
            patch.object(
                webhooks_mod.stripe, "SignatureVerificationError", FakeStripeSignatureError
            ),
        ):
            response = webhook_client.post(
                "/webhooks/stripe",
                content=b"{}",
                headers={"stripe-signature": "t=1,v1=badsig"},
            )
        assert response.status_code == 400
        assert "signature" in response.json()["detail"].lower()
    finally:
        settings.stripe_webhook_secret = original


def _mock_stripe_event(event_type: str, obj: dict):
    event = {"type": event_type, "id": "evt_test", "data": {"object": obj}}
    return patch("api.webhooks.stripe.Webhook.construct_event", return_value=event)


def test_stripe_webhook_handles_checkout_completed_updates_user(
    webhook_client, db_session, test_user
):
    original = settings.stripe_webhook_secret
    original_premium = settings.stripe_price_id_premium
    try:
        settings.stripe_webhook_secret = "whsec_stripe"
        settings.stripe_price_id_premium = "price_premium"

        test_user.stripe_customer_id = None
        db_session.commit()

        session_obj = {
            "customer": "cus_checkout_test",
            "subscription": "",
            "metadata": {
                "tier": "PREMIUM",
                "user_id": str(test_user.clerk_user_id),
            },
        }

        with (
            _mock_stripe_event("checkout.session.completed", session_obj),
            patch("api.webhooks.send_subscription_confirmation_email"),
            patch("api.webhooks.track_subscription_changed"),
        ):
            response = webhook_client.post(
                "/webhooks/stripe",
                content=b"{}",
                headers={"stripe-signature": "t=1,v1=sig"},
            )

        assert response.status_code == 200
        db_session.refresh(test_user)
        assert test_user.subscription_tier == SubscriptionTier.PREMIUM
        assert test_user.stripe_customer_id == "cus_checkout_test"
    finally:
        settings.stripe_webhook_secret = original
        settings.stripe_price_id_premium = original_premium


def test_stripe_webhook_handles_subscription_deleted_downgrades_user(
    webhook_client, db_session, test_user
):
    original = settings.stripe_webhook_secret
    try:
        settings.stripe_webhook_secret = "whsec_stripe"

        test_user.stripe_customer_id = "cus_sub_del"
        test_user.subscription_tier = SubscriptionTier.PREMIUM
        db_session.commit()

        subscription_obj = {"customer": "cus_sub_del"}

        with (
            _mock_stripe_event("customer.subscription.deleted", subscription_obj),
            patch("api.webhooks.track_subscription_changed"),
        ):
            response = webhook_client.post(
                "/webhooks/stripe",
                content=b"{}",
                headers={"stripe-signature": "t=1,v1=sig"},
            )

        assert response.status_code == 200
        db_session.refresh(test_user)
        assert test_user.subscription_tier == SubscriptionTier.FREE
    finally:
        settings.stripe_webhook_secret = original


def test_stripe_webhook_handles_unhandled_event_type(webhook_client):
    original = settings.stripe_webhook_secret
    try:
        settings.stripe_webhook_secret = "whsec_stripe"

        with _mock_stripe_event("payment_intent.succeeded", {}):
            response = webhook_client.post(
                "/webhooks/stripe",
                content=b"{}",
                headers={"stripe-signature": "t=1,v1=sig"},
            )

        assert response.status_code == 200
    finally:
        settings.stripe_webhook_secret = original


# ---------------------------------------------------------------------------
# _price_id_to_tier helper
# ---------------------------------------------------------------------------


def test_price_id_to_tier_returns_premium_for_known_premium_id():
    from api.webhooks import _price_id_to_tier

    original = settings.stripe_price_id_premium
    try:
        settings.stripe_price_id_premium = "price_prem_123"
        result = _price_id_to_tier("price_prem_123")
        assert result == SubscriptionTier.PREMIUM
    finally:
        settings.stripe_price_id_premium = original


def test_price_id_to_tier_returns_enterprise_for_known_enterprise_id():
    from api.webhooks import _price_id_to_tier

    original = settings.stripe_price_id_enterprise
    try:
        settings.stripe_price_id_enterprise = "price_ent_456"
        result = _price_id_to_tier("price_ent_456")
        assert result == SubscriptionTier.ENTERPRISE
    finally:
        settings.stripe_price_id_enterprise = original


def test_price_id_to_tier_defaults_to_premium_for_unknown_price():
    from api.webhooks import _price_id_to_tier

    result = _price_id_to_tier("price_unknown_999")
    assert result == SubscriptionTier.PREMIUM


# ---------------------------------------------------------------------------
# _find_user helper
# ---------------------------------------------------------------------------


def test_find_user_by_stripe_customer_id(db_session, test_user):
    from api.webhooks import _find_user

    test_user.stripe_customer_id = "cus_find_test"
    db_session.commit()

    user = _find_user("cus_find_test", None, db_session)
    assert user is not None
    assert user.user_id == test_user.user_id


def test_find_user_falls_back_to_clerk_user_id(db_session, test_user):
    from api.webhooks import _find_user

    test_user.stripe_customer_id = None
    db_session.commit()

    user = _find_user("", test_user.clerk_user_id, db_session)
    assert user is not None


def test_find_user_returns_none_when_not_found(db_session):
    from api.webhooks import _find_user

    user = _find_user("cus_nonexistent", "user_nonexistent", db_session)
    assert user is None


# ---------------------------------------------------------------------------
# _handle_checkout_completed — tier via subscription lookup
# ---------------------------------------------------------------------------


def test_handle_checkout_completed_looks_up_tier_via_subscription_when_not_in_metadata(
    db_session, test_user
):
    from api.webhooks import _handle_checkout_completed

    original = settings.stripe_price_id_premium
    try:
        settings.stripe_price_id_premium = "price_prem"
        test_user.stripe_customer_id = "cus_subscription_test"
        db_session.commit()

        session_obj = {
            "id": "cs_test",
            "customer": "cus_subscription_test",
            "subscription": "sub_abc",
            "metadata": {},
        }

        mock_subscription = {"items": {"data": [{"price": {"id": "price_prem"}}]}}

        with (
            patch("api.webhooks.stripe.Subscription.retrieve", return_value=mock_subscription),
            patch("api.webhooks.send_subscription_confirmation_email"),
            patch("api.webhooks.track_subscription_changed"),
        ):
            _handle_checkout_completed(session_obj, db_session)

        db_session.refresh(test_user)
        assert test_user.subscription_tier == SubscriptionTier.PREMIUM
    finally:
        settings.stripe_price_id_premium = original
