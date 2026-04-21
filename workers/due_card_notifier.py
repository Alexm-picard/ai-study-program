"""AWS Lambda handler — DynamoDB Streams TTL due-card notifier.

This Lambda is triggered by DynamoDB Streams whenever DynamoDB TTL fires and
removes a row from the ``flashcard_due_schedule`` table.  The removal event
contains the original item, so we can read the user_id and card metadata
without an extra database round-trip.

Architecture:
    DynamoDB TTL fires → DynamoDB Stream (REMOVE event)
    → Lambda (this handler) → query Postgres for user email + due count
    → send review reminder via Resend (email_service.py)

Event format (DynamoDB Streams record):
    {
      "Records": [
        {
          "eventName": "REMOVE",              # TTL deletion
          "dynamodb": {
            "OldImage": {
              "user_id": {"S": "<uuid>"},
              "card_id": {"S": "<uuid>"},
              "question_preview": {"S": "<text>"},
              "due_at": {"N": "<epoch>"}
            }
          }
        }
      ]
    }
"""

import logging
import os
from datetime import datetime, timezone

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def handler(event: dict, context) -> dict:
    """Lambda entry point.

    Processes DynamoDB Stream REMOVE events (TTL expirations) and sends
    a review reminder email to the card's owner.

    Args:
        event: Lambda event payload — DynamoDB Streams event dict.
        context: Lambda context object (unused but required by signature).

    Returns:
        Dict with ``processed`` and ``skipped`` counts.
    """
    processed = 0
    skipped = 0

    for record in event.get("Records", []):
        event_name = record.get("eventName", "")

        # Only process TTL-triggered REMOVE events
        if event_name != "REMOVE":
            skipped += 1
            continue

        try:
            old_image = record["dynamodb"].get("OldImage", {})
            user_id = old_image.get("user_id", {}).get("S", "")
            card_id = old_image.get("card_id", {}).get("S", "")
            question_preview = old_image.get("question_preview", {}).get("S", "")

            if not user_id or not card_id:
                logger.warning("Skipping record with missing user_id or card_id")
                skipped += 1
                continue

            _notify_user(user_id, card_id, question_preview)
            processed += 1

        except Exception as exc:
            logger.error("Failed to process DynamoDB Stream record: %s", exc)
            skipped += 1

    logger.info("DynamoDB notifier: processed=%d skipped=%d", processed, skipped)
    return {"processed": processed, "skipped": skipped}


def _notify_user(user_id: str, card_id: str, question_preview: str) -> None:
    """Look up the user's email and send a review reminder.

    Connects to Postgres (via DATABASE_URL env var in the Lambda environment)
    to count how many cards are currently due for the user, then sends a
    reminder email via Resend.

    Args:
        user_id: String UUID of the card owner (users.user_id).
        card_id: String UUID of the card whose TTL just fired.
        question_preview: Optional question text preview.
    """
    database_url = os.environ.get("DATABASE_URL", "")
    if not database_url:
        logger.error("DATABASE_URL not set in Lambda environment")
        return

    try:
        import uuid as _uuid

        from sqlalchemy import create_engine, func
        from sqlalchemy.orm import sessionmaker

        engine = create_engine(database_url)
        Session = sessionmaker(bind=engine)
        db = Session()

        try:
            from models.flashcard import Flashcard
            from models.user import User

            uid = _uuid.UUID(user_id)

            # Get user email
            user = db.query(User).filter(User.user_id == uid).first()
            if not user:
                logger.warning("User %s not found in Postgres", user_id)
                return

            # Count cards currently due
            now = datetime.now(timezone.utc)
            due_count = (
                db.query(func.count(Flashcard.card_id))
                .filter(
                    Flashcard.user_id == uid,
                    Flashcard.next_review_time <= now,
                )
                .scalar()
                or 1  # at minimum the card that just fired
            )

        finally:
            db.close()

    except Exception as exc:
        logger.error("Database lookup failed for user %s: %s", user_id, exc)
        return

    try:
        from services.email_service import send_review_reminder_email

        send_review_reminder_email(
            user_email=user.email,
            due_card_count=due_count,
            card_question=question_preview,
        )
    except Exception as exc:
        logger.error("Failed to send review reminder to user %s: %s", user_id, exc)
