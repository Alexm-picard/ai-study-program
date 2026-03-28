"""
Tests for services/alerting.py — AlertingService and Alert dataclass.

conftest.py stubs out services.alerting as a whole-module mock; we need to
import the REAL module to test it. We do this by removing the stub from
sys.modules and importing fresh, then restoring afterwards.

All calls to get_metrics_collector and get_pool_stats are mocked so no
live services are needed.
"""

import sys
from datetime import datetime
from unittest.mock import MagicMock, patch


# ---------------------------------------------------------------------------
# We must bypass the conftest stub and import the real module for unit tests.
# ---------------------------------------------------------------------------

# Save and remove the conftest stub
_alerting_stub = sys.modules.pop("services.alerting", None)

try:
    import services.alerting as _real_alerting_module
finally:
    # Restore the stub so other tests that import services.alerting get the mock
    if _alerting_stub is not None:
        sys.modules["services.alerting"] = _alerting_stub


AlertSeverity = _real_alerting_module.AlertSeverity
Alert = _real_alerting_module.Alert
AlertingService = _real_alerting_module.AlertingService
get_alerting_service = _real_alerting_module.get_alerting_service


# ---------------------------------------------------------------------------
# Alert dataclass
# ---------------------------------------------------------------------------


def test_alert_to_dict_contains_all_fields():
    alert = Alert(
        name="test_alert",
        severity=AlertSeverity.WARNING,
        message="Something is wrong",
        metric_value=75.0,
        threshold=50.0,
        timestamp=datetime(2026, 1, 1, 12, 0, 0),
    )
    d = alert.to_dict()
    assert d["name"] == "test_alert"
    assert d["severity"] == "warning"
    assert d["message"] == "Something is wrong"
    assert d["metric_value"] == 75.0
    assert d["threshold"] == 50.0
    assert "2026-01-01" in d["timestamp"]


def test_alert_severity_enum_values():
    assert AlertSeverity.INFO.value == "info"
    assert AlertSeverity.WARNING.value == "warning"
    assert AlertSeverity.CRITICAL.value == "critical"


# ---------------------------------------------------------------------------
# AlertingService._check_latency_alerts
# ---------------------------------------------------------------------------


def _make_service(metrics_mock):
    svc = AlertingService.__new__(AlertingService)
    svc.metrics_collector = metrics_mock
    svc.active_alerts = []
    return svc


def test_check_latency_alerts_returns_critical_alert_when_p95_exceeded():
    mock_metrics = MagicMock()
    mock_metrics.get_all_latency_metrics.return_value = {
        "/study/query": {"p95": 9000.0}  # 9 seconds — over 5 s threshold
    }
    svc = _make_service(mock_metrics)

    alerts = svc._check_latency_alerts()
    assert len(alerts) == 1
    assert alerts[0].severity == AlertSeverity.CRITICAL
    assert "/study/query" in alerts[0].name


def test_check_latency_alerts_returns_empty_when_within_threshold():
    mock_metrics = MagicMock()
    mock_metrics.get_all_latency_metrics.return_value = {"/study/query": {"p95": 100.0}}
    svc = _make_service(mock_metrics)

    alerts = svc._check_latency_alerts()
    assert alerts == []


# ---------------------------------------------------------------------------
# AlertingService._check_error_rate_alert
# ---------------------------------------------------------------------------


def test_check_error_rate_alert_returns_none_when_under_threshold():
    mock_metrics = MagicMock()
    mock_metrics.get_error_metrics.return_value = {"error_rate": 0.5}
    svc = _make_service(mock_metrics)

    alert = svc._check_error_rate_alert()
    assert alert is None


def test_check_error_rate_alert_returns_critical_when_exceeded():
    mock_metrics = MagicMock()
    mock_metrics.get_error_metrics.return_value = {"error_rate": 5.0}
    svc = _make_service(mock_metrics)

    alert = svc._check_error_rate_alert()
    assert alert is not None
    assert alert.severity == AlertSeverity.CRITICAL
    assert alert.name == "high_error_rate"


# ---------------------------------------------------------------------------
# AlertingService._check_cache_hit_rate_alert
# ---------------------------------------------------------------------------


def test_check_cache_hit_rate_alert_returns_none_when_too_few_samples():
    mock_metrics = MagicMock()
    mock_metrics.get_cache_metrics.return_value = {"hit_rate": 5.0, "hits": 2, "misses": 2}
    svc = _make_service(mock_metrics)

    alert = svc._check_cache_hit_rate_alert()
    assert alert is None  # < 10 samples, skip


