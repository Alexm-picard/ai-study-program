"""A/B testing framework for experiment management.

Uses deterministic hash-based variant assignment so the same user always
gets the same variant without storing state. Outcomes are tracked via
PostHog for aggregated analysis and via structured logging for offline
analysis in log aggregation systems (Datadog, ELK, etc.).
"""

import hashlib
import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)

# Registered experiment names
CHUNKING_EXPERIMENT = "chunking_strategy_v1"
RAG_QUERY_EXPERIMENT = "rag_query_pipeline_v1"

# Experiment → ordered list of variants
_EXPERIMENTS: dict[str, list[str]] = {
    CHUNKING_EXPERIMENT: ["fixed_size", "sliding_window", "semantic_paragraph"],
    RAG_QUERY_EXPERIMENT: ["baseline", "expansion_cached", "mmr_rerank"],
}


class ExperimentManager:
    """Deterministic A/B experiment assignment with PostHog outcome tracking.

    Assignment is stateless: the variant is derived from
    ``hash(user_id + ":" + experiment) % len(variants)`` so the same user
    always receives the same variant without a database round-trip.
    """

    def assign_variant(
        self,
        user_id: str,
        experiment: str,
        variants: Optional[list[str]] = None,
    ) -> str:
        """Return the deterministic variant for (user_id, experiment).

        Args:
            user_id: Stable user identifier (Clerk ID or UUID string).
            experiment: Experiment name (use the module-level constants).
            variants: Override the registered variant list. Falls back to
                      ``_EXPERIMENTS[experiment]`` then ``["control"]``.

        Returns:
            Variant string, e.g. ``"semantic_paragraph"``.
        """
        if variants is None:
            variants = _EXPERIMENTS.get(experiment, ["control"])
        if not variants:
            return "control"

        key = f"{user_id}:{experiment}"
        digest = int(hashlib.sha256(key.encode()).hexdigest(), 16)
        variant = variants[digest % len(variants)]
        logger.debug("Experiment %s: user=%s → variant=%s", experiment, user_id, variant)
        return variant

    def track_assignment(self, user_id: str, experiment: str, variant: str) -> None:
        """Fire-and-forget PostHog capture for an experiment assignment."""
        try:
            from services.analytics import track_experiment_assigned

            track_experiment_assigned(user_id, experiment, variant)
        except Exception as exc:
            logger.debug("Failed to track experiment assignment: %s", exc)

    def track_outcome(
        self,
        user_id: str,
        experiment: str,
        variant: str,
        metric: str,
        value: Any,
    ) -> None:
        """Fire-and-forget PostHog capture for an experiment outcome metric."""
        try:
            from services.analytics import track_experiment_outcome

            track_experiment_outcome(user_id, experiment, variant, metric, value)
        except Exception as exc:
            logger.debug("Failed to track experiment outcome: %s", exc)

    def record_rag_outcome(
        self,
        user_id: str,
        experiment: str,
        variant: str,
        metrics: dict[str, Any],
    ) -> None:
        """Record RAG query outcome metrics for experiment analysis.

        Emits a structured log record (parseable by Datadog/ELK) and also
        fires a PostHog event for dashboard visualisation.  Both paths are
        non-fatal — a logging or analytics failure must not break a query.

        Expected keys in ``metrics``:
          - retrieval_latency_ms: float — total RAG latency in ms
          - chunk_count: int — number of source chunks returned
          - confidence: float — answer confidence score [0, 1]
          - cache_hit: bool — whether the semantic cache was hit
          - expansion_cache_hit: bool — whether the expansion cache was hit

        Args:
            user_id: Stable user identifier.
            experiment: Experiment name (use module-level constants).
            variant: The variant the user was assigned.
            metrics: Dictionary of outcome metrics (see above).
        """
        # Structured log — picked up by log aggregators
        logger.info(
            "ab_testing.rag_outcome experiment=%s variant=%s user=%s "
            "retrieval_ms=%.1f chunks=%s confidence=%.3f cache_hit=%s expansion_cache_hit=%s",
            experiment,
            variant,
            user_id,
            metrics.get("retrieval_latency_ms", 0.0),
            metrics.get("chunk_count", 0),
            metrics.get("confidence", 0.0),
            metrics.get("cache_hit", False),
            metrics.get("expansion_cache_hit", False),
            extra={
                "event_type": "ab_rag_outcome",
                "experiment": experiment,
                "variant": variant,
                "metrics": metrics,
            },
        )

        # PostHog event for dashboard
        try:
            from services.analytics import track_experiment_outcome

            for metric_name, value in metrics.items():
                track_experiment_outcome(user_id, experiment, variant, metric_name, value)
        except Exception as exc:
            logger.debug("Failed to track RAG outcome in PostHog: %s", exc)


_experiment_manager: Optional[ExperimentManager] = None


def get_experiment_manager() -> ExperimentManager:
    """Return the module-level singleton ExperimentManager."""
    global _experiment_manager
    if _experiment_manager is None:
        _experiment_manager = ExperimentManager()
    return _experiment_manager
