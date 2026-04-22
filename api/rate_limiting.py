"""Application rate limiting wired through slowapi.

Replaces the hand-rolled ``api.middleware.RateLimitMiddleware`` with a
standards-based library.  When ``slowapi`` is not installed we fall back to
a no-op limiter so imports never fail — the existing middleware remains
available as a shim for backward compatibility.

Backends
--------
* Redis — used when ``settings.redis_url`` points at a reachable Upstash/Redis
  instance.  Gives cross-process limits across all backend replicas.
* In-memory — automatic fallback when Redis isn't configured, only useful in
  local dev and unit tests.

Usage
-----
>>> from api.rate_limiting import limiter, register_limiter
>>> register_limiter(app)
>>> @router.get("/")
... @limiter.limit("300/minute")
... async def root(request: Request): ...
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)

try:  # slowapi is optional — module-level import must never crash the app
    from slowapi import Limiter
    from slowapi.errors import RateLimitExceeded
    from slowapi.middleware import SlowAPIMiddleware
    from slowapi.util import get_remote_address

    _SLOWAPI_AVAILABLE = True
except Exception as exc:  # pragma: no cover — exercised only when slowapi missing
    logger.warning("slowapi unavailable, rate limiting disabled: %s", exc)
    _SLOWAPI_AVAILABLE = False

    class RateLimitExceeded(Exception):  # type: ignore[no-redef]
        """Placeholder so ``except RateLimitExceeded`` imports don't explode."""

    def get_remote_address(request: Any) -> str:
        client = getattr(request, "client", None)
        return getattr(client, "host", "anon") if client else "anon"

    class _NoopLimit:
        """Decorator that returns the wrapped function unchanged."""

        def __call__(self, *_args: Any, **_kwargs: Any) -> Callable:
            def _decorator(fn: Callable) -> Callable:
                return fn

            return _decorator

    class Limiter:  # type: ignore[no-redef]
        """No-op fallback limiter with a compatible ``.limit()`` decorator."""

        def __init__(self, *_args: Any, **_kwargs: Any) -> None:
            pass

        def limit(self, *_args: Any, **_kwargs: Any) -> Callable:
            def _decorator(fn: Callable) -> Callable:
                return fn

            return _decorator

    class SlowAPIMiddleware:  # type: ignore[no-redef]
        def __init__(self, *_args: Any, **_kwargs: Any) -> None:
            pass


def _build_limiter() -> Limiter:
    """Construct a slowapi ``Limiter`` pointed at Redis when available."""
    from api.config import settings

    storage_uri: str | None = None
    # Prefer an explicit ``upstash_redis_url`` when configured; fall back to
    # the generic ``redis_url`` used everywhere else in the codebase.
    for attr in ("upstash_redis_url", "redis_url"):
        value = getattr(settings, attr, None)
        if value and not value.startswith("redis://localhost"):
            storage_uri = value
            break
    if storage_uri is None:
        # Local dev / tests — slowapi falls back to in-memory.
        return Limiter(key_func=get_remote_address)
    try:
        return Limiter(key_func=get_remote_address, storage_uri=storage_uri)
    except Exception as exc:
        logger.warning("slowapi Redis backend unavailable (%s) — falling back to in-memory", exc)
        return Limiter(key_func=get_remote_address)


# Application-level limiter singleton.  Routers import this directly.
limiter: Limiter = _build_limiter() if _SLOWAPI_AVAILABLE else Limiter(key_func=get_remote_address)


def register_limiter(app: Any) -> None:
    """Attach the limiter to a FastAPI app.

    Safe to call even when ``slowapi`` is not installed — in that case the
    function is a no-op so the app still boots.
    """
    if not _SLOWAPI_AVAILABLE:
        logger.debug("slowapi not installed — rate limiter registration skipped")
        return

    from fastapi import Request
    from fastapi.responses import JSONResponse

    app.state.limiter = limiter
    app.add_middleware(SlowAPIMiddleware)

    @app.exception_handler(RateLimitExceeded)
    async def _rate_limit_handler(  # type: ignore[unused-ignore]
        request: Request, exc: RateLimitExceeded
    ) -> JSONResponse:
        retry_after = getattr(exc, "retry_after", 60) or 60
        detail = f"Rate limit exceeded. Retry after {retry_after}s."
        return JSONResponse(
            status_code=429,
            content={"detail": detail, "retry_after": int(retry_after)},
            headers={"Retry-After": str(int(retry_after))},
        )


__all__ = [
    "limiter",
    "register_limiter",
    "RateLimitExceeded",
    "get_remote_address",
]
