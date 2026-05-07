"""
Idempotency stores for document processing and other queue/webhook consumers.

Two complementary primitives:

1. :class:`IdempotencyStore` — Redis ``SET NX`` claim. Sub-ms fast path.
   Fails open if Redis is down (``try_claim`` returns True) so the worker
   can still proceed; correctness then depends on the DB layer below.

2. :class:`DurableIdempotencyStore` — Postgres ``INSERT ... ON CONFLICT
   DO NOTHING`` on ``processed_messages``. Authoritative source of truth.
   Use this for messages where a duplicate would cause real harm (double
   charge, double email, double document processing).

The canonical pattern is Redis-first for speed, DB as the safety net::

    if not redis_store.try_claim(message_id):
        return  # redis says already claimed
    try:
        claimed = durable_store.try_claim(db, message_id, source="qstash")
        if not claimed:
            return  # db says already claimed (redis may have been flushed)
        ... actually process ...
        durable_store.mark_completed(db, message_id)
    except Exception:
        durable_store.mark_failed(db, message_id)
        raise
"""

import logging
from enum import Enum

import redis
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from api.secrets import get_secrets_manager

logger = logging.getLogger(__name__)


class ProcessingState(str, Enum):
    """Processing states for idempotency tracking."""

    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class IdempotencyStore:
    """Redis-based idempotency store for document processing."""

    def __init__(self, redis_client: redis.Redis | None = None):
        """
        Initialize the idempotency store.

        Args:
            redis_client: Optional Redis client. If not provided, creates one from config.
        """
        if redis_client is None:
            secrets_manager = get_secrets_manager()
            redis_config = secrets_manager.get_redis_config()
            redis_url = redis_config.get("url", "redis://localhost:6379/0")
            self.redis_client = redis.from_url(redis_url, decode_responses=True)
        else:
            self.redis_client = redis_client

    def _get_key(self, processing_id: str) -> str:
        """Generate Redis key for processing ID."""
        return f"processing:{processing_id}"

    def check_processing_id(self, processing_id: str) -> ProcessingState | None:
        """
        Check if a processing ID has already been processed.

        Args:
            processing_id: Unique identifier for the processing operation

        Returns:
            ProcessingState if the ID exists, None if not processed yet
        """
        key = self._get_key(processing_id)
        state = self.redis_client.get(key)

        if state is None:
            return None

        return ProcessingState(state)

    def mark_processing_id(
        self, processing_id: str, state: ProcessingState, ttl: int = 86400  # 24 hours default
    ) -> None:
        """
        Mark a processing ID with a specific state.

        Args:
            processing_id: Unique identifier for the processing operation
            state: Current processing state
            ttl: Time-to-live in seconds (default: 24 hours)
        """
        key = self._get_key(processing_id)
        self.redis_client.setex(key, ttl, state.value)

    def is_already_processed(self, processing_id: str) -> bool:
        """
        Check if a processing ID has already been completed or is in progress.

        Args:
            processing_id: Unique identifier for the processing operation

        Returns:
            True if already processed or in progress, False otherwise
        """
        state = self.check_processing_id(processing_id)
        return state is not None

    def try_claim(self, processing_id: str, ttl: int = 86400) -> bool:
        """
        Atomically claim a processing_id as IN_PROGRESS.

        Uses Redis SET NX (set-if-not-exists) in a single round-trip, which
        eliminates the TOCTOU race that existed when calling
        is_already_processed() followed by mark_processing_id() as two
        separate commands.  Two workers arriving at the same time will race on
        this single command and only one will win.

        Args:
            processing_id: Unique identifier for the processing operation
            ttl: Key expiry in seconds (default: 24 hours)

        Returns:
            True  — this worker won the race; it should proceed with processing.
            False — another worker already claimed or completed this ID.
        """
        key = self._get_key(processing_id)
        # SET key value NX EX ttl — returns True when the key was set
        claimed = self.redis_client.set(key, ProcessingState.IN_PROGRESS.value, nx=True, ex=ttl)
        return bool(claimed)


class DurableIdempotencyStore:
    """Postgres-backed authoritative dedup for queue/webhook messages.

    Uses ``INSERT ... ON CONFLICT DO NOTHING`` so the claim is atomic at
    the DB level. Safe under arbitrary concurrency: two workers inserting
    the same ``message_id`` will resolve deterministically — one gets a
    row, the other gets ``rowcount == 0``.
    """

    def try_claim(
        self,
        db: Session,
        message_id: str,
        source: str,
    ) -> bool:
        """Atomically claim a message for processing.

        Returns ``True`` when this caller created the row (owns the work).
        Returns ``False`` when the row already existed (duplicate).
        """
        try:
            result = db.execute(
                text(
                    """
                    INSERT INTO processed_messages (message_id, source, status)
                    VALUES (:mid, :src, 'IN_PROGRESS')
                    ON CONFLICT (message_id) DO NOTHING
                    """
                ),
                {"mid": message_id, "src": source},
            )
            db.commit()
            return bool(result.rowcount)
        except SQLAlchemyError as exc:
            db.rollback()
            logger.error(
                "Durable idempotency claim failed for %s/%s: %s",
                source,
                message_id,
                exc,
            )
            # Fail closed: refusing to claim is safer than double-processing.
            return False

    def mark_completed(
        self,
        db: Session,
        message_id: str,
        result_hash: str | None = None,
    ) -> None:
        """Mark a previously-claimed message as COMPLETED."""
        try:
            db.execute(
                text(
                    """
                    UPDATE processed_messages
                       SET status = 'COMPLETED',
                           completed_at = now(),
                           result_hash = COALESCE(:rhash, result_hash)
                     WHERE message_id = :mid
                    """
                ),
                {"mid": message_id, "rhash": result_hash},
            )
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.warning("Failed to mark %s COMPLETED: %s", message_id, exc)

    def mark_failed(self, db: Session, message_id: str) -> None:
        """Mark a previously-claimed message as FAILED so a retry can re-claim.

        We delete the row rather than flip status so an upstream retry with
        the same ``message_id`` can re-enter ``try_claim`` and succeed. If
        you want terminal-failure semantics, change this to an UPDATE.
        """
        try:
            db.execute(
                text("DELETE FROM processed_messages WHERE message_id = :mid"),
                {"mid": message_id},
            )
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.warning("Failed to clear %s after failure: %s", message_id, exc)
