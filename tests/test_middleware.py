"""
Tests for api/middleware.py — RateLimitMiddleware, AuthenticationMiddleware,
MetricsMiddleware.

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
    AuthenticationMiddleware,
    MetricsMiddleware,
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
    mw.rate_limit = 100
    mw.window_seconds = 60
    mw.redis_client = mock_redis

    result = mw._check_rate_limit("user_test")
    assert result is False


def test_get_retry_after_returns_default_on_redis_error():
    from api.middleware import RateLimitMiddleware as RLM

    mock_redis = MagicMock()
    mock_redis.zrange.side_effect = Exception("Redis down")

    mw = RLM.__new__(RLM)
    mw.rate_limit = 100
    mw.window_seconds = 60
    mw.redis_client = mock_redis

    result = mw._get_retry_after("user_test")
    assert result == 60


def test_get_retry_after_returns_one_when_no_entries():
    from api.middleware import RateLimitMiddleware as RLM

    mock_redis = MagicMock()
    mock_redis.zrange.return_value = []

    mw = RLM.__new__(RLM)
    mw.rate_limit = 100
    mw.window_seconds = 60
    mw.redis_client = mock_redis

    result = mw._get_retry_after("user_test")
    assert result == 1


# ---------------------------------------------------------------------------
# RateLimitMiddleware — token extraction from Authorization header
# ---------------------------------------------------------------------------


def test_rate_limit_middleware_extracts_user_id_from_valid_token():
    """When a valid Clerk token is present, the sub claim is used as identifier."""
    mock_redis = MagicMock()
    mock_redis.zremrangebyscore.return_value = None
    mock_redis.zcard.return_value = 0
    mock_redis.zadd.return_value = 1
    mock_redis.expire.return_value = True

    app = _make_app()
    app.add_middleware(RateLimitMiddleware, redis_client=mock_redis)
    c = TestClient(app, raise_server_exceptions=False)

    with patch("api.middleware.validate_clerk_token", return_value={"sub": "user_extracted"}):
        response = c.get("/ping", headers={"Authorization": "Bearer sometoken"})

    assert response.status_code == 200
    # zadd was called with the rate_limit key that uses the user sub
    call_args = mock_redis.zadd.call_args_list
    assert any("user_extracted" in str(args) for args in call_args)


def test_rate_limit_middleware_falls_back_to_ip_when_token_invalid():
    """If token validation fails, the middleware falls back to IP as identifier."""
    mock_redis = MagicMock()
    mock_redis.zremrangebyscore.return_value = None
    mock_redis.zcard.return_value = 0
    mock_redis.zadd.return_value = 1
    mock_redis.expire.return_value = True

    app = _make_app()
    app.add_middleware(RateLimitMiddleware, redis_client=mock_redis)
    c = TestClient(app, raise_server_exceptions=False)

    with patch("api.middleware.validate_clerk_token", side_effect=Exception("bad token")):
        response = c.get("/ping", headers={"Authorization": "Bearer badtoken"})

    assert response.status_code == 200


# ---------------------------------------------------------------------------
# AuthenticationMiddleware — test via the dispatch method directly
#
# NOTE: AuthenticationMiddleware.PUBLIC_PATHS includes "/" and the dispatch
# uses str.startswith(), so every path (which begins with "/") is treated as
# public — this is a bug in the production code, but we test the actual
# behaviour here rather than the intended behaviour.
# ---------------------------------------------------------------------------


def test_auth_middleware_skips_public_paths():
    """Health endpoint is in PUBLIC_PATHS; dispatch should pass it through."""
    from unittest.mock import AsyncMock, MagicMock
    from starlette.requests import Request

    mw = AuthenticationMiddleware.__new__(AuthenticationMiddleware)

    scope = {
        "type": "http",
        "method": "GET",
        "path": "/health",
        "headers": [],
        "query_string": b"",
        "server": ("testserver", 80),
    }
    request = Request(scope)
    mock_response = MagicMock()
    call_next = AsyncMock(return_value=mock_response)

    import asyncio

    result = asyncio.get_event_loop().run_until_complete(mw.dispatch(request, call_next))
    assert result is mock_response
    call_next.assert_awaited_once()


def test_auth_middleware_returns_401_for_missing_bearer_token():
    """When Authorization header is missing (and path is NOT public), dispatch returns 401."""
    from unittest.mock import AsyncMock
    from starlette.requests import Request

    mw = AuthenticationMiddleware.__new__(AuthenticationMiddleware)

    # Override PUBLIC_PATHS to something that does NOT match /ping
    original_paths = AuthenticationMiddleware.PUBLIC_PATHS
    AuthenticationMiddleware.PUBLIC_PATHS = ["/health"]
    try:
        scope = {
            "type": "http",
            "method": "GET",
            "path": "/ping",
            "headers": [],
            "query_string": b"",
            "server": ("testserver", 80),
        }
        request = Request(scope)
        call_next = AsyncMock()

        import asyncio

        result = asyncio.get_event_loop().run_until_complete(mw.dispatch(request, call_next))
        assert result.status_code == 401
        call_next.assert_not_awaited()
    finally:
        AuthenticationMiddleware.PUBLIC_PATHS = original_paths


def test_auth_middleware_returns_401_for_invalid_token():
    """When token validation raises, dispatch returns 401."""
    from unittest.mock import AsyncMock
    from starlette.requests import Request

    mw = AuthenticationMiddleware.__new__(AuthenticationMiddleware)

    original_paths = AuthenticationMiddleware.PUBLIC_PATHS
    AuthenticationMiddleware.PUBLIC_PATHS = ["/health"]
    try:
        scope = {
            "type": "http",
            "method": "GET",
            "path": "/ping",
            "headers": [(b"authorization", b"Bearer badtoken")],
            "query_string": b"",
            "server": ("testserver", 80),
        }
        request = Request(scope)
        call_next = AsyncMock()

        import asyncio

        with patch("api.middleware.validate_clerk_token", side_effect=Exception("bad token")):
            result = asyncio.get_event_loop().run_until_complete(mw.dispatch(request, call_next))
        assert result.status_code == 401
    finally:
        AuthenticationMiddleware.PUBLIC_PATHS = original_paths


def test_auth_middleware_passes_through_for_valid_token():
    """When token is valid, request.state.user_id is set and call_next is called."""
    from unittest.mock import AsyncMock, MagicMock
    from starlette.requests import Request

    mw = AuthenticationMiddleware.__new__(AuthenticationMiddleware)

    original_paths = AuthenticationMiddleware.PUBLIC_PATHS
    AuthenticationMiddleware.PUBLIC_PATHS = ["/health"]
    try:
        scope = {
            "type": "http",
            "method": "GET",
            "path": "/ping",
            "headers": [(b"authorization", b"Bearer goodtoken")],
            "query_string": b"",
            "server": ("testserver", 80),
        }
        request = Request(scope)
        mock_response = MagicMock()
        call_next = AsyncMock(return_value=mock_response)

        import asyncio

        with (
            patch("api.middleware.validate_clerk_token", return_value={"sub": "user_aaa"}),
            patch("api.middleware.sentry_sdk.set_user"),
        ):
            result = asyncio.get_event_loop().run_until_complete(mw.dispatch(request, call_next))
        assert result is mock_response
        assert request.state.user_id == "user_aaa"
    finally:
        AuthenticationMiddleware.PUBLIC_PATHS = original_paths


def test_auth_middleware_returns_401_when_sub_claim_missing():
    """When the JWT has no 'sub' claim, dispatch returns 401."""
    from unittest.mock import AsyncMock
    from starlette.requests import Request

    mw = AuthenticationMiddleware.__new__(AuthenticationMiddleware)

    original_paths = AuthenticationMiddleware.PUBLIC_PATHS
    AuthenticationMiddleware.PUBLIC_PATHS = ["/health"]
    try:
        scope = {
            "type": "http",
            "method": "GET",
            "path": "/ping",
            "headers": [(b"authorization", b"Bearer nosubtoken")],
            "query_string": b"",
            "server": ("testserver", 80),
        }
        request = Request(scope)
        call_next = AsyncMock()

        import asyncio

        with patch("api.middleware.validate_clerk_token", return_value={}):
            result = asyncio.get_event_loop().run_until_complete(mw.dispatch(request, call_next))
        assert result.status_code == 401
    finally:
        AuthenticationMiddleware.PUBLIC_PATHS = original_paths


# ---------------------------------------------------------------------------
# MetricsMiddleware
# ---------------------------------------------------------------------------


def test_metrics_middleware_records_latency_and_request():
    mock_metrics = MagicMock()

    app = _make_app()
    app.add_middleware(MetricsMiddleware)
    c = TestClient(app, raise_server_exceptions=False)

    with patch("api.middleware.get_metrics_collector", return_value=mock_metrics):
        response = c.get("/ping")

    assert response.status_code == 200
    mock_metrics.record_latency.assert_called_once()
    mock_metrics.record_request.assert_called_once()


def test_metrics_middleware_records_error_for_5xx_responses():
    """Metrics middleware must mark is_error=True for 5xx status codes."""
    mock_metrics = MagicMock()

    app = FastAPI()

    @app.get("/fail")
    def fail():
        from starlette.responses import Response

        return Response(content="error", status_code=500)

    app.add_middleware(MetricsMiddleware)
    c = TestClient(app, raise_server_exceptions=False)

    with patch("api.middleware.get_metrics_collector", return_value=mock_metrics):
        response = c.get("/fail")

    assert response.status_code == 500
    call_kwargs = mock_metrics.record_request.call_args[1]
    assert call_kwargs["is_error"] is True
