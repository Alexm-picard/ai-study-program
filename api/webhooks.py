"""Webhook handlers for Clerk and PayPal.

Clerk webhooks:
  - user.created -> create user record + send welcome email

PayPal webhooks:
  - BILLING.SUBSCRIPTION.ACTIVATED  -> upgrade user subscription tier
  - BILLING.SUBSCRIPTION.CANCELLED  -> downgrade user to FREE
  - BILLING.SUBSCRIPTION.EXPIRED    -> downgrade user to FREE

The raw request body is used for signature verification -- do NOT parse it
with FastAPI's JSON body parsing before passing to the verification helpers.
"""

import json
import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from svix.webhooks import Webhook, WebhookVerificationError

from api.config import settings
from models.database import get_db
from models.user import User, SubscriptionTier
from services.analytics import track_subscription_changed
from services.email_service import send_subscription_confirmation_email, send_welcome_email

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


# ---------------------------------------------------------------------------
# Clerk webhook
# ---------------------------------------------------------------------------


@router.post("/clerk", status_code=status.HTTP_200_OK)
async def clerk_webhook(request: Request, db: Session = Depends(get_db)) -> dict:
    """
    Receive and process Clerk webhook events.

    Verifies the webhook signature using CLERK_WEBHOOK_SECRET (Svix), then
    dispatches to the appropriate handler based on event type.
    """
    payload = await request.body()

    if not settings.clerk_webhook_secret:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="CLERK_WEBHOOK_SECRET is not configured",
        )

    svix_id = request.headers.get("svix-id")
    svix_timestamp = request.headers.get("svix-timestamp")
    svix_signature = request.headers.get("svix-signature")

    if not (svix_id and svix_timestamp and svix_signature):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing Svix signature headers",
        )

    try:
        wh = Webhook(settings.clerk_webhook_secret)
        event = wh.verify(
            payload,
            {
                "svix-id": svix_id,
                "svix-timestamp": svix_timestamp,
                "svix-signature": svix_signature,
            },
        )
    except WebhookVerificationError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Clerk webhook signature",
        )
    except Exception as exc:
        logger.exception("Clerk webhook processing error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Webhook processing error",
        )

    event_type: str = event.get("type", "")
    logger.info("Received Clerk webhook event: %s", event_type)

    if event_type == "user.created":
        _handle_clerk_user_created(event.get("data", {}), db)
    else:
        logger.debug("Unhandled Clerk event type: %s", event_type)

    return {"status": "ok"}


def _handle_clerk_user_created(data: dict, db: Session) -> None:
    """Handle user.created Clerk event — create DB user record + send welcome email."""
    clerk_user_id: str = data.get("id", "")
    if not clerk_user_id:
        logger.error("Clerk user.created event missing 'id' field; cannot create user record")
        return

    email_addresses = data.get("email_addresses", [])
    primary_email_id = data.get("primary_email_address_id")

    user_email = ""
    for addr in email_addresses:
        if addr.get("id") == primary_email_id:
            user_email = addr.get("email_address", "")
            break

    if not user_email and email_addresses:
        user_email = email_addresses[0].get("email_address", "")

    if not user_email:
        logger.warning("Clerk user.created event has no email address; skipping user creation")
        return

    existing = db.query(User).filter(User.clerk_user_id == clerk_user_id).first()
    if existing:
        logger.info("User %s already exists in DB; skipping creation", clerk_user_id)
    else:
        new_user = User(
            clerk_user_id=clerk_user_id,
            email=user_email,
            subscription_tier=SubscriptionTier.FREE,
            storage_used=0,
            storage_limit=settings.free_tier_storage_limit,
        )
        db.add(new_user)
        try:
            db.commit()
            logger.info("Created DB user record for Clerk user %s (%s)", clerk_user_id, user_email)
        except Exception as exc:
            db.rollback()
            logger.error("Failed to create DB user for Clerk user %s: %s", clerk_user_id, exc)
            return

    first_name = data.get("first_name") or ""
    last_name = data.get("last_name") or ""
    user_name = f"{first_name} {last_name}".strip() or user_email
    send_welcome_email(user_email, user_name)


# ---------------------------------------------------------------------------
# PayPal webhook
# ---------------------------------------------------------------------------


def _paypal_base_url() -> str:
    if settings.paypal_environment == "live":
        return "https://api-m.paypal.com"
    return "https://api-m.sandbox.paypal.com"


