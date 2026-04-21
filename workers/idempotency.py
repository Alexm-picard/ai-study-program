"""
Idempotency store for document processing.

This module provides Redis-based idempotency checking to ensure that
document processing operations are not duplicated when the same message
is processed multiple times.
"""

from enum import Enum
from typing import Optional

import redis

from api.secrets import get_secrets_manager


class ProcessingState(str, Enum):
    """Processing states for idempotency tracking."""

    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class IdempotencyStore:
    """Redis-based idempotency store for document processing."""

    def __init__(self, redis_client: Optional[redis.Redis] = None):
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

    def check_processing_id(self, processing_id: str) -> Optional[ProcessingState]:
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
