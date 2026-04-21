"""
Unit tests for workers/retry_utils.py — CircuitBreaker and
retry_with_exponential_backoff decorator.

No external dependencies — pure Python logic.  time.sleep is patched to
avoid slowing down the test suite.
"""

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest

from workers.retry_utils import (
    CircuitBreaker,
    CircuitBreakerError,
    CircuitState,
    get_embedding_circuit_breaker,
    retry_with_exponential_backoff,
)

# ---------------------------------------------------------------------------
# CircuitBreaker — initial state
# ---------------------------------------------------------------------------


def test_circuit_breaker_starts_closed():
    cb = CircuitBreaker()
    assert cb.state == CircuitState.CLOSED


def test_circuit_breaker_starts_with_zero_failures():
    cb = CircuitBreaker()
    assert cb.failure_count == 0


def test_circuit_breaker_starts_with_no_last_failure_time():
    cb = CircuitBreaker()
    assert cb.last_failure_time is None


# ---------------------------------------------------------------------------
# CircuitBreaker — successful calls
# ---------------------------------------------------------------------------


def test_circuit_breaker_call_returns_function_result():
    cb = CircuitBreaker()
    result = cb.call(lambda: 42)
    assert result == 42


def test_circuit_breaker_call_passes_args_to_function():
    cb = CircuitBreaker()
    result = cb.call(lambda x, y: x + y, 3, 4)
    assert result == 7


def test_circuit_breaker_stays_closed_after_success():
    cb = CircuitBreaker()
    cb.call(lambda: "ok")
    assert cb.state == CircuitState.CLOSED


def test_circuit_breaker_resets_failure_count_after_success():
    cb = CircuitBreaker(failure_threshold=5)
    # Add some failures first (not enough to open)
    for _ in range(3):
        try:
            cb.call(lambda: (_ for _ in ()).throw(ValueError("fail")))
        except ValueError:
            pass
    assert cb.failure_count == 3
    # Now a success should reset
    cb.call(lambda: "ok")
    assert cb.failure_count == 0


# ---------------------------------------------------------------------------
# CircuitBreaker — failure tracking
# ---------------------------------------------------------------------------


def test_circuit_breaker_increments_failure_count_on_exception():
    cb = CircuitBreaker(failure_threshold=5)
    try:
        cb.call(lambda: (_ for _ in ()).throw(ValueError("fail")))
    except ValueError:
        pass
    assert cb.failure_count == 1


def test_circuit_breaker_opens_after_threshold_failures():
    cb = CircuitBreaker(failure_threshold=3)
    for _ in range(3):
        try:
            cb.call(lambda: (_ for _ in ()).throw(ValueError("fail")))
        except ValueError:
            pass
    assert cb.state == CircuitState.OPEN


def test_circuit_breaker_records_last_failure_time():
    cb = CircuitBreaker(failure_threshold=5)
    before = datetime.now(timezone.utc)
    try:
        cb.call(lambda: (_ for _ in ()).throw(ValueError("fail")))
    except ValueError:
        pass
    after = datetime.now(timezone.utc)
    assert cb.last_failure_time is not None
    assert before <= cb.last_failure_time <= after


def test_circuit_breaker_reraises_exception_from_called_function():
    cb = CircuitBreaker()
    with pytest.raises(RuntimeError, match="boom"):
        cb.call(lambda: (_ for _ in ()).throw(RuntimeError("boom")))


# ---------------------------------------------------------------------------
# CircuitBreaker — open state
# ---------------------------------------------------------------------------


def test_circuit_breaker_raises_circuit_breaker_error_when_open():
    cb = CircuitBreaker(failure_threshold=1, recovery_timeout=9999)
    try:
        cb.call(lambda: (_ for _ in ()).throw(ValueError("fail")))
    except ValueError:
        pass
    assert cb.state == CircuitState.OPEN

    with pytest.raises(CircuitBreakerError):
        cb.call(lambda: "should not run")


def test_circuit_breaker_open_does_not_call_function():
    cb = CircuitBreaker(failure_threshold=1, recovery_timeout=9999)
    try:
        cb.call(lambda: (_ for _ in ()).throw(ValueError("fail")))
    except ValueError:
        pass
    mock_fn = MagicMock(return_value="result")
    try:
        cb.call(mock_fn)
    except CircuitBreakerError:
        pass
    mock_fn.assert_not_called()


# ---------------------------------------------------------------------------
# CircuitBreaker — half-open recovery
# ---------------------------------------------------------------------------


def test_circuit_breaker_transitions_to_half_open_after_recovery_timeout():
    cb = CircuitBreaker(failure_threshold=1, recovery_timeout=0)
    try:
        cb.call(lambda: (_ for _ in ()).throw(ValueError("fail")))
    except ValueError:
        pass
    # Manually set last_failure_time to be well in the past
    cb.last_failure_time = datetime.now(timezone.utc) - timedelta(seconds=100)

    # Next call should transition to HALF_OPEN and attempt to execute
    result = cb.call(lambda: "recovered")
    assert result == "recovered"
    assert cb.state == CircuitState.CLOSED


def test_circuit_breaker_remains_open_before_recovery_timeout():
    cb = CircuitBreaker(failure_threshold=1, recovery_timeout=9999)
    try:
        cb.call(lambda: (_ for _ in ()).throw(ValueError("fail")))
    except ValueError:
        pass
    assert cb.state == CircuitState.OPEN
    with pytest.raises(CircuitBreakerError):
        cb.call(lambda: "test")