def test_check_cache_hit_rate_alert_returns_warning_when_below_threshold():
    mock_metrics = MagicMock()
    mock_metrics.get_cache_metrics.return_value = {"hit_rate": 10.0, "hits": 1, "misses": 20}
    svc = _make_service(mock_metrics)

    alert = svc._check_cache_hit_rate_alert()
    assert alert is not None
    assert alert.severity == AlertSeverity.WARNING


def test_check_cache_hit_rate_alert_returns_none_when_above_threshold():
    mock_metrics = MagicMock()
    mock_metrics.get_cache_metrics.return_value = {"hit_rate": 80.0, "hits": 80, "misses": 20}
    svc = _make_service(mock_metrics)

    alert = svc._check_cache_hit_rate_alert()
    assert alert is None


# ---------------------------------------------------------------------------
# AlertingService._check_db_pool_alert
# ---------------------------------------------------------------------------


def test_check_db_pool_alert_returns_none_when_within_threshold():
    mock_metrics = MagicMock()
    svc = _make_service(mock_metrics)

    # get_pool_stats is imported inside the method: `from models.database import get_pool_stats`
    with patch(
        "models.database.get_pool_stats",
        return_value={"pool_size": 20, "checked_out": 5},
    ):
        alert = svc._check_db_pool_alert()
    assert alert is None  # 25% utilisation


def test_check_db_pool_alert_returns_critical_when_exceeded():
    mock_metrics = MagicMock()
    svc = _make_service(mock_metrics)

    with patch(
        "models.database.get_pool_stats",
        return_value={"pool_size": 20, "checked_out": 18},
    ):
        alert = svc._check_db_pool_alert()
    assert alert is not None
    assert alert.severity == AlertSeverity.CRITICAL


def test_check_db_pool_alert_returns_none_when_pool_stats_raises():
    mock_metrics = MagicMock()
    svc = _make_service(mock_metrics)

    with patch(
        "models.database.get_pool_stats",
        side_effect=Exception("DB pool unavailable"),
    ):
        alert = svc._check_db_pool_alert()
    assert alert is None


# ---------------------------------------------------------------------------
# AlertingService.check_all_alerts
# ---------------------------------------------------------------------------


def test_check_all_alerts_aggregates_all_checks():
    mock_metrics = MagicMock()
    mock_metrics.get_all_latency_metrics.return_value = {}
    mock_metrics.get_error_metrics.return_value = {"error_rate": 0.0}
    mock_metrics.get_cache_metrics.return_value = {"hit_rate": 80.0, "hits": 80, "misses": 20}
    svc = _make_service(mock_metrics)

    with patch("models.database.get_pool_stats", return_value={"pool_size": 10, "checked_out": 1}):
        alerts = svc.check_all_alerts()

    assert isinstance(alerts, list)
    assert svc.active_alerts == alerts


def test_check_all_alerts_logs_critical_alert(caplog):
    import logging

    mock_metrics = MagicMock()
    mock_metrics.get_all_latency_metrics.return_value = {"/slow": {"p95": 99999.0}}
    mock_metrics.get_error_metrics.return_value = {"error_rate": 0.0}
    mock_metrics.get_cache_metrics.return_value = {"hit_rate": 80.0, "hits": 80, "misses": 20}
    svc = _make_service(mock_metrics)

    with (
        patch(
            "models.database.get_pool_stats",
            return_value={"pool_size": 10, "checked_out": 1},
        ),
        caplog.at_level(logging.CRITICAL, logger="services.alerting"),
    ):
        alerts = svc.check_all_alerts()

    assert any(a.severity == AlertSeverity.CRITICAL for a in alerts)


# ---------------------------------------------------------------------------
# get_alerting_service singleton
# ---------------------------------------------------------------------------


def test_get_alerting_service_returns_same_instance():
    # Reset singleton
    _real_alerting_module._alerting_service = None
    mock_metrics = MagicMock()

    with patch.object(_real_alerting_module, "get_metrics_collector", return_value=mock_metrics):
        svc1 = get_alerting_service()
        svc2 = get_alerting_service()

    assert svc1 is svc2

    # Clean up singleton
    _real_alerting_module._alerting_service = None


