"""Webhook handlers for Clerk.

Clerk webhooks:
  - user.created -> create user record + send welcome email

The raw request body is used for signature verification -- do NOT parse it
with FastAPI's JSON body parsing before passing to the verification helpers.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from svix.webhooks import Webhook, WebhookVerificationError

from api.config import settings
from models.database import get_db, rls_bypass
from models.user import SubscriptionTier, User
from services.analytics import track_user_signed_up
from services.email_service import send_welcome_email
from services.repositories import UserRepository

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


class WebhookAckResponse(BaseModel):
    """Standard ``{"status": "ok"}`` envelope for webhook acks."""

    status: str = "ok"


@router.post(
    "/clerk",
    response_model=WebhookAckResponse,
    status_code=status.HTTP_200_OK,
)
async def clerk_webhook(request: Request, db: Session = Depends(get_db)) -> WebhookAckResponse:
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

    return WebhookAckResponse(status="ok")


def _handle_clerk_user_created(data: dict, db: Session) -> None:
    """Handle user.created Clerk event -- create DB user record + send welcome email."""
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

    # Pre-auth path: the webhook arrives without request-scoped user
    # identity, so ``users`` queries require RLS bypass for this
    # transaction (migration 0007 FORCES RLS on ``users``). Reads go
    # through UserRepository; the write stays inline so the service
    # owns its own commit boundary.
    repo = UserRepository(db)
    with rls_bypass(db):
        existing = repo.get_by_clerk_id(clerk_user_id)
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
                logger.info(
                    "Created DB user record for Clerk user %s (%s)", clerk_user_id, user_email
                )
            except SQLAlchemyError as exc:
                # IntegrityError (duplicate), OperationalError (pool exhaustion),
                # etc. Narrow enough to exclude TypeError/ValueError which would
                # be programmer bugs worth propagating.
                db.rollback()
                logger.error("Failed to create DB user for Clerk user %s: %s", clerk_user_id, exc)
                return

    first_name = data.get("first_name") or ""
    last_name = data.get("last_name") or ""
    user_name = f"{first_name} {last_name}".strip() or user_email
    send_welcome_email(user_email, user_name)
    track_user_signed_up(user_id=clerk_user_id)
