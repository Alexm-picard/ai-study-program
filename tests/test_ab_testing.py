"""Tests for services/ab_testing.py — ExperimentManager and singleton."""

from unittest.mock import MagicMock, patch


# ---------------------------------------------------------------------------
# assign_variant
# ---------------------------------------------------------------------------


def test_assign_variant_returns_valid_variant():
    """assign_variant returns one of the registered variants."""
    from services.ab_testing import ExperimentManager, CHUNKING_EXPERIMENT

    mgr = ExperimentManager()
    variant = mgr.assign_variant("user_abc", CHUNKING_EXPERIMENT)
    assert variant in ["fixed_size", "sliding_window", "semantic_paragraph"]


def test_assign_variant_deterministic():
    """Same (user_id, experiment) always returns the same variant."""
    from services.ab_testing import ExperimentManager, CHUNKING_EXPERIMENT

    mgr = ExperimentManager()
    v1 = mgr.assign_variant("user_xyz", CHUNKING_EXPERIMENT)
    v2 = mgr.assign_variant("user_xyz", CHUNKING_EXPERIMENT)
    assert v1 == v2


def test_assign_variant_different_users_may_differ():
    """Different users can receive different variants (hash spread)."""
    from services.ab_testing import ExperimentManager, CHUNKING_EXPERIMENT

    mgr = ExperimentManager()
    variants = {mgr.assign_variant(f"user_{i}", CHUNKING_EXPERIMENT) for i in range(30)}
    # With 30 users and 3 variants we expect at least 2 distinct variants
    assert len(variants) >= 2


def test_assign_variant_custom_variants():
    """Custom variant list overrides the default experiment registry."""
    from services.ab_testing import ExperimentManager

    mgr = ExperimentManager()
    variant = mgr.assign_variant("user_custom", "custom_exp", variants=["a", "b"])
    assert variant in ["a", "b"]


def test_assign_variant_empty_variants_returns_control():
    """Empty variant list falls back to 'control'."""
    from services.ab_testing import ExperimentManager

    mgr = ExperimentManager()
    variant = mgr.assign_variant("user_x", "exp", variants=[])
    assert variant == "control"


def test_assign_variant_unknown_experiment_returns_control():
    """Unknown experiment (not in _EXPERIMENTS) returns 'control'."""
    from services.ab_testing import ExperimentManager

    mgr = ExperimentManager()
    variant = mgr.assign_variant("user_x", "does_not_exist")
    assert variant == "control"


# ---------------------------------------------------------------------------
# track_assignment
# ---------------------------------------------------------------------------


def test_track_assignment_calls_analytics():
    """track_assignment calls track_experiment_assigned via services.analytics."""
    from services.ab_testing import ExperimentManager

    mock_fn = MagicMock()
    with patch.dict(
        "sys.modules",
        {"services.analytics": MagicMock(track_experiment_assigned=mock_fn)},
    ):
        mgr = ExperimentManager()
        mgr.track_assignment("user_1", "exp_1", "variant_a")

    mock_fn.assert_called_once_with("user_1", "exp_1", "variant_a")


def test_track_assignment_swallows_exceptions():
    """track_assignment does not raise if analytics call fails."""
    from services.ab_testing import ExperimentManager

    broken_analytics = MagicMock()
    broken_analytics.track_experiment_assigned.side_effect = RuntimeError("posthog down")
    with patch.dict("sys.modules", {"services.analytics": broken_analytics}):
        mgr = ExperimentManager()
        # Should not raise
        mgr.track_assignment("user_1", "exp_1", "variant_a")


# ---------------------------------------------------------------------------
# track_outcome
# ---------------------------------------------------------------------------


def test_track_outcome_calls_analytics():
    """track_outcome calls track_experiment_outcome via services.analytics."""
    from services.ab_testing import ExperimentManager

    mock_fn = MagicMock()
    with patch.dict(
        "sys.modules",
        {"services.analytics": MagicMock(track_experiment_outcome=mock_fn)},
    ):
        mgr = ExperimentManager()
        mgr.track_outcome("user_2", "exp_2", "variant_b", "click_rate", 0.42)

    mock_fn.assert_called_once_with("user_2", "exp_2", "variant_b", "click_rate", 0.42)


def test_track_outcome_swallows_exceptions():
    """track_outcome does not raise if analytics call fails."""
    from services.ab_testing import ExperimentManager

    broken_analytics = MagicMock()
    broken_analytics.track_experiment_outcome.side_effect = Exception("network error")
    with patch.dict("sys.modules", {"services.analytics": broken_analytics}):
        mgr = ExperimentManager()
        mgr.track_outcome("user_2", "exp_2", "variant_b", "metric", 1)


# ---------------------------------------------------------------------------
# get_experiment_manager singleton
# ---------------------------------------------------------------------------


def test_get_experiment_manager_returns_singleton():
    """get_experiment_manager returns the same object on repeated calls."""
    import services.ab_testing as ab_mod

    # Reset singleton so the test is hermetic
    ab_mod._experiment_manager = None

    from services.ab_testing import get_experiment_manager, ExperimentManager

    m1 = get_experiment_manager()
    m2 = get_experiment_manager()
    assert m1 is m2
    assert isinstance(m1, ExperimentManager)

    # Cleanup
    ab_mod._experiment_manager = None
