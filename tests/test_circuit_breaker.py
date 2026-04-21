"""Tests for services/circuit_breaker.py — state machine transitions."""

import threading
import time

import pytest

from services.circuit_breaker import (
    CircuitBreaker,
    CircuitOpenError,
    CircuitState,
    all_breaker_statuses,
    get_embedding_breaker,
    get_llm_breaker,
    get_storage_breaker,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _always_ok(*args, **kwargs):
    return "ok"


def _always_fail(*args, **kwargs):
    raise ValueError("boom")


# ---------------------------------------------------------------------------
# Initial state
# ---------------------------------------------------------------------------


def test_initial_state_is_closed():
    cb = CircuitBreaker("test", failure_threshold=3, recovery_timeout=30.0)
    assert cb.state == CircuitState.CLOSED


def test_status_snapshot_closed():
    cb = CircuitBreaker("test_status", failure_threshold=3, recovery_timeout=30.0)
    snap = cb.status()
    assert snap["state"] == "closed"
    assert snap["failure_count"] == 0
    assert snap["retry_after_seconds"] is None


# ---------------------------------------------------------------------------
# CLOSED → OPEN transition
# ---------------------------------------------------------------------------


def test_successful_call_in_closed_state():
    cb = CircuitBreaker("ok_cb", failure_threshold=3)
    result = cb.call(_always_ok)
    assert result == "ok"
    assert cb.state == CircuitState.CLOSED


def test_failures_below_threshold_stay_closed():
    cb = CircuitBreaker("below_thresh", failure_threshold=3)
    for _ in range(2):
        with pytest.raises(ValueError):
            cb.call(_always_fail)
    assert cb.state == CircuitState.CLOSED


def test_reaches_threshold_trips_to_open():
    cb = CircuitBreaker("trip_test", failure_threshold=3)
    for _ in range(3):
        with pytest.raises(ValueError):
            cb.call(_always_fail)
    assert cb.state == CircuitState.OPEN


def test_open_circuit_raises_circuit_open_error():
    cb = CircuitBreaker("open_fast_fail", failure_threshold=1)
    with pytest.raises(ValueError):
        cb.call(_always_fail)
    assert cb.state == CircuitState.OPEN
    with pytest.raises(CircuitOpenError):
        cb.call(_always_ok)


def test_circuit_open_error_contains_name():
    cb = CircuitBreaker("my_svc", failure_threshold=1)
    with pytest.raises(ValueError):
        cb.call(_always_fail)
    try:
        cb.call(_always_ok)
    except CircuitOpenError as exc:
        assert "my_svc" in str(exc)
        assert exc.name == "my_svc"


# ---------------------------------------------------------------------------
# OPEN → HALF_OPEN transition (timeout)
# ---------------------------------------------------------------------------


def test_open_transitions_to_half_open_after_timeout():
    cb = CircuitBreaker("half_open_test", failure_threshold=1, recovery_timeout=0.05)
    with pytest.raises(ValueError):
        cb.call(_always_fail)
    assert cb.state == CircuitState.OPEN
    time.sleep(0.06)
    assert cb.state == CircuitState.HALF_OPEN


def test_half_open_success_closes_circuit():
    cb = CircuitBreaker("recover", failure_threshold=1, recovery_timeout=0.05)
    with pytest.raises(ValueError):
        cb.call(_always_fail)
    time.sleep(0.06)
    result = cb.call(_always_ok)
    assert result == "ok"
    assert cb.state == CircuitState.CLOSED
    assert cb._failure_count == 0


def test_half_open_failure_reopens_circuit():
    cb = CircuitBreaker("reopen", failure_threshold=1, recovery_timeout=0.05)
    with pytest.raises(ValueError):
        cb.call(_always_fail)
    time.sleep(0.06)
    assert cb.state == CircuitState.HALF_OPEN
    with pytest.raises(ValueError):
        cb.call(_always_fail)
    assert cb.state == CircuitState.OPEN


# ---------------------------------------------------------------------------
# CLOSED recovery: success resets failure count
# ---------------------------------------------------------------------------


def test_success_resets_failure_count():
    cb = CircuitBreaker("reset_test", failure_threshold=5)
    # 4 failures (below threshold)
    for _ in range(4):
        with pytest.raises(ValueError):
            cb.call(_always_fail)
    # one success → count resets
    cb.call(_always_ok)
    assert cb._failure_count == 0
    assert cb.state == CircuitState.CLOSED


# ---------------------------------------------------------------------------
# expected_exception filtering
# ---------------------------------------------------------------------------


def test_non_expected_exception_does_not_count_as_failure():
    """If expected_exception is ValueError, a TypeError should pass through
    without incrementing the failure counter."""
    cb = CircuitBreaker(
        "typed_cb",
        failure_threshold=2,
        expected_exception=ValueError,
    )

    def raise_type_error():
        raise TypeError("not a value error")

    with pytest.raises(TypeError):
        cb.call(raise_type_error)

    # failure_count should still be 0 because TypeError is not the expected exception
    # (Python's except clause won't catch it, so it propagates without calling _on_failure)
    assert cb._failure_count == 0
    assert cb.state == CircuitState.CLOSED


# ---------------------------------------------------------------------------
# @protect decorator
# ---------------------------------------------------------------------------


def test_protect_decorator_wraps_function():
    cb = CircuitBreaker("decorator_cb", failure_threshold=3)

    @cb.protect
    def my_func(x):
        return x * 2

    assert my_func(5) == 10
    assert cb.state == CircuitState.CLOSED


def test_protect_decorator_trips_on_failures():
    cb = CircuitBreaker("decorator_trip", failure_threshold=2)

    @cb.protect
    def fail_func():
        raise RuntimeError("bad")

    for _ in range(2):
        with pytest.raises(RuntimeError):
            fail_func()

    assert cb.state == CircuitState.OPEN
    with pytest.raises(CircuitOpenError):
        fail_func()


# ---------------------------------------------------------------------------
# Thread safety
# ---------------------------------------------------------------------------


def test_concurrent_calls_do_not_corrupt_state():
    """Multiple threads hitting a breaker simultaneously must not leave it
    in an inconsistent state (e.g., failure_count > threshold with CLOSED state)."""
    cb = CircuitBreaker("thread_safe", failure_threshold=10, recovery_timeout=60.0)
    errors = []

    def worker():
        try:
            cb.call(_always_fail)
        except (ValueError, CircuitOpenError):
            pass
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors, f"Unexpected exceptions: {errors}"
    # State should be either CLOSED or OPEN — never HALF_OPEN without timeout
    assert cb.state in (CircuitState.CLOSED, CircuitState.OPEN)


# ---------------------------------------------------------------------------
# status() when OPEN
# ---------------------------------------------------------------------------


def test_status_open_circuit_includes_retry_after():
    cb = CircuitBreaker("status_open", failure_threshold=1, recovery_timeout=30.0)
    with pytest.raises(ValueError):
        cb.call(_always_fail)
    snap = cb.status()
    assert snap["state"] == "open"
    assert snap["retry_after_seconds"] is not None
    assert snap["retry_after_seconds"] > 0


# ---------------------------------------------------------------------------
# Singleton getters
# ---------------------------------------------------------------------------


def test_get_llm_breaker_returns_same_instance():
    b1 = get_llm_breaker()
    b2 = get_llm_breaker()
    assert b1 is b2


def test_get_embedding_breaker_returns_same_instance():
    b1 = get_embedding_breaker()
    b2 = get_embedding_breaker()
    assert b1 is b2


def test_get_storage_breaker_returns_same_instance():
    b1 = get_storage_breaker()
    b2 = get_storage_breaker()
    assert b1 is b2


def test_all_breaker_statuses_returns_list():
    statuses = all_breaker_statuses()
    assert isinstance(statuses, list)
    assert len(statuses) >= 3
    for s in statuses:
        assert "name" in s
        assert "state" in s
        assert "failure_count" in s
