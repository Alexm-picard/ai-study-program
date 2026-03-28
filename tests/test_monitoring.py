"""
Unit tests for services/monitoring.py — MetricsCollector and data classes.

Redis calls are mocked so no real Redis is needed.  The MetricsCollector is
instantiated directly with a mock Redis client.
"""

import importlib.util
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest


# ---------------------------------------------------------------------------
# Load real monitoring module (bypasses the conftest stub)
# ---------------------------------------------------------------------------


def _load_monitoring():
    module_path = Path(__file__).parent.parent / "services" / "monitoring.py"
    spec = importlib.util.spec_from_file_location("services.monitoring_real", module_path)
    mod = importlib.util.module_from_spec(spec)
    # Patch Redis inside the module before exec
    fake_redis_cls = MagicMock()
    fake_redis_instance = MagicMock()
    fake_redis_cls.from_url.return_value = fake_redis_instance

    redis_mock = MagicMock()
    redis_mock.Redis = fake_redis_cls
    old_redis = sys.modules.get("redis")
    sys.modules["redis"] = redis_mock
    try:
        spec.loader.exec_module(mod)
    finally:
        if old_redis is not None:
            sys.modules["redis"] = old_redis
        # Leave the stub so the module keeps working
    return mod


_mon = _load_monitoring()
MetricsCollector = _mon.MetricsCollector
LatencyMetrics = _mon.LatencyMetrics
CacheMetrics = _mon.CacheMetrics
ProcessingMetrics = _mon.ProcessingMetrics
ErrorMetrics = _mon.ErrorMetrics


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_redis():
    return MagicMock()


@pytest.fixture
def collector(mock_redis):
    return MetricsCollector(redis_client=mock_redis)


# ---------------------------------------------------------------------------
# LatencyMetrics
# ---------------------------------------------------------------------------


def test_latency_metrics_starts_with_zeros():
    lm = LatencyMetrics()
    assert lm.p50 == 0.0
    assert lm.p95 == 0.0
    assert lm.p99 == 0.0
    assert lm.samples == []


def test_latency_metrics_update_with_single_sample():
    lm = LatencyMetrics()
    lm.update(100.0)
    assert len(lm.samples) == 1
    assert lm.p50 == 100.0


def test_latency_metrics_update_with_multiple_samples():
    lm = LatencyMetrics()
    for v in [10.0, 20.0, 30.0, 40.0, 50.0]:
        lm.update(v)
    assert lm.p50 > 0
    assert lm.p95 >= lm.p50
    assert lm.p99 >= lm.p95


def test_latency_metrics_caps_at_1000_samples():
    lm = LatencyMetrics()
    for i in range(1100):
        lm.update(float(i))
    assert len(lm.samples) == 1000


def test_latency_metrics_percentiles_are_ordered():
    lm = LatencyMetrics()
    for v in range(100):
        lm.update(float(v))
    assert lm.p50 <= lm.p95 <= lm.p99


# ---------------------------------------------------------------------------
# CacheMetrics
# ---------------------------------------------------------------------------


def test_cache_metrics_starts_at_zero():
    cm = CacheMetrics()
    assert cm.hits == 0
    assert cm.misses == 0
    assert cm.hit_rate == 0.0


def test_cache_metrics_record_hit():
    cm = CacheMetrics()
    cm.record_hit()
    assert cm.hits == 1
    assert cm.misses == 0


def test_cache_metrics_record_miss():
    cm = CacheMetrics()
    cm.record_miss()
    assert cm.misses == 1


def test_cache_metrics_hit_rate_calculation():
    cm = CacheMetrics()
    for _ in range(3):
        cm.record_hit()
    for _ in range(1):
        cm.record_miss()
    assert cm.hit_rate == pytest.approx(75.0)


def test_cache_metrics_hit_rate_is_zero_with_no_requests():
    cm = CacheMetrics()
    assert cm.hit_rate == 0.0


# ---------------------------------------------------------------------------
# ProcessingMetrics
# ---------------------------------------------------------------------------


def test_processing_metrics_starts_at_zero():
    pm = ProcessingMetrics()
    assert pm.success_count == 0
    assert pm.failure_count == 0
    assert pm.success_rate == 0.0


