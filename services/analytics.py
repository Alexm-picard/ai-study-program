"""PostHog analytics service.

Wraps the PostHog Python SDK with fire-and-forget helper functions for key
user actions. All calls are wrapped in try/except so analytics failures never
affect the main request path.

If POSTHOG_API_KEY is not configured the module operates as a no-op.
"""

import atexit
import logging
from typing import Any

logger = logging.getLogger(__name__)

# Lazy-initialised PostHog client (None when not configured)
_posthog_client = None


def _get_client():
    """Return a configured PostHog Posthog() instance, or None if not configured."""
    global _posthog_client

    if _posthog_client is not None:
        return _posthog_client

    try:
        from posthog import Posthog

        from api.config import settings

        if not settings.posthog_api_key:
            return None

        client = Posthog(
            api_key=settings.posthog_api_key,
            host=settings.posthog_host,
            enable_exception_autocapture=True,
        )
        atexit.register(client.shutdown)

        _posthog_client = client
        return _posthog_client
    except Exception as exc:
        logger.warning("PostHog initialisation failed: %s", exc)
        return None


def _capture(distinct_id: str, event: str, properties: dict[str, Any] | None = None) -> None:
    """Fire-and-forget PostHog capture. Never raises."""
    try:
        client = _get_client()
        if client is None:
            return
        client.capture(distinct_id, event, properties or {})
    except Exception as exc:
        logger.debug("PostHog capture failed (event=%s): %s", event, exc)


def _identify(distinct_id: str, properties: dict[str, Any]) -> None:
    """Set person properties for a user. Never raises."""
    try:
        client = _get_client()
        if client is None:
            return
        client.set(distinct_id=distinct_id, properties=properties)
    except Exception as exc:
        logger.debug("PostHog identify failed (distinct_id=%s): %s", distinct_id, exc)


# ---------------------------------------------------------------------------
# Public helper functions
# ---------------------------------------------------------------------------


def track_document_uploaded(user_id: str, document_id: str, file_type: str, file_size: int) -> None:
    """Track a successful document upload."""
    _capture(
        distinct_id=user_id,
        event="document_uploaded",
        properties={
            "document_id": document_id,
            "file_type": file_type,
            "file_size_bytes": file_size,
        },
    )


def track_query_made(
    user_id: str,
    tutoring_mode: str,
    cached: bool,
    confidence: float,
    duration_ms: float | None = None,
) -> None:
    """Track a RAG query made by the user."""
    properties: dict[str, Any] = {
        "tutoring_mode": tutoring_mode,
        "cached": cached,
        "confidence": confidence,
    }
    if duration_ms is not None:
        properties["duration_ms"] = duration_ms
    _capture(distinct_id=user_id, event="query_made", properties=properties)


def track_flashcard_reviewed(
    user_id: str, card_id: str, quality_rating: int, new_interval: int
) -> None:
    """Track a flashcard review submission."""
    _capture(
        distinct_id=user_id,
        event="flashcard_reviewed",
        properties={
            "card_id": card_id,
            "quality_rating": quality_rating,
            "new_interval_days": new_interval,
        },
    )


def track_subscription_changed(
    user_id: str, new_tier: str, previous_tier: str | None = None
) -> None:
    """Track a subscription tier change."""
    _capture(
        distinct_id=user_id,
        event="subscription_changed",
        properties={
            "new_tier": new_tier,
            "previous_tier": previous_tier,
        },
    )


def track_experiment_assigned(user_id: str, experiment: str, variant: str) -> None:
    """Track an A/B experiment variant assignment."""
    _capture(
        distinct_id=user_id,
        event="experiment_assigned",
        properties={"experiment": experiment, "variant": variant},
    )


def track_experiment_outcome(
    user_id: str, experiment: str, variant: str, metric: str, value: Any
) -> None:
    """Track an A/B experiment outcome metric."""
    _capture(
        distinct_id=user_id,
        event="experiment_outcome",
        properties={
            "experiment": experiment,
            "variant": variant,
            "metric": metric,
            "value": value,
        },
    )


def track_user_signed_up(
    user_id: str,
    signup_method: str = "clerk",
) -> None:
    """Track a new user sign-up and identify them in PostHog."""
    _identify(distinct_id=user_id, properties={"signup_method": signup_method})
    _capture(
        distinct_id=user_id,
        event="user_signed_up",
        properties={"signup_method": signup_method},
    )


def track_chat_session_created(user_id: str, session_id: str, tutoring_mode: str) -> None:
    """Track creation of a new AI chat session."""
    _capture(
        distinct_id=user_id,
        event="chat_session_created",
        properties={"session_id": session_id, "tutoring_mode": tutoring_mode},
    )


def track_chat_message_sent(
    user_id: str, session_id: str, tutoring_mode: str, message_length: int
) -> None:
    """Track a user message sent in a chat session."""
    _capture(
        distinct_id=user_id,
        event="chat_message_sent",
        properties={
            "session_id": session_id,
            "tutoring_mode": tutoring_mode,
            "message_length": message_length,
        },
    )


def track_flashcard_created(user_id: str, card_id: str, has_source_chunk: bool) -> None:
    """Track a manually-created flashcard."""
    _capture(
        distinct_id=user_id,
        event="flashcard_created",
        properties={"card_id": card_id, "has_source_chunk": has_source_chunk},
    )


def track_flashcards_exported(user_id: str, export_format: str, card_count: int) -> None:
    """Track a flashcard export (FSRS or Anki)."""
    _capture(
        distinct_id=user_id,
        event="flashcards_exported",
        properties={"export_format": export_format, "card_count": card_count},
    )


def track_payment_failed(user_id: str, customer_id: str | None, invoice_id: str | None) -> None:
    """Track a Stripe invoice payment failure."""
    _capture(
        distinct_id=user_id,
        event="payment_failed",
        properties={"customer_id": customer_id, "invoice_id": invoice_id},
    )
