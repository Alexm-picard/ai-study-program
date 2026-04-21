"""
Retry utilities with exponential backoff and circuit breaker pattern.

This module provides retry logic for handling transient failures in external
service calls (embedding API, database connections, etc.).
"""

import logging
import time
from collections.abc import Callable
from datetime import datetime, timezone
from enum import Enum
from functools import wraps
from typing import Optional, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


class CircuitState(str, Enum):
    """Circuit breaker states."""

    CLOSED = "CLOSED"  # Normal operation
    OPEN = "OPEN"  # Failing, reject requests
    HALF_OPEN = "HALF_OPEN"  # Testing if service recovered


class CircuitBreakerError(Exception):
    """Exception raised when circuit breaker is open."""

    pass


class CircuitBreaker:
    """
    Circuit breaker pattern implementation for external services.

    Prevents cascading failures by stopping requests to failing services.
    """

    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: int = 60,
        expected_exception: type[BaseException] = Exception,
    ):
        """
        Initialize circuit breaker.

        Args:
            failure_threshold: Number of failures before opening circuit
            recovery_timeout: Seconds to wait before attempting recovery
            expected_exception: Exception type to count as failure
        """
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.expected_exception = expected_exception

        self.failure_count = 0
        self.last_failure_time: Optional[datetime] = None
        self.state = CircuitState.CLOSED

    def call(self, func: Callable[..., T], *args, **kwargs) -> T:
        """
        Execute function with circuit breaker protection.

        Args:
            func: Function to execute
            *args: Positional arguments for function
            **kwargs: Keyword arguments for function

        Returns:
            Function result

        Raises:
            CircuitBreakerError: If circuit is open
        """
        if self.state == CircuitState.OPEN:
            if self._should_attempt_reset():
                self.state = CircuitState.HALF_OPEN
                logger.info("Circuit breaker entering HALF_OPEN state")
            else:
                raise CircuitBreakerError(
                    f"Circuit breaker is OPEN. Service unavailable. "
                    f"Will retry after {self.recovery_timeout} seconds."
                )

        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result

        except self.expected_exception:
            self._on_failure()
            raise

    def _should_attempt_reset(self) -> bool:
        """Check if enough time has passed to attempt reset."""
        if self.last_failure_time is None:
            return True

        elapsed = (datetime.now(timezone.utc) - self.last_failure_time).total_seconds()
        return elapsed >= self.recovery_timeout

    def _on_success(self) -> None:
        """Handle successful call."""
        if self.state == CircuitState.HALF_OPEN:
            logger.info("Circuit breaker recovered, entering CLOSED state")

        self.failure_count = 0
        self.state = CircuitState.CLOSED

    def _on_failure(self) -> None:
        """Handle failed call."""
        self.failure_count += 1
        self.last_failure_time = datetime.now(timezone.utc)

        if self.failure_count >= self.failure_threshold:
            self.state = CircuitState.OPEN
            logger.error("Circuit breaker opened after %s failures", self.failure_count)


def retry_with_exponential_backoff(
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0,
    exceptions: tuple = (Exception,),
):
    """
    Decorator for retrying functions with exponential backoff.

    Args:
        max_retries: Maximum number of retry attempts
        base_delay: Initial delay in seconds
        max_delay: Maximum delay in seconds
        exponential_base: Base for exponential calculation
        exceptions: Tuple of exception types to catch and retry

    Example:
        @retry_with_exponential_backoff(max_retries=3, base_delay=1.0)
        def call_api():
            return api.request()
    """

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> T:
            last_exception = None

            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)

                except exceptions as e:
                    last_exception = e

                    if attempt == max_retries:
                        logger.error(
                            f"{func.__name__} failed after {max_retries} attempts: {str(e)}"
                        )
                        raise

                    # Calculate delay with exponential backoff
                    delay = min(base_delay * (exponential_base**attempt), max_delay)

                    logger.warning(
                        f"{func.__name__} failed (attempt {attempt + 1}/{max_retries}): {str(e)}. "
                        f"Retrying in {delay:.2f} seconds..."
                    )

                    time.sleep(delay)

            # Should never reach here, but just in case
            raise last_exception or RuntimeError("Retry exhausted")

        return wrapper

    return decorator