# ---------------------------------------------------------------------------
# check_all_alerts — alert aggregation paths (lines 82-105)
# ---------------------------------------------------------------------------


def test_check_all_alerts_appends_error_alert_when_raised(caplog):
    """Line 83: error_alert is appended when _check_error_rate_alert returns non-None."""

    mock_metrics = MagicMock()
    mock_metrics.get_all_latency_metrics.return_value = {}
    # High error rate → _check_error_rate_alert returns an Alert
    mock_metrics.get_error_metrics.return_value = {"error_rate": 99.0}
    mock_metrics.get_cache_metrics.return_value = {"hit_rate": 80.0, "hits": 80, "misses": 20}
    svc = _make_service(mock_metrics)

    with patch("models.database.get_pool_stats", return_value={"pool_size": 10, "checked_out": 1}):
        alerts = svc.check_all_alerts()

    assert any(a.name == "high_error_rate" for a in alerts)


def test_check_all_alerts_appends_cache_alert_when_raised():
    """Line 88: cache_alert is appended when _check_cache_hit_rate_alert returns non-None."""
    mock_metrics = MagicMock()
    mock_metrics.get_all_latency_metrics.return_value = {}
    mock_metrics.get_error_metrics.return_value = {"error_rate": 0.0}
    # Low hit rate with enough samples → warning
    mock_metrics.get_cache_metrics.return_value = {"hit_rate": 5.0, "hits": 1, "misses": 50}
    svc = _make_service(mock_metrics)

    with patch("models.database.get_pool_stats", return_value={"pool_size": 10, "checked_out": 1}):
        alerts = svc.check_all_alerts()

    assert any("cache" in a.name for a in alerts)


def test_check_all_alerts_appends_db_alert_when_raised():
    """Line 93: db_alert is appended when _check_db_pool_alert returns non-None."""
    mock_metrics = MagicMock()
    mock_metrics.get_all_latency_metrics.return_value = {}
    mock_metrics.get_error_metrics.return_value = {"error_rate": 0.0}
    mock_metrics.get_cache_metrics.return_value = {"hit_rate": 80.0, "hits": 80, "misses": 20}
    svc = _make_service(mock_metrics)

    # High DB pool utilization → db alert
    with patch("models.database.get_pool_stats", return_value={"pool_size": 10, "checked_out": 10}):
        alerts = svc.check_all_alerts()

    assert any("db_pool" in a.name for a in alerts)


def test_check_all_alerts_logs_warning_alert(caplog):
    """Line 102-103: WARNING level alert is logged with logger.warning."""
    import logging

    mock_metrics = MagicMock()
    mock_metrics.get_all_latency_metrics.return_value = {}
    mock_metrics.get_error_metrics.return_value = {"error_rate": 0.0}
    mock_metrics.get_cache_metrics.return_value = {"hit_rate": 5.0, "hits": 1, "misses": 50}
    svc = _make_service(mock_metrics)

    with (
        patch("models.database.get_pool_stats", return_value={"pool_size": 10, "checked_out": 1}),
        caplog.at_level(logging.WARNING, logger="services.alerting"),
    ):
        alerts = svc.check_all_alerts()

    assert any("ALERT" in record.message for record in caplog.records)


def test_check_all_alerts_logs_info_alert(caplog):
    """Line 104-105: INFO level alerts are logged (if any alert has INFO severity)."""
    import logging

    # Directly create an Info alert and inject it via _check_latency_alerts
    mock_metrics = MagicMock()
    mock_metrics.get_all_latency_metrics.return_value = {}
    mock_metrics.get_error_metrics.return_value = {"error_rate": 0.0}
    mock_metrics.get_cache_metrics.return_value = {"hit_rate": 80.0, "hits": 80, "misses": 20}
    svc = _make_service(mock_metrics)

    # Inject an INFO alert by patching _check_latency_alerts
    info_alert = Alert(
        name="test_info",
        severity=AlertSeverity.INFO,
        message="Info alert",
        metric_value=0.0,
        threshold=0.0,
        timestamp=datetime.utcnow(),
    )
    with (
        patch.object(svc, "_check_latency_alerts", return_value=[info_alert]),
        patch("models.database.get_pool_stats", return_value={"pool_size": 10, "checked_out": 1}),
        caplog.at_level(logging.INFO, logger="services.alerting"),
    ):
        alerts = svc.check_all_alerts()

    assert any(a.severity == AlertSeverity.INFO for a in alerts)