def test_processing_metrics_record_success():
    pm = ProcessingMetrics()
    pm.record_success()
    assert pm.success_count == 1


def test_processing_metrics_record_failure():
    pm = ProcessingMetrics()
    pm.record_failure()
    assert pm.failure_count == 1


def test_processing_metrics_success_rate():
    pm = ProcessingMetrics()
    for _ in range(4):
        pm.record_success()
    pm.record_failure()
    assert pm.success_rate == pytest.approx(80.0)


# ---------------------------------------------------------------------------
# ErrorMetrics
# ---------------------------------------------------------------------------


def test_error_metrics_starts_at_zero():
    em = ErrorMetrics()
    assert em.total_requests == 0
    assert em.error_count == 0
    assert em.error_rate == 0.0


def test_error_metrics_record_non_error_request():
    em = ErrorMetrics()
    em.record_request(is_error=False)
    assert em.total_requests == 1
    assert em.error_count == 0


def test_error_metrics_record_error_request():
    em = ErrorMetrics()
    em.record_request(is_error=True)
    assert em.error_count == 1
    assert em.total_requests == 1


def test_error_metrics_error_rate_calculation():
    em = ErrorMetrics()
    em.record_request(is_error=False)
    em.record_request(is_error=True)
    assert em.error_rate == pytest.approx(50.0)


# ---------------------------------------------------------------------------
# MetricsCollector — latency
# ---------------------------------------------------------------------------


def test_record_latency_adds_to_endpoint_metrics(collector):
    collector.record_latency("/api/test", 120.0)
    metrics = collector.get_latency_metrics("/api/test")
    assert metrics["sample_count"] == 1
    assert metrics["p50"] > 0


def test_get_latency_metrics_returns_zeros_for_unknown_endpoint(collector):
    metrics = collector.get_latency_metrics("/nonexistent")
    assert metrics["p50"] == 0.0
    assert metrics["sample_count"] == 0


def test_get_all_latency_metrics_returns_all_endpoints(collector):
    collector.record_latency("/api/a", 100.0)
    collector.record_latency("/api/b", 200.0)
    all_metrics = collector.get_all_latency_metrics()
    assert "/api/a" in all_metrics
    assert "/api/b" in all_metrics


def test_record_latency_continues_when_redis_fails(collector, mock_redis):
    mock_redis.zadd.side_effect = Exception("Redis down")
    # Should not raise
    collector.record_latency("/api/test", 100.0)
    metrics = collector.get_latency_metrics("/api/test")
    assert metrics["sample_count"] == 1


# ---------------------------------------------------------------------------
# MetricsCollector — cache
# ---------------------------------------------------------------------------


def test_record_cache_hit_increments_hits(collector):
    collector.record_cache_hit()
    metrics = collector.get_cache_metrics()
    assert metrics["hits"] == 1
    assert metrics["misses"] == 0


def test_record_cache_miss_increments_misses(collector):
    collector.record_cache_miss()
    metrics = collector.get_cache_metrics()
    assert metrics["misses"] == 1
    assert metrics["hits"] == 0


def test_get_cache_metrics_returns_hit_rate(collector):
    collector.record_cache_hit()
    collector.record_cache_hit()
    collector.record_cache_miss()
    metrics = collector.get_cache_metrics()
    assert metrics["hit_rate"] == pytest.approx(66.666, rel=1e-3)


def test_record_cache_hit_continues_when_redis_fails(collector, mock_redis):
    mock_redis.incr.side_effect = Exception("Redis down")
    collector.record_cache_hit()
    metrics = collector.get_cache_metrics()
    assert metrics["hits"] == 1


# ---------------------------------------------------------------------------
# MetricsCollector — processing
# ---------------------------------------------------------------------------


def test_record_processing_success_increments_count(collector):
    collector.record_processing_success()
    metrics = collector.get_processing_metrics()
    assert metrics["success_count"] == 1


def test_record_processing_failure_increments_count(collector):
    collector.record_processing_failure()
    metrics = collector.get_processing_metrics()
    assert metrics["failure_count"] == 1


