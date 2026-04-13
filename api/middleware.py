"""Middleware for authentication and rate limiting."""

import collections
import logging
import threading
import time
import uuid
from typing import Callable, Optional

import sentry_sdk
from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from redis import Redis

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# In-process fallback rate limiter used when Redis is unavailable.
# Tracks (identifier → deque of timestamps) with a threading lock.
# ---------------------------------------------------------------------------
_local_windows: dict[str, collections.deque] = collections.defaultdict(lambda: collections.deque())
_local_lock = threading.Lock()

from api.config import settings
from api.auth import validate_clerk_token
from services.monitoring import get_metrics_collector


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Rate limiting middleware.

    Enforces 100 requests per minute per user.
    Returns 429 status when limit exceeded.
    """

    def __init__(self, app, redis_client: Optional[Redis] = None):
        super().__init__(app)
        self.rate_limit = settings.rate_limit_per_minute
        self.window_seconds = 60
        if redis_client:
            self.redis_client = redis_client
        else:
            try:
                self.redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
            except Exception as e:
                logger.warning("Redis unavailable, rate limiting disabled: %s", e)
                self.redis_client = None

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Process request with rate limiting."""
        # Skip rate limiting for health check and auth endpoints
        if request.url.path in ["/health", "/", "/docs", "/openapi.json"]:
            return await call_next(request)

        # Extract Clerk user ID (sub claim) from JWT token if present
        user_id = None
        auth_header = request.headers.get("Authorization")

        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.split(" ")[1]
            try:
                payload = validate_clerk_token(token)
                user_id = payload.get("sub")
            except Exception:
                # Invalid token — let the endpoint handle authentication
                pass

        # Use IP address as fallback if no user ID
        identifier = (
            user_id if user_id else (request.client.host if request.client else "test-client")
        )

        # Check rate limit — Redis if available, local fallback otherwise
        if not self._check_rate_limit(identifier):
            # Calculate retry-after time
            retry_after = self._get_retry_after(identifier)

            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "detail": "Rate limit exceeded. Maximum 100 requests per minute.",
                    "retry_after": retry_after,
                },
                headers={"Retry-After": str(retry_after)},
            )

        # Process request
        response = await call_next(request)
        return response

    def _check_rate_limit(self, identifier: str) -> bool:
        """Check if request is within rate limit.

        Tries Redis first (distributed, persistent).  Falls back to an
        in-process sliding-window deque only when Redis was configured but
        threw a runtime error, so rate limiting is never silently bypassed
        on a live server.  When Redis was never configured (e.g. tests /
        local dev), fail open to preserve the original behaviour.

        Returns True if within limit, False if exceeded.
        """
        if self.redis_client:
            try:
                return self._check_redis(identifier)
            except Exception as e:
                logger.warning(
                    "Redis rate-limit check failed, falling back to local limiter: %s", e
                )
                return self._check_local(identifier)

        # Redis not configured — fail open
        return True

    def _check_redis(self, identifier: str) -> bool:
        """Sliding-window rate limit via Redis sorted set."""
        key = f"rate_limit:{identifier}"
        current_time = int(time.time())
        window_start = current_time - self.window_seconds

        self.redis_client.zremrangebyscore(key, 0, window_start)
        request_count = self.redis_client.zcard(key)

        if request_count >= self.rate_limit:
            return False

        member = f"{current_time}:{uuid.uuid4()}"
        self.redis_client.zadd(key, {member: current_time})
        self.redis_client.expire(key, self.window_seconds)
        return True

    def _check_local(self, identifier: str) -> bool:
        """Sliding-window rate limit using an in-process deque (Redis fallback)."""
        now = time.time()
        window_start = now - self.window_seconds

        with _local_lock:
            dq = _local_windows[identifier]
            # Evict timestamps outside the current window
            while dq and dq[0] <= window_start:
                dq.popleft()

            if len(dq) >= self.rate_limit:
                return False

            dq.append(now)
        return True

    def _get_retry_after(self, identifier: str) -> int:
        """Get seconds until the oldest request in the window expires."""
        if self.redis_client:
            try:
                key = f"rate_limit:{identifier}"
                oldest = self.redis_client.zrange(key, 0, 0, withscores=True)
                if oldest:
                    oldest_time = int(oldest[0][1])
                    retry_after = self.window_seconds - (int(time.time()) - oldest_time)
                    return max(1, retry_after)
                return 1
            except Exception:
                pass

        # Local fallback
        with _local_lock:
            dq = _local_windows.get(identifier)
            if dq:
                oldest_time = dq[0]
                retry_after = self.window_seconds - (time.time() - oldest_time)
                return max(1, int(retry_after))

        return self.window_seconds


class AuthenticationMiddleware(BaseHTTPMiddleware):
    """
    JWT authentication middleware.

    Validates JWT tokens on protected endpoints.
    Adds user context to request state.
    """

    # Endpoints that don't require authentication
    PUBLIC_PATHS = [
        "/",
        "/health",
        "/docs",
        "/openapi.json",
        "/redoc",
        "/auth/webhooks",
    ]

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Process request with authentication check."""
        # Skip authentication for public paths
        if any(request.url.path.startswith(path) for path in self.PUBLIC_PATHS):
            return await call_next(request)

        # Extract token from Authorization header
        auth_header = request.headers.get("Authorization")

        if not auth_header or not auth_header.startswith("Bearer "):
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"detail": "Missing or invalid authorization header"},
                headers={"WWW-Authenticate": "Bearer"},
            )

        token = auth_header.split(" ")[1]

        try:
            # Validate Clerk JWT and extract sub claim as user_id
            payload = validate_clerk_token(token)

            user_id = payload.get("sub")

            if not user_id:
                raise ValueError("Missing sub claim in token")

            # Store Clerk user ID (string like user_xxxx) in request state
            request.state.user_id = user_id

            # Set Sentry user context so errors are linked to the Clerk user
            sentry_sdk.set_user({"id": user_id})

        except Exception as e:
            logger.debug("Could not validate credentials: %s", e)
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"detail": "Could not validate credentials"},
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Process request
        response = await call_next(request)
        return response


class MetricsMiddleware(BaseHTTPMiddleware):
    """
    Metrics collection middleware.

    Automatically records:
    - Request latency (P50, P95, P99) for all endpoints
    - Error rates (5xx responses)
    - Request counts
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Process request and collect metrics."""
        # Record start time
        start_time = time.time()

        # Process request
        response = await call_next(request)

        # Calculate latency in milliseconds
        latency_ms = (time.time() - start_time) * 1000

        # Get metrics collector
        metrics = get_metrics_collector()

        # Record latency for this endpoint
        endpoint = request.url.path
        metrics.record_latency(endpoint, latency_ms)

        # Record error if 5xx status code
        is_error = 500 <= response.status_code < 600
        metrics.record_request(is_error=is_error)

        return response