def test_circuit_breaker_half_open_failure_reopens_circuit():
    cb = CircuitBreaker(failure_threshold=1, recovery_timeout=0)
    try:
        cb.call(lambda: (_ for _ in ()).throw(ValueError("fail")))
    except ValueError:
        pass
    cb.last_failure_time = datetime.now(timezone.utc) - timedelta(seconds=100)
    # Now in HALF_OPEN — another failure should re-open
    try:
        cb.call(lambda: (_ for _ in ()).throw(ValueError("fail again")))
    except ValueError:
        pass
    assert cb.state == CircuitState.OPEN


# ---------------------------------------------------------------------------
# CircuitBreaker — _should_attempt_reset
# ---------------------------------------------------------------------------


def test_should_attempt_reset_returns_true_when_no_failure_time():
    cb = CircuitBreaker()
    assert cb._should_attempt_reset() is True


def test_should_attempt_reset_returns_false_before_timeout():
    cb = CircuitBreaker(recovery_timeout=9999)
    cb.last_failure_time = datetime.now(timezone.utc)
    assert cb._should_attempt_reset() is False


def test_should_attempt_reset_returns_true_after_timeout():
    cb = CircuitBreaker(recovery_timeout=1)
    cb.last_failure_time = datetime.now(timezone.utc) - timedelta(seconds=100)
    assert cb._should_attempt_reset() is True


# ---------------------------------------------------------------------------
# retry_with_exponential_backoff decorator
# ---------------------------------------------------------------------------


def test_retry_decorator_returns_value_on_first_success():
    @retry_with_exponential_backoff(max_retries=3, base_delay=0.01)
    def always_succeeds():
        return "done"

    assert always_succeeds() == "done"


@patch("workers.retry_utils.time.sleep")
def test_retry_decorator_retries_on_exception(mock_sleep):
    call_count = [0]

    @retry_with_exponential_backoff(max_retries=3, base_delay=0.01)
    def fails_twice_then_succeeds():
        call_count[0] += 1
        if call_count[0] < 3:
            raise ValueError("temporary failure")
        return "ok"

    result = fails_twice_then_succeeds()
    assert result == "ok"
    assert call_count[0] == 3


@patch("workers.retry_utils.time.sleep")
def test_retry_decorator_raises_after_max_retries(mock_sleep):
    @retry_with_exponential_backoff(max_retries=2, base_delay=0.01)
    def always_fails():
        raise ValueError("always fails")

    with pytest.raises(ValueError, match="always fails"):
        always_fails()


@patch("workers.retry_utils.time.sleep")
def test_retry_decorator_sleeps_between_retries(mock_sleep):
    @retry_with_exponential_backoff(max_retries=2, base_delay=1.0)
    def always_fails():
        raise ValueError("fail")

    try:
        always_fails()
    except ValueError:
        pass

    # Should sleep between retry attempts
    assert mock_sleep.called


@patch("workers.retry_utils.time.sleep")
def test_retry_decorator_sleep_time_is_exponential(mock_sleep):
    """base_delay * (exponential_base ** attempt) should grow."""
    calls = []

    @retry_with_exponential_backoff(max_retries=3, base_delay=1.0, exponential_base=2.0)
    def always_fails():
        raise ValueError("fail")

    try:
        always_fails()
    except ValueError:
        pass

    sleep_durations = [call.args[0] for call in mock_sleep.call_args_list]
    # Each sleep should be at least as long as the previous one
    for i in range(1, len(sleep_durations)):
        assert sleep_durations[i] >= sleep_durations[i - 1]


@patch("workers.retry_utils.time.sleep")
def test_retry_decorator_caps_delay_at_max_delay(mock_sleep):
    @retry_with_exponential_backoff(
        max_retries=5, base_delay=100.0, max_delay=10.0, exponential_base=2.0
    )
    def always_fails():
        raise ValueError("fail")

    try:
        always_fails()
    except ValueError:
        pass

    for call in mock_sleep.call_args_list:
        assert call.args[0] <= 10.0


@patch("workers.retry_utils.time.sleep")
def test_retry_decorator_only_catches_specified_exceptions(mock_sleep):
    """When exceptions tuple is restrictive, unspecified errors propagate immediately."""

    @retry_with_exponential_backoff(max_retries=3, base_delay=0.01, exceptions=(ValueError,))
    def raises_runtime_error():
        raise RuntimeError("different error")

    with pytest.raises(RuntimeError, match="different error"):
        raises_runtime_error()

    # Should not have slept at all (no retry)
    mock_sleep.assert_not_called()


@patch("workers.retry_utils.time.sleep")
def test_retry_decorator_passes_args_and_kwargs_to_function(mock_sleep):
    @retry_with_exponential_backoff(max_retries=1, base_delay=0.01)
    def add(x, y=10):
        return x + y

    assert add(5, y=3) == 8


def test_retry_decorator_preserves_function_name():
    @retry_with_exponential_backoff(max_retries=1, base_delay=0.01)
    def my_special_function():
        return "ok"

    assert my_special_function.__name__ == "my_special_function"


# ---------------------------------------------------------------------------
# get_embedding_circuit_breaker — singleton
# ---------------------------------------------------------------------------


def test_get_embedding_circuit_breaker_returns_circuit_breaker_instance():
    cb = get_embedding_circuit_breaker()
    assert isinstance(cb, CircuitBreaker)


def test_get_embedding_circuit_breaker_returns_same_instance():
    cb1 = get_embedding_circuit_breaker()
    cb2 = get_embedding_circuit_breaker()
    assert cb1 is cb2
