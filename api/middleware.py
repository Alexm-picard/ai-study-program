"""Middleware for authentication and rate limiting."""

import collections
import logging
import threading
import time
import uuid
from collections.abc import Callable

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from redis import Redis
from starlette.middleware.base import BaseHTTPMiddleware

# ``_validate_clerk_token_sync`` is imported at module level so
# JWTContextMiddleware.dispatch can use it by name and tests can patch
# ``api.middleware._validate_clerk_token_sync``.
from api.auth import _validate_clerk_token_sync  # noqa: F401
from api.config import settings
from models.database import SessionLocal
from services.premium_service import is_premium as _is_premium_check

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# In-process fallback rate limiter used when Redis is unavailable.
# Tracks (identifier → deque of timestamps) with a threading lock.
# Bounded to _LOCAL_MAX_KEYS entries via LRU eviction to prevent unbounded
# memory growth when many unique IPs are seen (e.g. during a DDoS).
# ---------------------------------------------------------------------------
_LOCAL_MAX_KEYS = 10_000
_local_windows: collections.OrderedDict[str, collections.deque] = collections.OrderedDict()
_local_lock = threading.Lock()


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Per-user, per-endpoint-tier rate limiting middleware.

    Endpoints are grouped into tiers with different limits:
      - "upload"  : /documents/upload → 10 requests/hour
      - "ai"      : /study/query, /study/chat/* → 60 requests/minute
      - "default" : all other paths → 100 requests/minute (configurable via settings)

    Premium users (flag stored in Redis key "premium:{user_id}") receive a 3×
    multiplier on all tier limits.

    Successful responses include X-RateLimit-Limit, X-RateLimit-Remaining, and
    X-RateLimit-Reset headers.  Rejected requests also carry Retry-After.
    """

    # (limit_per_window, window_seconds)
    _ENDPOINT_TIERS: dict[str, tuple[int, int]] = {
        "upload": (10, 3600),  # 10/hour
        "ai": (60, 60),  # 60/minute
        "default": (100, 60),  # 100/minute (overridden by settings below)
    }

    _UPLOAD_PATHS = {"/documents/upload"}
    _AI_PATHS_PREFIXES = ("/study/query", "/study/chat")

    def __init__(self, app, redis_client: Redis | None = None):
        super().__init__(app)
        # Allow settings override on the default tier
        self._ENDPOINT_TIERS = dict(self._ENDPOINT_TIERS)
        self._ENDPOINT_TIERS["default"] = (settings.rate_limit_per_minute, 60)

        if redis_client:
            self.redis_client = redis_client
        else:
            try:
                self.redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
            except Exception as e:
                logger.warning("Redis unavailable, rate limiting disabled: %s", e)
                self.redis_client = None

    def _tier_for_path(self, path: str) -> str:
        if path in self._UPLOAD_PATHS:
            return "upload"
        if any(path.startswith(p) for p in self._AI_PATHS_PREFIXES):
            return "ai"
        return "default"

    def _is_premium(self, user_id: str) -> bool:
        """Check whether ``user_id`` is on a premium subscription tier.

        Reads through ``services.premium_service.is_premium`` which uses
        Postgres as the source of truth and Redis as a 60s L2 cache. The
        old implementation read Redis only and would silently downgrade a
        premium user to the free-tier rate limit if the cache was cold —
        this version goes to Postgres on cache miss and warms the cache
        for next time. Fails closed (returns False) on any error so a
        Postgres outage doesn't accidentally hand premium privileges to
        every user.
        """
        if not user_id:
            return False
        try:
            return _is_premium_check(
                user_id,
                redis_client=self.redis_client,
                db_session_factory=SessionLocal,
            )
        except Exception as exc:
            logger.debug("Premium check failed (non-fatal): %s", exc)
            return False

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Process request with per-user, per-tier rate limiting."""
        # CORS preflights are browser-generated, anonymous, and must always
        # reach CORSMiddleware so Access-Control-Allow-* headers are attached.
        # Counting them against per-user quotas blocks the actual request from
        # ever firing.
        if request.method == "OPTIONS":
            return await call_next(request)

        # Skip rate limiting for health / docs / root
        if request.url.path in {"/health", "/", "/docs", "/openapi.json", "/redoc"}:
            return await call_next(request)

        # JWTContextMiddleware runs first and sets request.state.clerk_user_id on success.
        user_id: str | None = getattr(request.state, "clerk_user_id", None)

        identifier = user_id or (request.client.host if request.client else "anon")

        tier = self._tier_for_path(request.url.path)
        limit, window = self._ENDPOINT_TIERS[tier]

        # Premium users get 3× the limit
        if user_id and self._is_premium(user_id):
            limit = limit * 3

        allowed, remaining, reset_ts = self._check_rate_limit(identifier, tier, limit, window)

        if not allowed:
            retry_after = max(1, reset_ts - int(time.time()))
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "detail": f"Rate limit exceeded. Retry after {retry_after}s.",
                    "retry_after": retry_after,
                },
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(reset_ts),
                },
            )

        response = await call_next(request)

        # Inject rate limit headers on successful response
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        response.headers["X-RateLimit-Reset"] = str(reset_ts)

        return response

    def _check_rate_limit(
        self, identifier: str, tier: str, limit: int, window: int
    ) -> tuple[bool, int, int]:
        """
        Check the sliding-window rate limit for (identifier, tier).

        Returns (allowed, remaining, reset_unix_ts).
        """
        if self.redis_client:
            try:
                return self._check_redis(identifier, tier, limit, window)
            except Exception as e:
                logger.warning("Redis rate-limit check failed, falling back to local: %s", e)
                return self._check_local(identifier, tier, limit, window)

        # Redis not configured — fail open
        return True, limit - 1, int(time.time()) + window

    def _check_redis(
        self, identifier: str, tier: str, limit: int, window: int
    ) -> tuple[bool, int, int]:
        """Sliding-window rate limit via Redis sorted set, returning (allowed, remaining, reset)."""
        key = f"rate_limit:{tier}:{identifier}"
        now = int(time.time())
        window_start = now - window

        self.redis_client.zremrangebyscore(key, 0, window_start)
        request_count = self.redis_client.zcard(key)

        reset_ts = now + window
        if request_count >= limit:
            # Get oldest entry timestamp to compute actual reset time
            oldest = self.redis_client.zrange(key, 0, 0, withscores=True)
            if oldest:
                reset_ts = int(oldest[0][1]) + window
            return False, 0, reset_ts

        member = f"{now}:{uuid.uuid4()}"
        self.redis_client.zadd(key, {member: now})
        self.redis_client.expire(key, window)
        remaining = max(0, limit - request_count - 1)
        return True, remaining, reset_ts

    def _check_local(
        self, identifier: str, tier: str, limit: int, window: int
    ) -> tuple[bool, int, int]:
        """Sliding-window rate limit using an in-process deque (Redis fallback)."""
        now = time.time()
        window_start = now - window
        key = f"{tier}:{identifier}"

        with _local_lock:
            # LRU-bounded lookup
            if key in _local_windows:
                _local_windows.move_to_end(key)
                dq = _local_windows[key]
            else:
                if len(_local_windows) >= _LOCAL_MAX_KEYS:
                    _local_windows.popitem(last=False)
                dq = collections.deque()
                _local_windows[key] = dq

            while dq and dq[0] <= window_start:
                dq.popleft()

            reset_ts = int(dq[0]) + window if dq else int(now) + window

            if len(dq) >= limit:
                return False, 0, reset_ts

            dq.append(now)
            remaining = max(0, limit - len(dq))

        return True, remaining, int(now) + window


class JWTContextMiddleware(BaseHTTPMiddleware):
    """
    Lightweight JWT context middleware.

    Runs before RateLimitMiddleware so that a single JWKS verification is shared
    by both rate limiting and the get_current_user dependency. Sets
    ``request.state.clerk_user_id`` on success; silently skips on any failure so
    unauthenticated routes are unaffected.
    """

    _SKIP = frozenset({"/health", "/ready", "/", "/docs", "/openapi.json", "/redoc"})

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        if request.url.path not in self._SKIP:
            auth_header = request.headers.get("Authorization", "")
            if auth_header.startswith("Bearer "):
                token = auth_header[7:]
                try:
                    import asyncio as _asyncio

                    payload = await _asyncio.to_thread(_validate_clerk_token_sync, token)
                    clerk_user_id = payload.get("sub")
                    if clerk_user_id:
                        request.state.clerk_user_id = clerk_user_id
                except Exception as exc:
                    # Logs only the validation exception type/message — never the bearer value.
                    # nosemgrep: python.lang.security.audit.logging.logger-credential-leak.python-logger-credential-disclosure
                    logger.debug(
                        "JWTContextMiddleware: bearer validation failed, skipping: %s", exc
                    )
        return await call_next(request)


class TraceMiddleware(BaseHTTPMiddleware):
    """
    Per-request pipeline tracing middleware.

    Records every request in a bounded in-memory ring buffer (1 000 entries).
    The trace is keyed by X-Request-ID so it can be retrieved via
    ``GET /internal/trace/{request_id}`` for debugging slow RAG queries.

    Downstream code (e.g. RAGQueryEngine) can call
    ``api.tracing.add_stage(request_id, name, ms)`` to annotate individual
    pipeline steps with their wall-clock time.
    """

    # Skip health/metrics paths to avoid polluting the trace store.
    _SKIP = frozenset({"/health", "/ready", "/metrics", "/favicon.ico"})

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        from api.correlation import request_id_var
        from api.tracing import finish_trace, start_trace

        path = request.url.path
        if path in self._SKIP:
            return await call_next(request)

        req_id = request_id_var.get("-")
        start_trace(req_id, request.method, path)
        try:
            response = await call_next(request)
            finish_trace(req_id, response.status_code)
            return response
        except Exception:
            finish_trace(req_id, 500)
            raise
