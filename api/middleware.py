"""Middleware for authentication and rate limiting."""

import logging
import time
import uuid
from typing import Callable, Optional

import sentry_sdk
from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from redis import Redis

logger = logging.getLogger(__name__)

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

        # Check rate limit (skip if Redis is unavailable)
        if self.redis_client and not self._check_rate_limit(identifier):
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
        """
        Check if request is within rate limit.

        Uses Redis sliding window counter.
        Returns True if within limit, False if exceeded.
        """
        key = f"rate_limit:{identifier}"
        current_time = int(time.time())
        window_start = current_time - self.window_seconds

        try:
            # Remove old entries outside the window
            self.redis_client.zremrangebyscore(key, 0, window_start)

            # Count requests in current window
            request_count = self.redis_client.zcard(key)

            if request_count >= self.rate_limit:
                return False

            # FIX: Use a unique member per request so that multiple requests
            # arriving within the same second don't overwrite each other in the
            # sorted set.  The score (epoch second) is used for window pruning;
            # the member just needs to be unique.
            member = f"{current_time}:{uuid.uuid4()}"
            self.redis_client.zadd(key, {member: current_time})

            # Set expiration on key
            self.redis_client.expire(key, self.window_seconds)

            return True

        except Exception as e:
            # FIX: Replaced print() with logger.
            # If Redis fails, allow the request (fail open)
            logger.warning("Rate limit check failed: %s", e)
            return True

    def _get_retry_after(self, identifier: str) -> int:
        """Get seconds until rate limit resets."""
        key = f"rate_limit:{identifier}"

        try:
            # Get oldest request in window
            oldest = self.redis_client.zrange(key, 0, 0, withscores=True)

            if oldest:
                oldest_time = int(oldest[0][1])
                current_time = int(time.time())
                retry_after = self.window_seconds - (current_time - oldest_time)
                return max(1, retry_after)

            return 1

        except Exception:
            return 60  # Default to 60 seconds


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
