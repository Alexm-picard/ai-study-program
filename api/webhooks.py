"""Webhook handlers for Clerk and Stripe.

Clerk webhooks:
  - user.created → create user record + send welcome email

Stripe webhooks:
  - checkout.session.completed  → upgrade user subscription tier
  - customer.subscription.deleted → downgrade user to FREE tier

The raw request body is used for signature verification — do NOT parse it
with FastAPI's JSON body parsing before passing to the verification helpers.
"""

import logging

import stripe
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session
from svix.webhooks import Webhook, WebhookVerificationError

from api.config import settings
from models.database import get_db
from models.user import User, SubscriptionTier
from services.email_service import send_welcome_email, send_subscription_confirmation_email
from services.analytics import track_subscription_changed

# FIX: Import uuid for user record creation in clerk_webhook handler.

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhooks", tags=["webhooks"])

stripe.api_key = settings.stripe_secret_key


# Map Stripe price IDs → SubscriptionTier enum values
def _price_id_to_tier(price_id: str) -> SubscriptionTier:
    """Resolve a Stripe price ID to the corresponding SubscriptionTier."""
    if price_id == settings.stripe_price_id_premium:
        return SubscriptionTier.PREMIUM
    if price_id == settings.stripe_price_id_enterprise:
        return SubscriptionTier.ENTERPRISE
    # Unknown price — default to PREMIUM as a safe fallback
    logger.warning("Unknown Stripe price ID '%s'; defaulting to PREMIUM", price_id)
    return SubscriptionTier.PREMIUM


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

    # Collect Svix signature headers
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
    """Handle user.created Clerk event.

    FIX: This function now creates the user record in the database.
    Previously it only sent a welcome email, meaning no Clerk user could
    ever authenticate (get_current_user returns 401 for unknown users).
    """
    clerk_user_id: str = data.get("id", "")
    if not clerk_user_id:
        logger.error("Clerk user.created event missing 'id' field; cannot create user record")
        return

    # Extract primary email address from Clerk payload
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

    # Avoid duplicate creation if webhook is delivered more than once.
    # FIX: Lookup by clerk_user_id (not user_id which is a UUID column).
    existing = db.query(User).filter(User.clerk_user_id == clerk_user_id).first()
    if existing:
        logger.info("User %s already exists in DB; skipping creation", clerk_user_id)
    else:
        new_user = User(
            # user_id is a UUID PK generated by the DB default; clerk_user_id
            # holds the Clerk string ID used for all authentication lookups.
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


@router.post("/stripe", status_code=status.HTTP_200_OK)
async def stripe_webhook(
    request: Request,
    stripe_signature: str = Header(None, alias="stripe-signature"),
    db: Session = Depends(get_db),
) -> dict:
    """
    Receive and process Stripe webhook events.

    Verifies the webhook signature using STRIPE_WEBHOOK_SECRET, then
    dispatches to the appropriate handler based on event type.
    """
    payload = await request.body()

    if not stripe_signature:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing Stripe-Signature header",
        )

    if not settings.stripe_webhook_secret:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="STRIPE_WEBHOOK_SECRET is not configured",
        )

    try:
        event = stripe.Webhook.construct_event(
            payload, stripe_signature, settings.stripe_webhook_secret
        )
    except stripe.SignatureVerificationError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Stripe webhook signature",
        )
    except Exception as exc:
        logger.exception("Stripe webhook processing error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Webhook processing error",
        )

    event_type: str = event["type"]
    logger.info("Received Stripe webhook event: %s (id=%s)", event_type, event["id"])

    if event_type == "checkout.session.completed":
        _handle_checkout_completed(event["data"]["object"], db)
    elif event_type == "customer.subscription.deleted":
        _handle_subscription_deleted(event["data"]["object"], db)
    else:
        logger.debug("Unhandled Stripe event type: %s", event_type)

    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Event handlers
# ---------------------------------------------------------------------------


def _handle_checkout_completed(session: dict, db: Session) -> None:
    """
    Handle checkout.session.completed.

    Updates the user's stripe_customer_id and subscription_tier based on
    the price ID attached to the completed checkout session.
    """
    customer_id: str = session.get("customer", "")
    subscription_id: str = session.get("subscription", "")
    metadata: dict = session.get("metadata", {})

    # Determine the tier from metadata (set when creating the checkout session)
    tier_name: str = metadata.get("tier", "")
    new_tier: SubscriptionTier | None = None

    if tier_name in (SubscriptionTier.PREMIUM, SubscriptionTier.ENTERPRISE):
        new_tier = SubscriptionTier(tier_name)
    else:
        # Fall back to resolving via the subscription's price ID
        if subscription_id:
            try:
                subscription = stripe.Subscription.retrieve(subscription_id)
                price_id = subscription["items"]["data"][0]["price"]["id"]
                new_tier = _price_id_to_tier(price_id)
            except Exception as exc:
                logger.error("Failed to retrieve subscription %s: %s", subscription_id, exc)
                return

    if not new_tier:
        logger.warning("Could not determine tier for checkout session %s", session.get("id"))
        return

    # Find user by stripe_customer_id or by user_id in metadata
    user = _find_user(customer_id, metadata.get("user_id"), db)
    if not user:
        logger.error(
            "No user found for customer_id=%s user_id=%s",
            customer_id,
            metadata.get("user_id"),
        )
        return

    user.stripe_customer_id = customer_id
    user.subscription_tier = new_tier
    db.commit()

    logger.info(
        "Updated user %s: stripe_customer_id=%s subscription_tier=%s",
        user.user_id,
        customer_id,
        new_tier,
    )

    # Track subscription change in PostHog
    track_subscription_changed(
        user_id=str(user.user_id),
        new_tier=new_tier.value,
    )

    # Send subscription confirmation email (non-blocking)
    send_subscription_confirmation_email(user.email, new_tier.value)


def _handle_subscription_deleted(subscription: dict, db: Session) -> None:
    """
    Handle customer.subscription.deleted.

    Downgrades the user's subscription_tier to FREE.
    """
    customer_id: str = subscription.get("customer", "")

    user = db.query(User).filter(User.stripe_customer_id == customer_id).first()
    if not user:
        logger.warning("No user found for customer_id=%s on subscription deletion", customer_id)
        return

    user.subscription_tier = SubscriptionTier.FREE
    db.commit()

    logger.info("Downgraded user %s to FREE (subscription deleted)", user.user_id)

    # Track subscription change in PostHog
    track_subscription_changed(
        user_id=str(user.user_id),
        new_tier=SubscriptionTier.FREE.value,
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _find_user(customer_id: str, user_id_str: str | None, db: Session) -> User | None:
    """Look up a user by Stripe customer ID, falling back to clerk_user_id."""
    if customer_id:
        user = db.query(User).filter(User.stripe_customer_id == customer_id).first()
        if user:
            return user

    if user_id_str:
        # FIX: Previously filtered by User.user_id == user_id_str which fails
        # when user_id_str is a Clerk ID ("user_xxx") and user_id is a UUID
        # column. Use clerk_user_id for string-based Clerk lookups.
        user = db.query(User).filter(User.clerk_user_id == user_id_str).first()
        return user

    return None
