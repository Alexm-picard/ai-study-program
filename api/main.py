"""Main FastAPI application entry point."""

import logging

import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration

from fastapi import FastAPI, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

logger = logging.getLogger(__name__)

from api.config import settings
from api.auth import router as auth_router, get_current_user
from api.documents import router as documents_router
from api.preferences import router as preferences_router
from api.study import router as study_router
from api.google_drive import (
    router as google_drive_router,
    oauth_router as google_drive_oauth_router,
)  # noqa: F401
from api.user import router as user_router
from api.internal import router as internal_router
from api.webhooks import router as webhooks_router
from api.middleware import RateLimitMiddleware, MetricsMiddleware
from services.monitoring import get_metrics_collector
from services.alerting import get_alerting_service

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
from api.correlation import CorrelationIDMiddleware, CorrelationIDFilter

app.add_middleware(CorrelationIDMiddleware)

# Inject request_id into all log records via root logger filter.
# Attaching to the root logger (not individual handlers) ensures every
# handler — including those added later by test harnesses — gets the field.
_corr_filter = CorrelationIDFilter()
logging.root.addFilter(_corr_filter)

# Add metrics middleware (first to capture all requests)
app.add_middleware(MetricsMiddleware)

# Add rate limiting middleware
app.add_middleware(RateLimitMiddleware)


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
    )


# Include routers
app.include_router(auth_router)
app.include_router(documents_router)
app.include_router(preferences_router)
app.include_router(study_router)
app.include_router(google_drive_router)
app.include_router(google_drive_oauth_router)
app.include_router(user_router)
app.include_router(internal_router)
app.include_router(webhooks_router)
from api.support import router as support_router  # noqa: E402
from api.preview import router as preview_router  # noqa: E402
from api.study_packs import router as study_packs_router  # noqa: E402
from api.editor_documents import router as editor_documents_router  # noqa: E402
from api.editor_collab import collab_router  # noqa: E402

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


@app.get("/ready")
async def readiness() -> dict:
    """Readiness probe — validates database and Redis connectivity.

    Returns 200 with all checks passing, or 503 with details on which
    dependency is unreachable.  Use this endpoint for load balancer and
    container orchestrator readiness checks.
    """
    checks: dict[str, bool] = {}

    # Database check
    try:
        from models.database import SessionLocal

        db = SessionLocal()
        try:
            db.execute(text("SELECT 1"))
            checks["database"] = True
        finally:
            db.close()
    except Exception:
        checks["database"] = False

    # Redis check
    try:
        import redis

        from api.config import settings as _settings

        if _settings.upstash_redis_url:
            r = redis.from_url(_settings.upstash_redis_url, socket_timeout=2)
            r.ping()
            checks["redis"] = True
        else:
            checks["redis"] = True  # Not configured — skip
    except Exception:
        checks["redis"] = False

    # Embedding service check (lightweight — just validates credentials exist)
    try:
        from api.config import settings as _settings

        checks["embedding_service"] = bool(
            _settings.cloudflare_account_id and _settings.cloudflare_api_token
        )
    except Exception:
        checks["embedding_service"] = False

    all_healthy = all(checks.values())
    status_str = "ready" if all_healthy else "degraded"
    status_code = 200 if all_healthy else 503

    return JSONResponse(
        status_code=status_code,
        content={"status": status_str, "checks": checks},
    )


# FIX: Added authentication dependency to /metrics and /alerts — previously
# these were completely public, leaking internal system performance data.
@app.get("/metrics")
async def metrics(_current_user=Depends(get_current_user)) -> dict:
    """
    Metrics endpoint (authenticated).

    Returns all collected metrics including:
    - API endpoint latency (P50, P95, P99)
    - Cache hit rate
    - Document processing success rate
    - Error rates
    """
    collector = get_metrics_collector()
    return collector.get_all_metrics()


@app.get("/alerts")
async def alerts(_current_user=Depends(get_current_user)) -> dict:
    """
    Alerts endpoint (authenticated).

    Checks all alert conditions and returns triggered alerts:
    - API latency P95 > 5 seconds
    - Error rate > 1%
    - Cache hit rate < 30%
    - Database connection pool > 80%
    """
    alerting = get_alerting_service()
    triggered_alerts = alerting.check_all_alerts()

    return {
        "alerts": [alert.to_dict() for alert in triggered_alerts],
        "count": len(triggered_alerts),
        "timestamp": triggered_alerts[0].timestamp.isoformat() if triggered_alerts else None,
    }
