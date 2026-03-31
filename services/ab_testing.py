"""A/B testing framework for experiment management.

Uses deterministic hash-based variant assignment so the same user always
gets the same variant without storing state. Outcomes are tracked via
PostHog for aggregated analysis.
"""

import hashlib
import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Registered experiment names
CHUNKING_EXPERIMENT = "chunking_strategy_v1"

# Experiment → ordered list of variants
_EXPERIMENTS: Dict[str, List[str]] = {
    CHUNKING_EXPERIMENT: ["fixed_size", "sliding_window", "semantic_paragraph"],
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
        variants: Optional[List[str]] = None,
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


_experiment_manager: Optional[ExperimentManager] = None


def get_experiment_manager() -> ExperimentManager:
    """Return the module-level singleton ExperimentManager."""
    global _experiment_manager
    if _experiment_manager is None:
        _experiment_manager = ExperimentManager()
    return _experiment_manager
