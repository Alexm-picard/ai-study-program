"""
Tests for api/billing.py — Stripe checkout and portal endpoints.

All Stripe API calls are mocked at the `stripe` module level.
"""

from unittest.mock import MagicMock, patch


# ---------------------------------------------------------------------------
# _get_or_create_stripe_customer helper
# ---------------------------------------------------------------------------


def test_get_or_create_stripe_customer_returns_existing_id(db_session, test_user):
    from api.billing import _get_or_create_stripe_customer

    test_user.stripe_customer_id = "cus_existing_123"
    db_session.commit()

    result = _get_or_create_stripe_customer(test_user, db_session)
    assert result == "cus_existing_123"


def test_get_or_create_stripe_customer_creates_new_customer_when_none(db_session, test_user):
    from api.billing import _get_or_create_stripe_customer

    test_user.stripe_customer_id = None
    db_session.commit()

    mock_customer = MagicMock()
    mock_customer.id = "cus_new_456"

    with patch("api.billing.stripe.Customer.create", return_value=mock_customer):
        result = _get_or_create_stripe_customer(test_user, db_session)

    assert result == "cus_new_456"
    assert test_user.stripe_customer_id == "cus_new_456"


# ---------------------------------------------------------------------------
# POST /billing/checkout
# ---------------------------------------------------------------------------


def test_checkout_returns_400_when_price_not_configured(client):
    """If no price ID is set for the tier, return 400."""
    from api.config import settings

    original_premium = settings.stripe_price_id_premium
    try:
        settings.stripe_price_id_premium = ""
        # Rebuild tier map — we need to reload it
        import api.billing as billing_mod

        original_map = billing_mod._TIER_PRICE_MAP.copy()
        billing_mod._TIER_PRICE_MAP["PREMIUM"] = ""

        response = client.post(
            "/billing/checkout",
            json={"tier": "PREMIUM"},
        )
        assert response.status_code == 400
        assert "No Stripe price configured" in response.json()["detail"]
    finally:
        settings.stripe_price_id_premium = original_premium
        billing_mod._TIER_PRICE_MAP.update(original_map)


def test_checkout_returns_checkout_url_on_success(client, db_session, test_user):
    from api.config import settings

    original_premium = settings.stripe_price_id_premium
    try:
        settings.stripe_price_id_premium = "price_test_123"

        import api.billing as billing_mod

        billing_mod._TIER_PRICE_MAP["PREMIUM"] = "price_test_123"

        mock_customer = MagicMock()
        mock_customer.id = "cus_abc"

        mock_session = MagicMock()
        mock_session.url = "https://checkout.stripe.com/pay/cs_test_abc"

        with (
            patch("api.billing.stripe.Customer.create", return_value=mock_customer),
            patch("api.billing.stripe.checkout.Session.create", return_value=mock_session),
        ):
            response = client.post(
                "/billing/checkout",
                json={"tier": "PREMIUM"},
            )

        assert response.status_code == 200
        assert response.json()["checkout_url"] == "https://checkout.stripe.com/pay/cs_test_abc"
    finally:
        settings.stripe_price_id_premium = original_premium


def test_checkout_returns_502_when_stripe_raises_error(client, db_session, test_user):
    from api.config import settings

    original_premium = settings.stripe_price_id_premium
    try:
        settings.stripe_price_id_premium = "price_test_abc"

        import api.billing as billing_mod

        billing_mod._TIER_PRICE_MAP["PREMIUM"] = "price_test_abc"

        mock_customer = MagicMock()
        mock_customer.id = "cus_xyz"

        # Create a real exception class that inherits from the mock's StripeError
        # Since stripe is stubbed as a MagicMock, StripeError is also a MagicMock.
        # We raise a subclass so `except stripe.StripeError` can catch it.
        import api.billing as billing_api_mod

        class FakeStripeError(Exception):
            user_message = "Card declined"

        with (
            patch("api.billing.stripe.Customer.create", return_value=mock_customer),
            patch(
                "api.billing.stripe.checkout.Session.create",
                side_effect=FakeStripeError("Card declined"),
            ),
            patch.object(billing_api_mod.stripe, "StripeError", FakeStripeError),
        ):
            response = client.post(
                "/billing/checkout",
                json={"tier": "PREMIUM"},
            )

        assert response.status_code == 502
    finally:
        settings.stripe_price_id_premium = original_premium


# ---------------------------------------------------------------------------
# POST /billing/portal
# ---------------------------------------------------------------------------


def test_portal_returns_portal_url_on_success(client, db_session, test_user):
    mock_customer = MagicMock()
    mock_customer.id = "cus_portal_user"

    mock_portal = MagicMock()
    mock_portal.url = "https://billing.stripe.com/p/session_test"

    with (
        patch("api.billing.stripe.Customer.create", return_value=mock_customer),
        patch("api.billing.stripe.billing_portal.Session.create", return_value=mock_portal),
    ):
        response = client.post("/billing/portal")

    assert response.status_code == 200
    assert response.json()["portal_url"] == "https://billing.stripe.com/p/session_test"


def test_portal_returns_502_when_stripe_raises_error(client, db_session, test_user):
    import api.billing as billing_api_mod

    mock_customer = MagicMock()
    mock_customer.id = "cus_err"

    class FakeStripeError(Exception):
        user_message = "Service unavailable"

    with (
        patch("api.billing.stripe.Customer.create", return_value=mock_customer),
        patch(
            "api.billing.stripe.billing_portal.Session.create",
            side_effect=FakeStripeError("Service unavailable"),
        ),
        patch.object(billing_api_mod.stripe, "StripeError", FakeStripeError),
    ):
        response = client.post("/billing/portal")

    assert response.status_code == 502


def test_portal_reuses_existing_customer_id(client, db_session, test_user):
    """When stripe_customer_id is already set, Customer.create should not be called."""
    test_user.stripe_customer_id = "cus_already_set"
    db_session.commit()

    mock_portal = MagicMock()
    mock_portal.url = "https://billing.stripe.com/p/reuse"

    with (
        patch("api.billing.stripe.Customer.create") as mock_create,
        patch("api.billing.stripe.billing_portal.Session.create", return_value=mock_portal),
    ):
        response = client.post("/billing/portal")

    assert response.status_code == 200
    mock_create.assert_not_called()
