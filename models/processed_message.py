"""Durable message-level idempotency record.

Backing table for worker and webhook dedup. The fast-path dedup lives in
Redis (``workers/idempotency.IdempotencyStore``) for sub-ms lookups; this
table is the authoritative source of truth when Redis evicts a key, gets
flushed, or is unavailable.

A row is inserted via ``INSERT ... ON CONFLICT DO NOTHING`` from the worker
entrypoint. If the insert takes effect, the worker owns the message. If
``rowcount == 0`` the message is already being processed (or was processed
previously) and the worker should skip.
"""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import Column, DateTime, String
from sqlalchemy.dialects.postgresql import JSONB, UUID

from models.database import Base


class ProcessedMessage(Base):
    """Authoritative record that a queue/webhook message has been claimed."""

    __tablename__ = "processed_messages"

    # Surrogate PK so we can add secondary lookups without touching it.
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)

    # The dedup key — typically "<source>:<message_id>" (e.g. "qstash:abc123",
    # "stripe:evt_456"). Unique across all sources.
    message_id = Column(String(255), nullable=False, unique=True, index=True)

    # Producer identifier so a single table serves all queues/webhooks
    # (qstash, stripe, clerk, background_tasks, sqs). Cheap filter for
    # ops queries ("how many clerk messages did we process today?").
    source = Column(String(64), nullable=False, index=True)

    # State: IN_PROGRESS | COMPLETED | FAILED. Matches
    # workers.idempotency.ProcessingState so Redis and DB stay aligned.
    status = Column(String(16), nullable=False, default="IN_PROGRESS")

    # Optional hash of the resulting response — when a duplicate message
    # arrives after COMPLETED we can short-circuit the response verbatim.
    result_hash = Column(String(64), nullable=True)

    # Free-form metadata (error class, retries, etc.). Not indexed.
    payload_metadata = Column(JSONB, nullable=True)

    claimed_at = Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    completed_at = Column(DateTime(timezone=True), nullable=True)

    def __repr__(self) -> str:
        return (
            f"<ProcessedMessage(message_id={self.message_id}, source={self.source}, "
            f"status={self.status})>"
        )
