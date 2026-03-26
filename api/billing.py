"""PayPal billing endpoints for subscription management.

# ---------------------------------------------------------------------------
# MANUAL DASHBOARD SETUP
# ---------------------------------------------------------------------------
# Before using these endpoints create the following in the PayPal dashboard
# (https://developer.paypal.com) — use Sandbox for development.
#
# Products & Plans
# ----------------
# 1. Create a Product in PayPal (Subscriptions → Products → Create product)
# 2. Create a Plan for each tier under that product:
#    - PREMIUM  plan → copy Plan ID (P-xxx) → PAYPAL_PLAN_ID_PREMIUM env var
#    - ENTERPRISE plan → copy Plan ID (P-xxx) → PAYPAL_PLAN_ID_ENTERPRISE env var
#
# Webhook
# -------
# - Dashboard → My Apps → your app → Webhooks → Add webhook
# - URL: https://<your-domain>/webhooks/paypal
# - Events: BILLING.SUBSCRIPTION.ACTIVATED, BILLING.SUBSCRIPTION.CANCELLED,
#           BILLING.SUBSCRIPTION.EXPIRED
# - Copy the Webhook ID → PAYPAL_WEBHOOK_ID env var
#
# Required environment variables
# --------------------------------
# PAYPAL_CLIENT_ID          — from your PayPal app credentials
# PAYPAL_SECRET             — from your PayPal app credentials
# PAYPAL_PLAN_ID_PREMIUM    — P-xxx (recurring plan for Premium tier)
# PAYPAL_PLAN_ID_ENTERPRISE — P-xxx (recurring plan for Enterprise tier)
# PAYPAL_WEBHOOK_ID         — webhook ID from PayPal dashboard
# PAYPAL_ENVIRONMENT        — "sandbox" (default) or "live"
# ---------------------------------------------------------------------------
"""

import logging
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api.auth import get_current_user
from api.config import settings
from models.database import get_db
from models.user import User, SubscriptionTier

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/billing", tags=["billing"])

_TIER_PLAN_MAP = {
    "PREMIUM": lambda: settings.paypal_plan_id_premium,
    "ENTERPRISE": lambda: settings.paypal_plan_id_enterprise,
}


def _paypal_base_url() -> str:
    if settings.paypal_environment == "live":
        return "https://api-m.paypal.com"
    return "https://api-m.sandbox.paypal.com"


async def _get_access_token() -> str:
    """Exchange client credentials for a PayPal access token."""
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(
            f"{_paypal_base_url()}/v1/oauth2/token",
            auth=(settings.paypal_client_id, settings.paypal_secret),
            data={"grant_type": "client_credentials"},
        )
        resp.raise_for_status()
        return resp.json()["access_token"]


class SubscriptionRequest(BaseModel):
    tier: Literal["PREMIUM", "ENTERPRISE"]


class SubscriptionResponse(BaseModel):
    approval_url: str
    subscription_id: str


@router.post("/create-subscription", response_model=SubscriptionResponse)
async def create_subscription(
    body: SubscriptionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SubscriptionResponse:
    """
    Create a PayPal subscription for the given tier.

    Returns an approval_url — redirect the user there so they can authorise
    the subscription on PayPal. After approval PayPal fires a webhook that
    upgrades the user's tier in the database.
    """
    if not settings.paypal_client_id or not settings.paypal_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="PayPal is not configured.",
        )

    plan_id = _TIER_PLAN_MAP.get(body.tier, lambda: "")()
    if not plan_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No PayPal plan configured for tier '{body.tier}'.",
        )

    try:
        token = await _get_access_token()
    except Exception as exc:
        logger.error("Failed to get PayPal access token: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not connect to PayPal.",
        )

    return_base = settings.app_frontend_url or "https://study.alexpicard.info"
    payload = {
        "plan_id": plan_id,
        "subscriber": {"email_address": current_user.email},
        "application_context": {
            "return_url": f"{return_base}/account?paypal_success=true",
            "cancel_url": f"{return_base}/account?paypal_cancelled=true",
            "user_action": "SUBSCRIBE_NOW",
            "brand_name": "Kiro Study",
        },
        "custom_id": str(current_user.user_id),
    }

    async with httpx.AsyncClient(timeout=15) as client:
        try:
            resp = await client.post(
                f"{_paypal_base_url()}/v1/billing/subscriptions",
                headers={"Authorization": f"Bearer {token}"},
                json=payload,
            )
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            logger.error("PayPal create subscription error: %s — %s", exc, exc.response.text)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to create PayPal subscription.",
            )

    data = resp.json()
    approval_url = next(
        (link["href"] for link in data.get("links", []) if link["rel"] == "approve"),
        None,
    )
    if not approval_url:
        logger.error("PayPal response missing approval link: %s", data)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="PayPal did not return an approval URL.",
        )

    # Store the subscription ID so the webhook can look up the user
    current_user.paypal_subscription_id = data["id"]
    db.commit()

    return SubscriptionResponse(approval_url=approval_url, subscription_id=data["id"])


@router.post("/cancel-subscription", status_code=status.HTTP_200_OK)
async def cancel_subscription(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Cancel the current user's PayPal subscription and downgrade to FREE."""
    if not current_user.paypal_subscription_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active subscription found.",
        )

    try:
        token = await _get_access_token()
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                f"{_paypal_base_url()}/v1/billing/subscriptions"
                f"/{current_user.paypal_subscription_id}/cancel",
                headers={"Authorization": f"Bearer {token}"},
                json={"reason": "User requested cancellation"},
            )
            # 204 = success; 422 = already cancelled — both are acceptable
            if resp.status_code not in (204, 422):
                resp.raise_for_status()
    except Exception as exc:
        logger.error("PayPal cancel subscription error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to cancel PayPal subscription.",
        )

    current_user.subscription_tier = SubscriptionTier.FREE
    current_user.paypal_subscription_id = None
    db.commit()

    return {"status": "cancelled"}
