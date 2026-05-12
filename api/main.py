"""Main FastAPI application entry point."""

import logging
import os
from contextlib import asynccontextmanager

# Configure structured logging before any other import that might emit logs.
from api.logging_config import configure_logging

configure_logging()

import sentry_sdk
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
from sqlalchemy import text

from api.auth import init_jwks_client
from api.auth import router as auth_router
from api.config import settings
from api.correlation import CorrelationIDFilter, CorrelationIDMiddleware
from api.documents import router as documents_router
from api.editor_collab import collab_router
from api.editor_documents import router as editor_documents_router
from api.errors import AppException
from api.eval import router as eval_router
from api.internal import router as internal_router
from api.middleware import (
    JWTContextMiddleware,
    RateLimitMiddleware,
    TraceMiddleware,
)
from api.preferences import router as preferences_router
from api.preview import router as preview_router
from api.rate_limiting import register_limiter
from api.security_headers import SecurityHeadersMiddleware
from api.study import router as study_router
from api.study_packs import router as study_packs_router
from api.support import router as support_router
from api.user import router as user_router
from api.webhooks import router as webhooks_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: startup → yield → shutdown.

    On startup: log that the service is ready.
    On shutdown: close the database connection pool and flush metrics so
    in-flight data is not lost when the container receives SIGTERM.
    """
    logger.info("StudyForesight starting up")
    if settings.environment == "production" and not settings.internal_api_secret:
        raise RuntimeError("INTERNAL_API_SECRET must be set in production")
    init_jwks_client()
    from api.telemetry import configure_telemetry

    configure_telemetry(app)
    yield
    # ------------------------------------------------------------------ #
    # Shutdown: release resources gracefully before the process exits.    #
    # ------------------------------------------------------------------ #
    logger.info("StudyForesight shutting down — closing database pool")
    try:
        from models.database import engine

        engine.dispose()
        logger.info("Database connection pool closed")
    except Exception as exc:
        logger.warning("Failed to close database pool: %s", exc)

    try:
        from services.analytics import _get_client

        client = _get_client()
        if client is not None:
            client.shutdown()
            logger.info("PostHog client flushed")
    except Exception as exc:
        logger.warning("PostHog flush failed: %s", exc)

    logger.info("Shutdown complete")


# Initialise Sentry (no-op when SENTRY_DSN is empty)
if settings.sentry_dsn:
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        integrations=[
            FastApiIntegration(),
            SqlalchemyIntegration(),
        ],
        # Capture 100 % of transactions in development; tune down in production
        traces_sample_rate=1.0 if settings.environment == "development" else 0.1,
        profiles_sample_rate=1.0 if settings.environment == "development" else 0.1,
        environment=settings.environment,
    )

app = FastAPI(
    title="StudyForesight",
    description="StudyForesight — AI-powered study platform with spaced repetition and document RAG",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS origins are read from settings so they can be overridden per-environment
# via the ALLOWED_ORIGINS env var without a code change.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Correlation ID middleware — outermost so every request gets an ID
app.add_middleware(CorrelationIDMiddleware)

# Inject request_id into all log records via root logger filter.
# Attaching to the root logger (not individual handlers) ensures every
# handler — including those added later by test harnesses — gets the field.
_corr_filter = CorrelationIDFilter()
logging.root.addFilter(_corr_filter)

# Decode and verify JWT once per request; downstream rate limiter reads state
app.add_middleware(JWTContextMiddleware)

# Add rate limiting middleware
app.add_middleware(RateLimitMiddleware)

# Add request-scoped tracing middleware (records per-stage pipeline timings)
app.add_middleware(TraceMiddleware)
app.add_middleware(SecurityHeadersMiddleware)

# Wire slowapi limiter (no-op when slowapi is not installed)
register_limiter(app)


# CORSMiddleware only attaches headers on responses it produces — uncaught
# exceptions bypass it, so FastAPI's default 500 response has no CORS headers
# and the browser reports the failure as a CORS block.  This helper echoes the
# request Origin (when allow-listed) onto error responses so the frontend can
# actually read the error body and surface real failures.
def _cors_headers_for(request: Request) -> dict[str, str]:
    origin = request.headers.get("origin")
    if not origin or origin not in settings.allowed_origins:
        return {}
    return {
        "Access-Control-Allow-Origin": origin,
        "Access-Control-Allow-Credentials": "true",
        "Vary": "Origin",
    }


# AppException handler — translates domain errors to typed HTTP responses.
@app.exception_handler(AppException)
async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None)
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "request_id": request_id},
        headers=_cors_headers_for(request),
    )


# Global exception handler — catches any unhandled exception and returns a
# sanitised 500 response.  The real exception is already captured by Sentry
# (via FastApiIntegration) and logged; we never leak internal tracebacks to
# the client.
@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected error occurred. Please try again later."},
        headers=_cors_headers_for(request),
    )


# Include routers
app.include_router(auth_router)
app.include_router(documents_router)
app.include_router(preferences_router)
app.include_router(study_router)
app.include_router(eval_router)
app.include_router(user_router)
app.include_router(internal_router)
app.include_router(webhooks_router)
app.include_router(support_router)
app.include_router(preview_router)
app.include_router(study_packs_router)
app.include_router(editor_documents_router)
app.include_router(collab_router)


@app.get("/")
async def root() -> dict[str, str]:
    """Root endpoint."""
    return {"message": "AI Study Platform API", "status": "running"}


@app.get("/health")
async def health() -> dict[str, str]:
    """Liveness probe — always returns 200 if the process is running."""
    return {"status": "healthy"}


# Cache readiness results for 60 s so probes are free between refreshes.
_readiness_cache: dict = {}
_READINESS_TTL = 60.0


@app.get("/ready")
async def readiness() -> dict:
    """Readiness probe — validates all service dependencies.

    Results are cached for 60 seconds so Kubernetes/ECS probes don't trigger
    paid external calls on every tick. The embedding check validates credential
    existence only (no live HTTP call) to avoid burning Cloudflare quota.

    Checks are categorised as ``required`` (database) or ``optional`` (Redis,
    embedding, storage). Returns 503 only when a required check fails.

    Response shape::

        {
            "status": "ready" | "degraded" | "unavailable",
            "checks": {"<name>": {"ok": bool, "required": bool, "latency_ms": float}}
        }
    """
    import asyncio
    import time as _time

    now = _time.monotonic()
    cached = _readiness_cache.get("result")
    if cached and (now - _readiness_cache.get("ts", 0)) < _READINESS_TTL:
        return cached

    from api.config import settings as _settings

    # TEMPORARY diagnostic mode: when READINESS_DEBUG=1 in the environment,
    # readiness checks log the exception with full traceback AND surface the
    # exception type + message in the JSON response so the failing dep can
    # be identified from a single curl. Leave OFF in steady state — the
    # response body would otherwise leak internal error details publicly.
    # Toggle in Render → Environment, redeploy, curl /ready, then unset.
    _debug_readiness = os.getenv("READINESS_DEBUG", "").lower() in ("1", "true", "yes")

    CheckResult = dict  # {"ok": bool, "required": bool, "latency_ms": float, "error"?: str}

    async def _timed(coro, required: bool, name: str) -> CheckResult:
        t0 = _time.monotonic()
        try:
            ok = await asyncio.wait_for(coro, timeout=3.0)
            return {
                "ok": bool(ok),
                "required": required,
                "latency_ms": round((_time.monotonic() - t0) * 1000, 1),
            }
        except TimeoutError:
            logger.warning("Readiness check %r timed out after 3s", name)
            return {
                "ok": False,
                "required": required,
                "latency_ms": 3000.0,
                **({"error": "timeout after 3s"} if _debug_readiness else {}),
            }
        except Exception as exc:
            # Always log the full traceback so Sentry + Render logs capture
            # the real cause; only leak the summary into the HTTP response
            # when the diagnostic flag is set.
            logger.exception("Readiness check %r failed: %s", name, exc)
            result: CheckResult = {
                "ok": False,
                "required": required,
                "latency_ms": round((_time.monotonic() - t0) * 1000, 1),
            }
            if _debug_readiness:
                result["error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
            return result

    async def _check_database() -> bool:
        from models.database import SessionLocal

        db = SessionLocal()
        try:
            db.execute(text("SELECT 1"))
            return True
        finally:
            db.close()

    async def _check_redis() -> bool:
        # Settings exposes the URL as `redis_url` (covers both local dev redis://
        # and Upstash rediss://). Historical name `upstash_redis_url` doesn't
        # exist on Settings — the attribute error was being swallowed by the
        # blanket except, which is how this check silently broke.
        redis_url = getattr(_settings, "redis_url", None)
        if not redis_url or redis_url.startswith("redis://localhost"):
            return True  # not configured for this env — skip
        import redis as _redis

        r = _redis.from_url(redis_url, socket_timeout=2)
        r.ping()
        return True

    async def _check_embedding() -> bool:
        # Credential existence only — no live HTTP call to avoid burning quota.
        return bool(_settings.cloudflare_account_id and _settings.cloudflare_api_token)

    async def _check_storage() -> bool:
        supabase_url = getattr(_settings, "supabase_url", None)
        supabase_key = getattr(_settings, "supabase_service_role_key", None)
        if not supabase_url:
            return True  # not configured — skip
        import httpx

        bucket = getattr(_settings, "supabase_bucket", "documents")
        url = f"{supabase_url.rstrip('/')}/storage/v1/bucket/{bucket}"
        headers = {}
        if supabase_key:
            headers["apikey"] = supabase_key
        async with httpx.AsyncClient(timeout=2.5) as client:
            resp = await client.head(url, headers=headers)
            return resp.status_code < 500

    results = await asyncio.gather(
        _timed(_check_database(), required=True, name="database"),
        _timed(_check_redis(), required=False, name="redis"),
        _timed(_check_embedding(), required=False, name="embedding_service"),
        _timed(_check_storage(), required=False, name="storage"),
    )
    check_names = ["database", "redis", "embedding_service", "storage"]
    checks: dict[str, CheckResult] = dict(zip(check_names, results, strict=False))

    required_ok = all(v["ok"] for v in checks.values() if v["required"])
    optional_ok = all(v["ok"] for v in checks.values() if not v["required"])

    if not required_ok:
        status_str = "unavailable"
        status_code = 503
    elif not optional_ok:
        status_str = "degraded"
        status_code = 200
    else:
        status_str = "ready"
        status_code = 200

    payload = {"status": status_str, "checks": checks}
    # Cache successful + degraded results; don't cache unavailable so a
    # transient DB blip doesn't poison the probe for a full minute.
    if status_code != 503:
        _readiness_cache["result"] = JSONResponse(status_code=status_code, content=payload)
        _readiness_cache["ts"] = _time.monotonic()

    return JSONResponse(
        status_code=status_code,
        content=payload,
    )


@app.get("/metrics", include_in_schema=True, tags=["health"])
async def metrics():
    """Prometheus text-format metrics — publicly readable for portfolio transparency.

    Only aggregate counters and histograms (no PII). Safe to expose.
    """
    from fastapi.responses import Response
    from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
