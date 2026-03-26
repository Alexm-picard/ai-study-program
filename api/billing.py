"""Stripe billing endpoints for subscription management.

# ---------------------------------------------------------------------------
# MANUAL DASHBOARD SETUP (Task 7.2)
# ---------------------------------------------------------------------------
# Before using these endpoints you must create the following in the Stripe
# dashboard (https://dashboard.stripe.com) — use Test Mode for development.
#
# Products & Prices
# -----------------
# 1. FREE tier   — no Stripe product needed (default tier, no charge)
# 2. PREMIUM tier
#    - Create a Product named "AI Study Platform Premium"
#    - Add a recurring Price (e.g. $9.99/month)
#    - Copy the Price ID (price_xxx) → set as STRIPE_PRICE_ID_PREMIUM in .env
# 3. ENTERPRISE tier
#    - Create a Product named "AI Study Platform Enterprise"
#    - Add a recurring Price (e.g. $49.99/month)
#    - Copy the Price ID (price_xxx) → set as STRIPE_PRICE_ID_ENTERPRISE in .env
#
# Webhook
# -------
# - In Stripe Dashboard → Developers → Webhooks → Add endpoint
# - Endpoint URL: https://<your-domain>/webhooks/stripe
# - Events to listen for:
#     checkout.session.completed
#     customer.subscription.deleted
# - Copy the Signing Secret (whsec_xxx) → set as STRIPE_WEBHOOK_SECRET in .env
#
# Required environment variables
# --------------------------------
# STRIPE_SECRET_KEY        — sk_test_xxx  (Stripe secret API key)
# STRIPE_PUBLISHABLE_KEY   — pk_test_xxx  (Stripe publishable key, frontend)
# STRIPE_WEBHOOK_SECRET    — whsec_xxx    (Webhook signing secret)
# STRIPE_PRICE_ID_PREMIUM  — price_xxx    (Premium tier recurring price ID)
# STRIPE_PRICE_ID_ENTERPRISE — price_xxx  (Enterprise tier recurring price ID)
# ---------------------------------------------------------------------------
"""

from typing import Literal

import stripe
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api.auth import get_current_user
from api.config import settings
from models.database import get_db
from models.user import User

router = APIRouter(prefix="/billing", tags=["billing"])

# Configure Stripe with the secret key
stripe.api_key = settings.stripe_secret_key

# Map tier names to Stripe price IDs from config
_TIER_PRICE_MAP: dict[str, str] = {
    "PREMIUM": settings.stripe_price_id_premium,
    "ENTERPRISE": settings.stripe_price_id_enterprise,
}


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------


class CheckoutRequest(BaseModel):
    tier: Literal["PREMIUM", "ENTERPRISE"]
    success_url: str = "https://yourdomain.com/billing/success"
    cancel_url: str = "https://yourdomain.com/billing/cancel"


class CheckoutResponse(BaseModel):
    checkout_url: str


class PortalResponse(BaseModel):
    portal_url: str


# ---------------------------------------------------------------------------
# Helper: get or create a Stripe customer for the authenticated user
# ---------------------------------------------------------------------------


def _get_or_create_stripe_customer(user: User, db: Session) -> str:
    """Return the user's Stripe customer ID, creating one if needed."""
    if user.stripe_customer_id:
        return user.stripe_customer_id

    customer = stripe.Customer.create(
        email=user.email,
        metadata={"user_id": str(user.user_id)},
    )
    user.stripe_customer_id = customer.id
    db.commit()
    return customer.id


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post("/checkout", response_model=CheckoutResponse)
async def create_checkout_session(
    body: CheckoutRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CheckoutResponse:
    """
    Create a Stripe Checkout session for upgrading to PREMIUM or ENTERPRISE.

    Returns a one-time checkout URL that the frontend should redirect the user to.
    After payment, Stripe fires a `checkout.session.completed` webhook which
    updates the user's subscription_tier in the database.
    """
    price_id = _TIER_PRICE_MAP.get(body.tier)
    if not price_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No Stripe price configured for tier '{body.tier}'. "
            "Set STRIPE_PRICE_ID_PREMIUM / STRIPE_PRICE_ID_ENTERPRISE in .env.",
        )

    customer_id = _get_or_create_stripe_customer(current_user, db)

    try:
        session = stripe.checkout.Session.create(
            customer=customer_id,
            mode="subscription",
            line_items=[{"price": price_id, "quantity": 1}],
            success_url=body.success_url,
            cancel_url=body.cancel_url,
            metadata={"user_id": str(current_user.user_id), "tier": body.tier},
        )
    except stripe.StripeError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Stripe error: {exc.user_message or str(exc)}",
        )

    return CheckoutResponse(checkout_url=session.url)


@router.post("/portal", response_model=PortalResponse)
async def create_customer_portal_session(
    return_url: str = "https://yourdomain.com/billing",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PortalResponse:
    """
    Create a Stripe Customer Portal session so the user can manage their
    subscription (upgrade, downgrade, cancel, update payment method).

    Returns a portal URL that the frontend should redirect the user to.
    """
    customer_id = _get_or_create_stripe_customer(current_user, db)

    try:
        portal_session = stripe.billing_portal.Session.create(
            customer=customer_id,
            return_url=return_url,
        )
    except stripe.StripeError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Stripe error: {exc.user_message or str(exc)}",
        )

    return PortalResponse(portal_url=portal_session.url)
