"""Monitoring and metrics collection service."""

import logging
import statistics
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import Lock
from typing import Optional

from redis import Redis

from api.config import settings

logger = logging.getLogger(__name__)


@dataclass
class LatencyMetrics:
    """Latency metrics for an endpoint."""

    p50: float = 0.0
    p95: float = 0.0
    p99: float = 0.0
    samples: list[float] = field(default_factory=list)

    def update(self, latency: float):
        """Add a latency sample and recalculate percentiles."""
        self.samples.append(latency)

        # Keep only last 1000 samples to avoid memory issues
        if len(self.samples) > 1000:
            self.samples = self.samples[-1000:]

        if self.samples:
            sorted_samples = sorted(self.samples)
            self.p50 = (
                statistics.quantiles(sorted_samples, n=100)[49]
                if len(sorted_samples) >= 2
                else sorted_samples[0]
            )
            self.p95 = (
                statistics.quantiles(sorted_samples, n=100)[94]
                if len(sorted_samples) >= 2
                else sorted_samples[0]
            )
            self.p99 = (
                statistics.quantiles(sorted_samples, n=100)[98]
                if len(sorted_samples) >= 2
                else sorted_samples[0]
            )


@dataclass
class CacheMetrics:
    """Cache hit rate metrics."""

    hits: int = 0
    misses: int = 0

    @property
    def hit_rate(self) -> float:
        """Calculate cache hit rate as percentage."""
        total = self.hits + self.misses
        return (self.hits / total * 100) if total > 0 else 0.0

    def record_hit(self):
        """Record a cache hit."""
        self.hits += 1

    def record_miss(self):
        """Record a cache miss."""
        self.misses += 1


@dataclass
class ProcessingMetrics:
    """Document processing metrics."""

    success_count: int = 0
    failure_count: int = 0

    @property
    def success_rate(self) -> float:
        """Calculate processing success rate as percentage."""
        total = self.success_count + self.failure_count
        return (self.success_count / total * 100) if total > 0 else 0.0

    def record_success(self):
        """Record a successful processing."""
        self.success_count += 1

    def record_failure(self):
        """Record a failed processing."""
        self.failure_count += 1


@dataclass
class ErrorMetrics:
    """Error rate metrics."""

    total_requests: int = 0
    error_count: int = 0

    @property
    def error_rate(self) -> float:
        """Calculate error rate as percentage."""
        return (self.error_count / self.total_requests * 100) if self.total_requests > 0 else 0.0

    def record_request(self, is_error: bool = False):
        """Record a request and whether it was an error."""
        self.total_requests += 1
        if is_error:
            self.error_count += 1


