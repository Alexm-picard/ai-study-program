"""PostHog analytics service.

Wraps the PostHog Python SDK with fire-and-forget helper functions for key
user actions. All calls are wrapped in try/except so analytics failures never
affect the main request path.

If POSTHOG_API_KEY is not configured the module operates as a no-op.
"""

import logging
from typing import Any

logger = logging.getLogger(__name__)

# Lazy-initialised PostHog client (None when not configured)
_posthog_client = None


def _get_client():
    """Return a configured PostHog client, or None if not configured."""
    global _posthog_client

    if _posthog_client is not None:
        return _posthog_client

    try:
        import posthog

        from api.config import settings

        if not settings.posthog_api_key:
            return None

        posthog.api_key = settings.posthog_api_key
        posthog.host = settings.posthog_host
        # Disable the default sync flush so captures are non-blocking
        posthog.sync_mode = False

        _posthog_client = posthog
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


def track_query_made(user_id: str, tutoring_mode: str, cached: bool, confidence: float) -> None:
    """Track a RAG query made by the user."""
    _capture(
        distinct_id=user_id,
        event="query_made",
        properties={
            "tutoring_mode": tutoring_mode,
            "cached": cached,
            "confidence": confidence,
        },
    )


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