async def _verify_paypal_webhook(request: Request, raw_body: bytes) -> bool:
    """
    Verify the PayPal webhook signature by calling the PayPal verification API.
    Returns True if valid.
    """
    if not settings.paypal_webhook_id:
        logger.warning("PAYPAL_WEBHOOK_ID not set — skipping PayPal webhook verification")
        return True

    # Get access token
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            token_resp = await client.post(
                f"{_paypal_base_url()}/v1/oauth2/token",
                auth=(settings.paypal_client_id, settings.paypal_secret),
                data={"grant_type": "client_credentials"},
            )
            token_resp.raise_for_status()
            access_token = token_resp.json()["access_token"]
    except Exception as exc:
        logger.error("Could not get PayPal token for webhook verification: %s", exc)
        return False

    verification_payload = {
        "auth_algo": request.headers.get("paypal-auth-algo", ""),
        "cert_url": request.headers.get("paypal-cert-url", ""),
        "transmission_id": request.headers.get("paypal-transmission-id", ""),
        "transmission_sig": request.headers.get("paypal-transmission-sig", ""),
        "transmission_time": request.headers.get("paypal-transmission-time", ""),
        "webhook_id": settings.paypal_webhook_id,
        "webhook_event": json.loads(raw_body),
    }

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                f"{_paypal_base_url()}/v1/notifications/verify-webhook-signature",
                headers={"Authorization": f"Bearer {access_token}"},
                json=verification_payload,
            )
            resp.raise_for_status()
            return resp.json().get("verification_status") == "SUCCESS"
    except Exception as exc:
        logger.error("PayPal webhook verification failed: %s", exc)
        return False


@router.post("/paypal", status_code=status.HTTP_200_OK)
async def paypal_webhook(request: Request, db: Session = Depends(get_db)) -> dict:
    """
    Receive and process PayPal webhook events.

    Verifies the signature via the PayPal verification API, then dispatches
    to the appropriate handler based on event_type.
    """
    raw_body = await request.body()

    valid = await _verify_paypal_webhook(request, raw_body)
    if not valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid PayPal webhook signature",
        )

    try:
        event = json.loads(raw_body)
    except json.JSONDecodeError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON body",
        )

    event_type: str = event.get("event_type", "")
    logger.info("Received PayPal webhook event: %s", event_type)

    resource: dict = event.get("resource", {})

    if event_type == "BILLING.SUBSCRIPTION.ACTIVATED":
        _handle_subscription_activated(resource, db)
    elif event_type in ("BILLING.SUBSCRIPTION.CANCELLED", "BILLING.SUBSCRIPTION.EXPIRED"):
        _handle_subscription_ended(resource, db)
    else:
        logger.debug("Unhandled PayPal event type: %s", event_type)

    return {"status": "ok"}


# ---------------------------------------------------------------------------
# PayPal event handlers
# ---------------------------------------------------------------------------


def _plan_id_to_tier(plan_id: str) -> SubscriptionTier:
    """Resolve a PayPal plan ID to the corresponding SubscriptionTier."""
    if plan_id == settings.paypal_plan_id_premium:
        return SubscriptionTier.PREMIUM
    if plan_id == settings.paypal_plan_id_enterprise:
        return SubscriptionTier.ENTERPRISE
    logger.warning("Unknown PayPal plan ID '%s'; defaulting to PREMIUM", plan_id)
    return SubscriptionTier.PREMIUM


def _handle_subscription_activated(resource: dict, db: Session) -> None:
    """
    Handle BILLING.SUBSCRIPTION.ACTIVATED.

    Upgrades the user's subscription_tier based on the plan they subscribed to.
    """
    subscription_id: str = resource.get("id", "")
    plan_id: str = resource.get("plan_id", "")
    custom_id: str = resource.get("custom_id", "")  # user_id set when creating subscription

    user = db.query(User).filter(User.paypal_subscription_id == subscription_id).first()
    if not user and custom_id:
        # Fall back to custom_id (UUID stored on the subscription)
        try:
            from uuid import UUID

            uid = UUID(custom_id)
            user = db.query(User).filter(User.user_id == uid).first()
        except ValueError:
            pass

    if not user:
        logger.error(
            "No user found for subscription_id=%s custom_id=%s", subscription_id, custom_id
        )
        return

    new_tier = _plan_id_to_tier(plan_id)
    user.subscription_tier = new_tier
    user.paypal_subscription_id = subscription_id
    db.commit()

    logger.info("Upgraded user %s to %s (subscription %s)", user.user_id, new_tier, subscription_id)

    track_subscription_changed(user_id=str(user.user_id), new_tier=new_tier.value)
    send_subscription_confirmation_email(user.email, new_tier.value)


def _handle_subscription_ended(resource: dict, db: Session) -> None:
    """
    Handle BILLING.SUBSCRIPTION.CANCELLED and BILLING.SUBSCRIPTION.EXPIRED.

    Downgrades the user's subscription_tier to FREE.
    """
    subscription_id: str = resource.get("id", "")

    user = db.query(User).filter(User.paypal_subscription_id == subscription_id).first()
    if not user:
        logger.warning("No user found for subscription_id=%s on cancellation", subscription_id)
        return

    user.subscription_tier = SubscriptionTier.FREE
    user.paypal_subscription_id = None
    db.commit()

    logger.info("Downgraded user %s to FREE (subscription %s ended)", user.user_id, subscription_id)
    track_subscription_changed(user_id=str(user.user_id), new_tier=SubscriptionTier.FREE.value)
