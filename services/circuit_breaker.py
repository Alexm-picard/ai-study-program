"""
Circuit breaker for external service calls.

Protects the application from cascading failures when a dependency
(LLM inference, embedding generation, Supabase Storage) becomes
unavailable or excessively slow.

State machine:
    CLOSED   → normal operation; failures increment a counter
    OPEN     → fast-fail all calls for ``recovery_timeout`` seconds
    HALF_OPEN → one probe request is allowed through; success → CLOSED,
                failure → OPEN (resets timeout)

Usage:
    breaker = CircuitBreaker("cloudflare_llm", failure_threshold=5)

    @breaker.protect
    def call_llm(prompt: str) -> str:
        return llm_client.generate(prompt)

Or inline:
    result = breaker.call(llm_client.generate, prompt)

When the circuit is OPEN, ``CircuitOpenError`` is raised immediately
instead of waiting for a network timeout.
"""

import logging
import threading
import time
from collections.abc import Callable
from enum import Enum
from functools import wraps
from typing import Any

logger = logging.getLogger(__name__)


class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitOpenError(RuntimeError):
    """Raised when a call is rejected because the circuit is OPEN."""

    def __init__(self, name: str, retry_after: float):
        self.name = name
        self.retry_after = retry_after
        super().__init__(f"Circuit '{name}' is OPEN. Retry after {retry_after:.1f}s.")


class CircuitBreaker:
    """
    Thread-safe circuit breaker.

    Args:
        name:               Human-readable service name (used in logs/errors).
        failure_threshold:  Number of consecutive failures before tripping.
        recovery_timeout:   Seconds to wait in OPEN before probing (HALF_OPEN).
        expected_exception: Exception type(s) that count as failures.
                            Defaults to ``Exception`` (all exceptions).
    """

    def __init__(
        self,
        name: str,
        failure_threshold: int = 5,
        recovery_timeout: float = 30.0,
        expected_exception: type[BaseException] | tuple[type[BaseException], ...] = Exception,
    ):
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.expected_exception = expected_exception

        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._last_failure_time: float | None = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    @property
    def state(self) -> CircuitState:
        with self._lock:
            return self._resolved_state()

    def call(self, func: Callable, *args: Any, **kwargs: Any) -> Any:
        """Execute ``func(*args, **kwargs)`` through the circuit breaker."""
        with self._lock:
            state = self._resolved_state()

            if state == CircuitState.OPEN:
                retry_after = self._retry_after()
                raise CircuitOpenError(self.name, retry_after)

            if state == CircuitState.HALF_OPEN:
                # Only one probe at a time — mark as OPEN optimistically;
                # reset to CLOSED on success below.
                logger.info("Circuit '%s': HALF_OPEN probe attempt", self.name)

        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result
        except self.expected_exception as exc:
            self._on_failure(exc)
            raise

    def protect(self, func: Callable) -> Callable:
        """Decorator that wraps a function with this circuit breaker."""

        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            return self.call(func, *args, **kwargs)

        return wrapper

    def status(self) -> dict:
        """Return a JSON-serialisable status snapshot."""
        with self._lock:
            state = self._resolved_state()
            return {
                "name": self.name,
                "state": state.value,
                "failure_count": self._failure_count,
                "failure_threshold": self.failure_threshold,
                "retry_after_seconds": (
                    round(self._retry_after(), 1) if state == CircuitState.OPEN else None
                ),
            }

    # ------------------------------------------------------------------
    # Internal state transitions
    # ------------------------------------------------------------------

    def _resolved_state(self) -> CircuitState:
        """Return current state, promoting OPEN → HALF_OPEN when timeout expires."""
        if self._state == CircuitState.OPEN:
            if (
                self._last_failure_time is not None
                and time.monotonic() - self._last_failure_time >= self.recovery_timeout
            ):
                self._state = CircuitState.HALF_OPEN
                logger.info(
                    "Circuit '%s': OPEN → HALF_OPEN after %.0fs timeout",
                    self.name,
                    self.recovery_timeout,
                )
        return self._state

    def _retry_after(self) -> float:
        """Seconds remaining until HALF_OPEN probe is allowed."""
        if self._last_failure_time is None:
            return 0.0
        elapsed = time.monotonic() - self._last_failure_time
        return max(0.0, self.recovery_timeout - elapsed)

    def _on_success(self) -> None:
        with self._lock:
            if self._state == CircuitState.HALF_OPEN:
                logger.info("Circuit '%s': HALF_OPEN probe succeeded → CLOSED", self.name)
            self._state = CircuitState.CLOSED
            self._failure_count = 0
            self._last_failure_time = None

    def _on_failure(self, exc: BaseException) -> None:
        tripped_to_open = False
        with self._lock:
            self._failure_count += 1
            self._last_failure_time = time.monotonic()

            if self._state == CircuitState.HALF_OPEN:
                self._state = CircuitState.OPEN
                tripped_to_open = True
                logger.warning(
                    "Circuit '%s': HALF_OPEN probe failed (%s) → OPEN",
                    self.name,
                    type(exc).__name__,
                )

            elif (
                self._state == CircuitState.CLOSED and self._failure_count >= self.failure_threshold
            ):
                self._state = CircuitState.OPEN
                tripped_to_open = True
                logger.error(
                    "Circuit '%s': tripped OPEN after %d consecutive failures. " "Last error: %s",
                    self.name,
                    self._failure_count,
                    exc,
                )

        # Metrics publish happens outside the lock so a slow Prometheus
        # registry op can't delay other callers. Best-effort only.
        if tripped_to_open:
            try:
                from api.app_metrics import circuit_breaker_trips_total

                circuit_breaker_trips_total.labels(breaker=self.name).inc()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Application-level circuit breaker singletons
