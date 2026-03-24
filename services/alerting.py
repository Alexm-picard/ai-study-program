"""Alerting service for monitoring thresholds."""

import logging
from typing import Dict, List, Optional
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from services.monitoring import get_metrics_collector


logger = logging.getLogger(__name__)


class AlertSeverity(Enum):
    """Alert severity levels."""

    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


@dataclass
class Alert:
    """Represents an alert condition."""

    name: str
    severity: AlertSeverity
    message: str
    metric_value: float
    threshold: float
    timestamp: datetime

    def to_dict(self) -> Dict:
        """Convert alert to dictionary."""
        return {
            "name": self.name,
            "severity": self.severity.value,
            "message": self.message,
            "metric_value": self.metric_value,
            "threshold": self.threshold,
            "timestamp": self.timestamp.isoformat(),
        }


class AlertingService:
    """
    Service for checking metrics against thresholds and triggering alerts.

    Monitors:
    - API latency P95 > 5 seconds
    - Error rate > 1%
    - Cache hit rate < 30%
    - Database connection pool > 80%
    """

    # Alert thresholds
    LATENCY_P95_THRESHOLD_MS = 5000  # 5 seconds
    ERROR_RATE_THRESHOLD = 1.0  # 1%
    CACHE_HIT_RATE_THRESHOLD = 30.0  # 30%
    DB_POOL_THRESHOLD = 80.0  # 80%

    def __init__(self):
        """Initialize alerting service."""
        self.metrics_collector = get_metrics_collector()
        self.active_alerts: List[Alert] = []

    def check_all_alerts(self) -> List[Alert]:
        """
        Check all alert conditions and return triggered alerts.

        Returns:
            List of triggered alerts
        """
        alerts = []

        # Check latency alerts
        alerts.extend(self._check_latency_alerts())

        # Check error rate alerts
        error_alert = self._check_error_rate_alert()
        if error_alert:
            alerts.append(error_alert)

        # Check cache hit rate alert
        cache_alert = self._check_cache_hit_rate_alert()
        if cache_alert:
            alerts.append(cache_alert)

        # Check database connection pool alert
        db_alert = self._check_db_pool_alert()
        if db_alert:
            alerts.append(db_alert)

        # Store active alerts
        self.active_alerts = alerts

        # Log alerts
        for alert in alerts:
            if alert.severity == AlertSeverity.CRITICAL:
                logger.critical(f"ALERT: {alert.message}")
            elif alert.severity == AlertSeverity.WARNING:
                logger.warning(f"ALERT: {alert.message}")
            else:
                logger.info(f"ALERT: {alert.message}")

        return alerts

    def _check_latency_alerts(self) -> List[Alert]:
        """
        Check API latency P95 thresholds.

        Returns:
            List of latency alerts
        """
        alerts = []
        latency_metrics = self.metrics_collector.get_all_latency_metrics()

        for endpoint, metrics in latency_metrics.items():
            p95 = metrics.get("p95", 0.0)

            if p95 > self.LATENCY_P95_THRESHOLD_MS:
                alert = Alert(
                    name=f"high_latency_{endpoint}",
                    severity=AlertSeverity.CRITICAL,
                    message=f"API latency P95 for {endpoint} exceeds threshold: {p95:.2f}ms > {self.LATENCY_P95_THRESHOLD_MS}ms",
                    metric_value=p95,
                    threshold=self.LATENCY_P95_THRESHOLD_MS,
                    timestamp=datetime.utcnow(),
                )
                alerts.append(alert)

        return alerts

    def _check_error_rate_alert(self) -> Optional[Alert]:
        """
        Check error rate threshold.

        Returns:
            Alert if error rate exceeds threshold, None otherwise
        """
        error_metrics = self.metrics_collector.get_error_metrics()
        error_rate = error_metrics.get("error_rate", 0.0)

        if error_rate > self.ERROR_RATE_THRESHOLD:
            return Alert(
                name="high_error_rate",
                severity=AlertSeverity.CRITICAL,
                message=f"Error rate exceeds threshold: {error_rate:.2f}% > {self.ERROR_RATE_THRESHOLD}%",
                metric_value=error_rate,
                threshold=self.ERROR_RATE_THRESHOLD,
                timestamp=datetime.utcnow(),
            )

        return None

    def _check_cache_hit_rate_alert(self) -> Optional[Alert]:
        """
        Check cache hit rate threshold.

        Returns:
            Alert if cache hit rate below threshold, None otherwise
        """
        cache_metrics = self.metrics_collector.get_cache_metrics()
        hit_rate = cache_metrics.get("hit_rate", 0.0)

        # Only alert if we have enough samples
        total_requests = cache_metrics.get("hits", 0) + cache_metrics.get("misses", 0)

        if total_requests >= 10 and hit_rate < self.CACHE_HIT_RATE_THRESHOLD:
            return Alert(
                name="low_cache_hit_rate",
                severity=AlertSeverity.WARNING,
                message=f"Cache hit rate below threshold: {hit_rate:.2f}% < {self.CACHE_HIT_RATE_THRESHOLD}%",
                metric_value=hit_rate,
                threshold=self.CACHE_HIT_RATE_THRESHOLD,
                timestamp=datetime.utcnow(),
            )

        return None

    def _check_db_pool_alert(self) -> Optional[Alert]:
        """
        Check database connection pool utilization.

        Returns:
            Alert if pool utilization exceeds threshold, None otherwise
        """
        # FIX: Previously used next(get_db()) which never advances the generator
        # to its finally clause, leaking the DB session. Import the engine pool
        # directly instead — no session needed just to read pool stats.
        try:
            from models.database import get_pool_stats

            stats = get_pool_stats()
            size = stats["pool_size"]
            checked_out = stats["checked_out"]

            if size > 0:
                utilization = (checked_out / size) * 100

                if utilization > self.DB_POOL_THRESHOLD:
                    return Alert(
                        name="high_db_pool_utilization",
                        severity=AlertSeverity.CRITICAL,
                        message=f"Database connection pool utilization exceeds threshold: {utilization:.2f}% > {self.DB_POOL_THRESHOLD}%",
                        metric_value=utilization,
                        threshold=self.DB_POOL_THRESHOLD,
                        timestamp=datetime.utcnow(),
                    )

        except Exception as e:
            logger.error(f"Error checking database pool: {e}")

        return None


# Global alerting service instance
_alerting_service: Optional[AlertingService] = None


def get_alerting_service() -> AlertingService:
    """Get or create the global alerting service instance."""
    global _alerting_service
    if _alerting_service is None:
        _alerting_service = AlertingService()
    return _alerting_service