# Global circuit breakers for external services
embedding_api_circuit_breaker = CircuitBreaker(
    failure_threshold=5,
    recovery_timeout=60,
    expected_exception=Exception,
)


def get_embedding_circuit_breaker() -> CircuitBreaker:
    """Get circuit breaker for embedding API."""
    return embedding_api_circuit_breaker


class AsyncCircuitBreaker:
    """Async-compatible circuit breaker for use with async/await services."""

    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: int = 60,
        expected_exception: type = Exception,
    ):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.expected_exception = expected_exception
        self.failure_count = 0
        self.last_failure_time: Optional[datetime] = None
        self.state = CircuitState.CLOSED

    @property
    def is_open(self) -> bool:
        return self.state == CircuitState.OPEN and not self._should_attempt_reset()

    def _should_attempt_reset(self) -> bool:
        if self.last_failure_time is None:
            return True
        elapsed = (datetime.now(timezone.utc) - self.last_failure_time).total_seconds()
        return elapsed >= self.recovery_timeout

    def pre_check(self) -> None:
        """Check circuit state before making a call. Raises if open."""
        if self.state == CircuitState.OPEN:
            if self._should_attempt_reset():
                self.state = CircuitState.HALF_OPEN
                logger.info("Async circuit breaker entering HALF_OPEN state")
            else:
                raise CircuitBreakerError(
                    f"Circuit breaker is OPEN. Will retry after {self.recovery_timeout}s."
                )

    def on_success(self) -> None:
        if self.state == CircuitState.HALF_OPEN:
            logger.info("Async circuit breaker recovered, entering CLOSED state")
        self.failure_count = 0
        self.state = CircuitState.CLOSED

    def on_failure(self) -> None:
        self.failure_count += 1
        self.last_failure_time = datetime.now(timezone.utc)
        if self.failure_count >= self.failure_threshold:
            self.state = CircuitState.OPEN
            logger.error("Async circuit breaker opened after %s failures", self.failure_count)


async def async_retry_with_backoff(
    coro_func,
    *args,
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
    retryable_status_codes: tuple = (429, 503, 502),
    circuit_breaker: Optional[AsyncCircuitBreaker] = None,
    **kwargs,
):
    """
    Retry an async callable with exponential backoff and optional circuit breaker.

    Retries on httpx.HTTPStatusError for specific status codes and on
    httpx.RequestError (connection failures, timeouts).

    Args:
        coro_func: Async callable to invoke.
        max_retries: Maximum retry attempts after the initial call.
        base_delay: Initial backoff delay in seconds.
        max_delay: Cap on backoff delay.
        retryable_status_codes: HTTP status codes that trigger a retry.
        circuit_breaker: Optional AsyncCircuitBreaker instance.
    """
    import httpx

    last_exception: Optional[Exception] = None

    for attempt in range(max_retries + 1):
        if circuit_breaker:
            circuit_breaker.pre_check()

        try:
            result = await coro_func(*args, **kwargs)
            if circuit_breaker:
                circuit_breaker.on_success()
            return result

        except httpx.HTTPStatusError as exc:
            last_exception = exc
            status = exc.response.status_code
            if status not in retryable_status_codes or attempt == max_retries:
                if circuit_breaker:
                    circuit_breaker.on_failure()
                raise
            logger.warning(
                "LLM API returned %d (attempt %d/%d), retrying in %.1fs...",
                status,
                attempt + 1,
                max_retries + 1,
                min(base_delay * (2**attempt), max_delay),
            )

        except httpx.RequestError as exc:
            last_exception = exc
            if attempt == max_retries:
                if circuit_breaker:
                    circuit_breaker.on_failure()
                raise
            logger.warning(
                "LLM API request error (attempt %d/%d): %s, retrying...",
                attempt + 1,
                max_retries + 1,
                str(exc),
            )

        import asyncio

        delay = min(base_delay * (2**attempt), max_delay)
        await asyncio.sleep(delay)

    raise last_exception  # type: ignore[misc]


# Global circuit breaker for LLM API
llm_api_circuit_breaker = AsyncCircuitBreaker(
    failure_threshold=5,
    recovery_timeout=60,
    expected_exception=Exception,
)


def get_llm_circuit_breaker() -> AsyncCircuitBreaker:
    """Get circuit breaker for LLM API."""
    return llm_api_circuit_breaker