class MetricsCollector:
    """
    Centralized metrics collection service.

    Collects and aggregates metrics for monitoring and alerting:
    - API endpoint latency (P50, P95, P99)
    - Cache hit rate
    - Document processing success rate
    - Error rates
    """

    def __init__(self, redis_client: Optional[Redis] = None):
        """Initialize metrics collector."""
        self.redis_client = redis_client or Redis.from_url(
            settings.redis_url, decode_responses=True
        )

        # In-memory metrics storage
        self._lock = Lock()
        self._endpoint_latencies: dict[str, LatencyMetrics] = defaultdict(LatencyMetrics)
        self._cache_metrics = CacheMetrics()
        self._processing_metrics = ProcessingMetrics()
        self._error_metrics = ErrorMetrics()

    def record_latency(self, endpoint: str, latency_ms: float):
        """
        Record API endpoint latency.

        Args:
            endpoint: API endpoint path (e.g., "/documents/upload")
            latency_ms: Request latency in milliseconds
        """
        with self._lock:
            self._endpoint_latencies[endpoint].update(latency_ms)

        # Also store in Redis for persistence
        try:
            key = f"metrics:latency:{endpoint}"
            timestamp = int(time.time())
            self.redis_client.zadd(key, {str(latency_ms): timestamp})

            # Keep only last hour of data
            one_hour_ago = timestamp - 3600
            self.redis_client.zremrangebyscore(key, 0, one_hour_ago)
            self.redis_client.expire(key, 7200)  # 2 hours TTL
        except Exception as e:
            logger.warning("Failed to store latency metric in Redis: %s", e)

    def get_latency_metrics(self, endpoint: str) -> dict[str, float]:
        """
        Get latency metrics for an endpoint.

        Args:
            endpoint: API endpoint path

        Returns:
            Dictionary with p50, p95, p99 latencies in milliseconds
        """
        with self._lock:
            metrics = self._endpoint_latencies.get(endpoint, LatencyMetrics())
            return {
                "p50": metrics.p50,
                "p95": metrics.p95,
                "p99": metrics.p99,
                "sample_count": len(metrics.samples),
            }

    def get_all_latency_metrics(self) -> dict[str, dict[str, float]]:
        """Get latency metrics for all endpoints."""
        with self._lock:
            return {
                endpoint: {
                    "p50": metrics.p50,
                    "p95": metrics.p95,
                    "p99": metrics.p99,
                    "sample_count": len(metrics.samples),
                }
                for endpoint, metrics in self._endpoint_latencies.items()
            }

    def record_cache_hit(self):
        """Record a cache hit."""
        with self._lock:
            self._cache_metrics.record_hit()

        try:
            self.redis_client.incr("metrics:cache:hits")
            self.redis_client.expire("metrics:cache:hits", 86400)  # 24 hours
        except Exception as e:
            logger.warning("Failed to store cache hit metric: %s", e)

    def record_cache_miss(self):
        """Record a cache miss."""
        with self._lock:
            self._cache_metrics.record_miss()

        try:
            self.redis_client.incr("metrics:cache:misses")
            self.redis_client.expire("metrics:cache:misses", 86400)
        except Exception as e:
            logger.warning("Failed to store cache miss metric: %s", e)

    def get_cache_metrics(self) -> dict[str, float]:
        """
        Get cache hit rate metrics.

        Returns:
            Dictionary with hits, misses, and hit_rate percentage
        """
        with self._lock:
            return {
                "hits": self._cache_metrics.hits,
                "misses": self._cache_metrics.misses,
                "hit_rate": self._cache_metrics.hit_rate,
            }

    def record_processing_success(self):
        """Record a successful document processing."""
        with self._lock:
            self._processing_metrics.record_success()

        try:
            self.redis_client.incr("metrics:processing:success")
            self.redis_client.expire("metrics:processing:success", 86400)
        except Exception as e:
            logger.warning("Failed to store processing success metric: %s", e)

    def record_processing_failure(self):
        """Record a failed document processing."""
        with self._lock:
            self._processing_metrics.record_failure()

        try:
            self.redis_client.incr("metrics:processing:failure")
            self.redis_client.expire("metrics:processing:failure", 86400)
        except Exception as e:
            logger.warning("Failed to store processing failure metric: %s", e)

    def get_processing_metrics(self) -> dict[str, float]:
        """
        Get document processing metrics.

        Returns:
            Dictionary with success_count, failure_count, and success_rate percentage
        """
        with self._lock:
            return {
                "success_count": self._processing_metrics.success_count,
                "failure_count": self._processing_metrics.failure_count,
                "success_rate": self._processing_metrics.success_rate,
            }

    def record_request(self, is_error: bool = False):
        """
        Record an API request and whether it resulted in an error.

        Args:
            is_error: True if request resulted in 5xx error
        """
        with self._lock:
            self._error_metrics.record_request(is_error)

        try:
            self.redis_client.incr("metrics:requests:total")
            if is_error:
                self.redis_client.incr("metrics:requests:errors")
            self.redis_client.expire("metrics:requests:total", 86400)
            self.redis_client.expire("metrics:requests:errors", 86400)
        except Exception as e:
            logger.warning("Failed to store request metric: %s", e)

    def get_error_metrics(self) -> dict[str, float]:
        """
        Get error rate metrics.

        Returns:
            Dictionary with total_requests, error_count, and error_rate percentage
        """
        with self._lock:
            return {
                "total_requests": self._error_metrics.total_requests,
                "error_count": self._error_metrics.error_count,
                "error_rate": self._error_metrics.error_rate,
            }

    def get_all_metrics(self) -> dict:
        """
        Get all metrics in a single call.

        Returns:
            Dictionary containing all metric categories
        """
        return {
            "latency": self.get_all_latency_metrics(),
            "cache": self.get_cache_metrics(),
            "processing": self.get_processing_metrics(),
            "errors": self.get_error_metrics(),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    def flush(self) -> None:
        """Flush metrics on shutdown (no-op for in-memory collector).

        Override in a subclass that writes to an external system (e.g.
        Prometheus push gateway) to ensure data is emitted before exit.
        """

    def reset_metrics(self):
        """Reset all in-memory metrics (for testing)."""
        with self._lock:
            self._endpoint_latencies.clear()
            self._cache_metrics = CacheMetrics()
            self._processing_metrics = ProcessingMetrics()
            self._error_metrics = ErrorMetrics()


# Global metrics collector instance
_metrics_collector: Optional[MetricsCollector] = None


def get_metrics_collector() -> MetricsCollector:
    """Get or create the global metrics collector instance."""
    global _metrics_collector
    if _metrics_collector is None:
        _metrics_collector = MetricsCollector()
    return _metrics_collector
