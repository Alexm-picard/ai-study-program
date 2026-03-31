"""DynamoDB TTL-based spaced repetition scheduler.

Uses the AWS DynamoDB free tier (25 GB / 25 RCU / 25 WCU — perpetual) to
store per-card review schedules.  Each item has a TTL attribute (``due_at``)
set to the card's next review timestamp.  When the TTL fires DynamoDB
auto-deletes the row and the change propagates to a DynamoDB Stream, which
triggers the ``due_card_notifier`` Lambda to send a review reminder email.

Postgres remains the source of truth for all flashcard data.  DynamoDB adds
only the TTL-based notification layer — it does not store card content.

Table design:
    PK (partition key): user_id  (String)
    SK (sort key):      card_id  (String)
    Attributes:
        due_at          (Number)  — Unix epoch seconds; DynamoDB TTL attribute
        question_preview (String) — first 100 chars of the card question
        created_at      (String)  — ISO-8601 timestamp for debugging
"""

import logging
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger(__name__)

_TABLE_NAME = "flashcard_due_schedule"


class DynamoDBCardScheduler:
    """Schedule and unschedule flashcard review reminders via DynamoDB TTL.

    Instantiation is cheap — the boto3 resource is lazy-loaded on first use.
    Failures are swallowed and logged so the primary Postgres write path is
    never interrupted by AWS availability issues.
    """

    def __init__(self, table_name: str = _TABLE_NAME, region: str = "us-east-1") -> None:
        self.table_name = table_name
        self.region = region
        self._table = None

    def _get_table(self):
        """Return the boto3 DynamoDB Table resource, creating it lazily."""
        if self._table is not None:
            return self._table

        import boto3

        dynamodb = boto3.resource("dynamodb", region_name=self.region)
        self._table = dynamodb.Table(self.table_name)
        return self._table

    def schedule_card(
        self,
        user_id: str,
        card_id: str,
        due_at: datetime,
        question_preview: str = "",
    ) -> bool:
        """Upsert a TTL item so the user receives a review reminder when due.

        Args:
            user_id: String representation of the user's UUID.
            card_id: String representation of the card's UUID.
            due_at: Timezone-aware or naive UTC datetime for the next review.
            question_preview: Optional short preview of the card question.

        Returns:
            True on success, False if boto3 is unavailable or the write fails.
        """
        try:
            table = self._get_table()
            # Ensure we have a UTC epoch timestamp (DynamoDB TTL requires Number)
            epoch = int(
                due_at.replace(tzinfo=timezone.utc).timestamp()
                if due_at.tzinfo is None
                else due_at.timestamp()
            )
            item = {
                "user_id": str(user_id),
                "card_id": str(card_id),
                "due_at": epoch,
                "question_preview": question_preview[:100],
                "created_at": datetime.utcnow().isoformat(),
            }
            table.put_item(Item=item)
            logger.debug("Scheduled card %s for user %s at epoch %d", card_id, user_id, epoch)
            return True
        except ImportError:
            logger.warning("boto3 not installed — DynamoDB scheduling disabled")
            return False
        except Exception as exc:
            logger.warning("DynamoDB schedule_card failed (card=%s): %s", card_id, exc)
            return False

    def unschedule_card(self, user_id: str, card_id: str) -> bool:
        """Delete a card's TTL item (e.g. when a card is deleted or rescheduled).

        Args:
            user_id: String representation of the user's UUID.
            card_id: String representation of the card's UUID.

        Returns:
            True on success, False on any failure.
        """
        try:
            table = self._get_table()
            table.delete_item(Key={"user_id": str(user_id), "card_id": str(card_id)})
            logger.debug("Unscheduled card %s for user %s", card_id, user_id)
            return True
        except ImportError:
            logger.warning("boto3 not installed — DynamoDB unscheduling skipped")
            return False
        except Exception as exc:
            logger.warning("DynamoDB unschedule_card failed (card=%s): %s", card_id, exc)
            return False


# Module-level singleton — one table client per process
_scheduler: Optional[DynamoDBCardScheduler] = None


def get_dynamodb_scheduler() -> DynamoDBCardScheduler:
    """Return the module-level DynamoDBCardScheduler singleton.

    The region and table name are read from ``api.config.settings`` on first
    call; subsequent calls return the cached instance.
    """
    global _scheduler
    if _scheduler is None:
        try:
            from api.config import settings

            table = getattr(settings, "dynamodb_table_name", _TABLE_NAME)
            region = getattr(settings, "dynamodb_region", "us-east-1")
        except Exception:
            table = _TABLE_NAME
            region = "us-east-1"
        _scheduler = DynamoDBCardScheduler(table_name=table, region=region)
    return _scheduler