def test_get_processing_metrics_returns_success_rate(collector):
    collector.record_processing_success()
    collector.record_processing_success()
    collector.record_processing_failure()
    metrics = collector.get_processing_metrics()
    assert metrics["success_rate"] == pytest.approx(66.666, rel=1e-3)


# ---------------------------------------------------------------------------
# MetricsCollector — error/request
# ---------------------------------------------------------------------------


def test_record_request_increments_total(collector):
    collector.record_request()
    metrics = collector.get_error_metrics()
    assert metrics["total_requests"] == 1
    assert metrics["error_count"] == 0


def test_record_request_error_increments_error_count(collector):
    collector.record_request(is_error=True)
    metrics = collector.get_error_metrics()
    assert metrics["error_count"] == 1


def test_get_error_metrics_returns_error_rate(collector):
    collector.record_request(is_error=False)
    collector.record_request(is_error=True)
    metrics = collector.get_error_metrics()
    assert metrics["error_rate"] == pytest.approx(50.0)


# ---------------------------------------------------------------------------
# MetricsCollector — get_all_metrics
# ---------------------------------------------------------------------------


def test_get_all_metrics_includes_all_categories(collector):
    all_metrics = collector.get_all_metrics()
    assert "latency" in all_metrics
    assert "cache" in all_metrics
    assert "processing" in all_metrics
    assert "errors" in all_metrics
    assert "timestamp" in all_metrics


def test_get_all_metrics_timestamp_is_string(collector):
    all_metrics = collector.get_all_metrics()
    assert isinstance(all_metrics["timestamp"], str)


# ---------------------------------------------------------------------------
# MetricsCollector — reset_metrics
# ---------------------------------------------------------------------------


def test_reset_metrics_clears_all_data(collector):
    collector.record_latency("/api/test", 100.0)
    collector.record_cache_hit()
    collector.record_processing_success()
    collector.record_request(is_error=True)

    collector.reset_metrics()

    assert collector.get_latency_metrics("/api/test")["sample_count"] == 0
    assert collector.get_cache_metrics()["hits"] == 0
    assert collector.get_processing_metrics()["success_count"] == 0
    assert collector.get_error_metrics()["total_requests"] == 0


# ---------------------------------------------------------------------------
# Redis exception paths — lines 217-218, 242-243, 253-254, 286-287, 334-336
# ---------------------------------------------------------------------------


def test_record_cache_miss_swallows_redis_exception(mock_redis):
    """Redis failure in record_cache_miss is caught and logged (lines 217-218)."""
    mock_redis.incr.side_effect = Exception("Redis down")
    c = MetricsCollector(redis_client=mock_redis)
    # Should not raise
    c.record_cache_miss()
    assert c.get_cache_metrics()["misses"] == 1


def test_record_processing_success_swallows_redis_exception(mock_redis):
    """Redis failure in record_processing_success is caught (lines 242-243)."""
    mock_redis.incr.side_effect = Exception("Redis down")
    c = MetricsCollector(redis_client=mock_redis)
    c.record_processing_success()
    assert c.get_processing_metrics()["success_count"] == 1


def test_record_processing_failure_swallows_redis_exception(mock_redis):
    """Redis failure in record_processing_failure is caught (lines 253-254)."""
    mock_redis.incr.side_effect = Exception("Redis down")
    c = MetricsCollector(redis_client=mock_redis)
    c.record_processing_failure()
    assert c.get_processing_metrics()["failure_count"] == 1


def test_record_request_swallows_redis_exception(mock_redis):
    """Redis failure in record_request is caught (lines 286-287)."""
    mock_redis.incr.side_effect = Exception("Redis down")
    c = MetricsCollector(redis_client=mock_redis)
    c.record_request(is_error=True)
    assert c.get_error_metrics()["error_count"] == 1


def test_get_metrics_collector_creates_singleton(caplog):
    """get_metrics_collector creates a MetricsCollector singleton (lines 334-336)."""

    # Reset the singleton
    _mon._metrics_collector = None
    try:
        collector1 = _mon.get_metrics_collector()
        collector2 = _mon.get_metrics_collector()
        assert collector1 is collector2
        assert isinstance(collector1, MetricsCollector)
    finally:
        _mon._metrics_collector = None