# ---------------------------------------------------------------------------

_llm_breaker: CircuitBreaker | None = None
_embedding_breaker: CircuitBreaker | None = None
_storage_breaker: CircuitBreaker | None = None
_registry_lock = threading.Lock()


def get_llm_breaker() -> CircuitBreaker:
    global _llm_breaker
    with _registry_lock:
        if _llm_breaker is None:
            _llm_breaker = CircuitBreaker(
                name="cloudflare_llm",
                failure_threshold=5,
                recovery_timeout=30.0,
            )
    return _llm_breaker


def get_embedding_breaker() -> CircuitBreaker:
    global _embedding_breaker
    with _registry_lock:
        if _embedding_breaker is None:
            _embedding_breaker = CircuitBreaker(
                name="cloudflare_embeddings",
                failure_threshold=5,
                recovery_timeout=30.0,
            )
    return _embedding_breaker


def get_storage_breaker() -> CircuitBreaker:
    global _storage_breaker
    with _registry_lock:
        if _storage_breaker is None:
            _storage_breaker = CircuitBreaker(
                name="supabase_storage",
                failure_threshold=3,
                recovery_timeout=60.0,
            )
    return _storage_breaker


def all_breaker_statuses() -> list[dict]:
    """Return status snapshots for all registered circuit breakers.

    Historical note: there are two circuit-breaker implementations in this
    repo. ``services/circuit_breaker.py`` (this file) wraps the Supabase
    Storage client. ``workers/retry_utils.py`` wraps the Cloudflare LLM
    and embedding clients with async-aware variants tuned to the retry
    pattern those services use. The LLM and embedding breakers defined
    further up in this file are retained for legacy callers of
    ``get_llm_breaker`` / ``get_embedding_breaker`` but are NOT the
    breakers actually guarding production traffic — we surface the real
    (workers/retry_utils) ones here so ``/internal/circuit-breakers``
    reflects the true system state.
    """
    breakers: list[dict] = []

    # Supabase storage — owned by this file.
    try:
        breakers.append(get_storage_breaker().status())
    except Exception as exc:  # pragma: no cover — defensive
        logger.debug("Failed to collect storage breaker status: %s", exc)

    # Cloudflare LLM + embedding — owned by workers/retry_utils. Surface
    # them in a shape compatible with this file's ``status()`` dict.
    try:
        from workers.retry_utils import (
            embedding_api_circuit_breaker,
            llm_api_circuit_breaker,
        )

        breakers.append(
            {
                "name": "cloudflare_llm",
                "state": llm_api_circuit_breaker.state.value,
                "failure_count": llm_api_circuit_breaker.failure_count,
                "failure_threshold": llm_api_circuit_breaker.failure_threshold,
                "retry_after_seconds": None,
            }
        )
        breakers.append(
            {
                "name": "cloudflare_embeddings",
                "state": embedding_api_circuit_breaker.state.value,
                "failure_count": embedding_api_circuit_breaker.failure_count,
                "failure_threshold": embedding_api_circuit_breaker.failure_threshold,
                "retry_after_seconds": None,
            }
        )
    except Exception as exc:
        logger.debug("Failed to collect LLM/embedding breaker status: %s", exc)

    return breakers
