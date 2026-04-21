"""
Tests for api/middleware.py — RateLimitMiddleware, MetricsMiddleware.

The real Redis client is already patched to raise in conftest.py, so the
RateLimitMiddleware starts with redis_client=None and skips rate limiting.
This lets us test the branches that require an active Redis client by
injecting a mock Redis directly.
"""

from unittest.mock import MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.responses import PlainTextResponse

from api.middleware import (
    RateLimitMiddleware,
)

# ---------------------------------------------------------------------------
# Minimal test app that we can add middleware to without affecting the main app
# ---------------------------------------------------------------------------


def _make_app(response_text: str = "OK") -> FastAPI:
    test_app = FastAPI()

    @test_app.get("/ping")
    def ping():
        return PlainTextResponse(response_text)

    @test_app.get("/health")
    def health():
        return PlainTextResponse("healthy")

    return test_app


# ---------------------------------------------------------------------------
# RateLimitMiddleware — no Redis (fail-open)
# ---------------------------------------------------------------------------


def test_rate_limit_middleware_passes_through_when_no_redis():
    """With redis_client=None, all requests should be allowed through."""
    app = _make_app()
    app.add_middleware(RateLimitMiddleware, redis_client=None)
    c = TestClient(app, raise_server_exceptions=False)
    response = c.get("/ping")
    assert response.status_code == 200


def test_rate_limit_middleware_skips_health_endpoint():
    """Health endpoint is exempt from rate limiting."""
    app = _make_app()
    app.add_middleware(RateLimitMiddleware, redis_client=None)
    c = TestClient(app, raise_server_exceptions=False)
    response = c.get("/health")
    assert response.status_code == 200


# ---------------------------------------------------------------------------
# RateLimitMiddleware — with mock Redis
# ---------------------------------------------------------------------------


def test_rate_limit_middleware_allows_request_when_under_limit():
    mock_redis = MagicMock()
    mock_redis.zremrangebyscore.return_value = None
    mock_redis.zcard.return_value = 0  # under limit
    mock_redis.zadd.return_value = 1
    mock_redis.expire.return_value = True

    app = _make_app()
    app.add_middleware(RateLimitMiddleware, redis_client=mock_redis)
    c = TestClient(app, raise_server_exceptions=False)
    response = c.get("/ping")
    assert response.status_code == 200


def test_rate_limit_middleware_returns_429_when_limit_exceeded():
    mock_redis = MagicMock()
    mock_redis.zremrangebyscore.return_value = None
    mock_redis.zcard.return_value = 9999  # way over limit
    # _get_retry_after
    mock_redis.zrange.return_value = [("member", 1000000.0)]

    app = _make_app()
    app.add_middleware(RateLimitMiddleware, redis_client=mock_redis)
    c = TestClient(app, raise_server_exceptions=False)
    response = c.get("/ping")
    assert response.status_code == 429
    body = response.json()
    assert "Rate limit exceeded" in body["detail"]
    assert "retry_after" in body


def test_rate_limit_middleware_fails_open_when_redis_raises():
    """If the Redis call itself raises, the request should be allowed through."""
    mock_redis = MagicMock()
    mock_redis.zremrangebyscore.side_effect = Exception("Redis exploded")

    app = _make_app()
    app.add_middleware(RateLimitMiddleware, redis_client=mock_redis)
    c = TestClient(app, raise_server_exceptions=False)
    response = c.get("/ping")
    assert response.status_code == 200


def test_rate_limit_check_rate_limit_returns_false_when_at_limit():
    """Direct unit test of _check_rate_limit returns False at capacity."""
    from api.middleware import RateLimitMiddleware as RLM

    mock_redis = MagicMock()
    mock_redis.zremrangebyscore.return_value = None
    mock_redis.zcard.return_value = 100  # at limit (default is 100)
    mock_redis.zrange.return_value = []

    mw = RLM.__new__(RLM)
    mw._ENDPOINT_TIERS = {"default": (100, 60)}
    mw.redis_client = mock_redis

    allowed, remaining, reset_ts = mw._check_rate_limit("user_test", "default", 100, 60)
    assert allowed is False
    assert remaining == 0


def test_rate_limit_check_rate_limit_adds_remaining_header():
    """_check_rate_limit returns (True, remaining, reset) when under limit."""
    from api.middleware import RateLimitMiddleware as RLM

    mock_redis = MagicMock()
    mock_redis.zremrangebyscore.return_value = None
    mock_redis.zcard.return_value = 5  # 5 of 100 used
    mock_redis.zadd.return_value = 1
    mock_redis.expire.return_value = True

    mw = RLM.__new__(RLM)
    mw._ENDPOINT_TIERS = {"default": (100, 60)}
    mw.redis_client = mock_redis

    allowed, remaining, reset_ts = mw._check_rate_limit("user_test", "default", 100, 60)
    assert allowed is True
    assert remaining == 94  # 100 - 5 - 1


def test_rate_limit_redis_failure_falls_back_to_local():
    """When Redis raises, _check_rate_limit falls back to local limiter."""
    from api.middleware import RateLimitMiddleware as RLM

    mock_redis = MagicMock()
    mock_redis.zremrangebyscore.side_effect = Exception("Redis down")

    mw = RLM.__new__(RLM)
    mw._ENDPOINT_TIERS = {"default": (100, 60)}
    mw.redis_client = mock_redis

    allowed, remaining, reset_ts = mw._check_rate_limit("user_local_test", "default", 100, 60)
    assert allowed is True  # local fallback allows the request


# ---------------------------------------------------------------------------
# RateLimitMiddleware — token extraction from Authorization header
# ---------------------------------------------------------------------------


def test_rate_limit_middleware_extracts_user_id_from_valid_token():
    """JWTContextMiddleware sets request.state; RateLimitMiddleware reads it."""
    from api.middleware import JWTContextMiddleware

    mock_redis = MagicMock()
    mock_redis.zremrangebyscore.return_value = None
    mock_redis.zcard.return_value = 0
    mock_redis.zadd.return_value = 1
    mock_redis.expire.return_value = True

    app = _make_app()
    app.add_middleware(RateLimitMiddleware, redis_client=mock_redis)
    app.add_middleware(JWTContextMiddleware)
    c = TestClient(app, raise_server_exceptions=False)

    with patch("api.middleware._validate_clerk_token_sync", return_value={"sub": "user_extracted"}):
        response = c.get("/ping", headers={"Authorization": "Bearer sometoken"})

    assert response.status_code == 200
    call_args = mock_redis.zadd.call_args_list
    assert any("user_extracted" in str(args) for args in call_args)


def test_rate_limit_middleware_falls_back_to_ip_when_token_invalid():
    """Without JWTContextMiddleware setting state, rate limiter falls back to IP."""
    mock_redis = MagicMock()
    mock_redis.zremrangebyscore.return_value = None
    mock_redis.zcard.return_value = 0
    mock_redis.zadd.return_value = 1
    mock_redis.expire.return_value = True

    app = _make_app()
    app.add_middleware(RateLimitMiddleware, redis_client=mock_redis)
    c = TestClient(app, raise_server_exceptions=False)

    response = c.get("/ping", headers={"Authorization": "Bearer badtoken"})
    assert response.status_code == 200
