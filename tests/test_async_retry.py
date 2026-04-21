"""Tests for workers/retry_utils.py — AsyncCircuitBreaker and async_retry_with_backoff."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from workers.retry_utils import (
    AsyncCircuitBreaker,
    CircuitBreakerError,
    CircuitState,
    async_retry_with_backoff,
)

# ---------------------------------------------------------------------------
# AsyncCircuitBreaker
# ---------------------------------------------------------------------------


def test_async_cb_starts_closed():
    cb = AsyncCircuitBreaker(failure_threshold=3, recovery_timeout=60)
    assert cb.state == CircuitState.CLOSED
    assert not cb.is_open


def test_async_cb_opens_after_threshold():
    cb = AsyncCircuitBreaker(failure_threshold=3, recovery_timeout=60)
    for _ in range(3):
        cb.on_failure()
    assert cb.state == CircuitState.OPEN


def test_async_cb_resets_on_success():
    cb = AsyncCircuitBreaker(failure_threshold=3)
    cb.on_failure()
    cb.on_failure()
    cb.on_success()
    assert cb.state == CircuitState.CLOSED
    assert cb.failure_count == 0


def test_async_cb_pre_check_raises_when_open():
    cb = AsyncCircuitBreaker(failure_threshold=1, recovery_timeout=9999)
    cb.on_failure()
    with pytest.raises(CircuitBreakerError):
        cb.pre_check()


def test_async_cb_half_open_after_recovery_timeout():
    from datetime import datetime, timedelta, timezone

    cb = AsyncCircuitBreaker(failure_threshold=1, recovery_timeout=1)
    cb.on_failure()
    # Simulate time passing
    cb.last_failure_time = datetime.now(timezone.utc) - timedelta(seconds=5)
    cb.pre_check()  # should not raise, enters HALF_OPEN
    assert cb.state == CircuitState.HALF_OPEN


# ---------------------------------------------------------------------------
# async_retry_with_backoff
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_retry_succeeds_first_try():
    fn = AsyncMock(return_value="ok")
    result = await async_retry_with_backoff(fn, max_retries=3)
    assert result == "ok"
    assert fn.call_count == 1


@pytest.mark.asyncio
async def test_retry_retries_on_request_error():
    import httpx

    fn = AsyncMock(side_effect=[httpx.RequestError("fail"), "ok"])
    with patch("asyncio.sleep", new_callable=AsyncMock):
        result = await async_retry_with_backoff(fn, max_retries=3, base_delay=0.01)
    assert result == "ok"
    assert fn.call_count == 2


@pytest.mark.asyncio
async def test_retry_exhaustion_raises():
    import httpx

    fn = AsyncMock(side_effect=httpx.RequestError("persistent"))
    with patch("asyncio.sleep", new_callable=AsyncMock):
        with pytest.raises(httpx.RequestError):
            await async_retry_with_backoff(fn, max_retries=2, base_delay=0.01)
    assert fn.call_count == 3  # 1 initial + 2 retries


@pytest.mark.asyncio
async def test_retry_does_not_retry_non_retryable_status():
    import httpx

    mock_resp = MagicMock()
    mock_resp.status_code = 400
    exc = httpx.HTTPStatusError("Bad", request=MagicMock(), response=mock_resp)
    fn = AsyncMock(side_effect=exc)

    with pytest.raises(httpx.HTTPStatusError):
        await async_retry_with_backoff(fn, max_retries=3)
    assert fn.call_count == 1


@pytest.mark.asyncio
async def test_retry_retries_429_then_succeeds():
    import httpx

    mock_resp = MagicMock()
    mock_resp.status_code = 429
    exc = httpx.HTTPStatusError("Rate limited", request=MagicMock(), response=mock_resp)
    fn = AsyncMock(side_effect=[exc, exc, "ok"])

    with patch("asyncio.sleep", new_callable=AsyncMock):
        result = await async_retry_with_backoff(fn, max_retries=3, base_delay=0.01)
    assert result == "ok"
    assert fn.call_count == 3


@pytest.mark.asyncio
async def test_retry_with_circuit_breaker_records_failure():
    import httpx

    cb = AsyncCircuitBreaker(failure_threshold=10, recovery_timeout=60)
    fn = AsyncMock(side_effect=httpx.RequestError("fail"))

    with patch("asyncio.sleep", new_callable=AsyncMock):
        with pytest.raises(httpx.RequestError):
            await async_retry_with_backoff(fn, max_retries=1, base_delay=0.01, circuit_breaker=cb)
    assert cb.failure_count > 0
