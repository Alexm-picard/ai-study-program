"""Main FastAPI application entry point."""

import logging

import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration

from fastapi import FastAPI, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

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

# Add metrics middleware (first to capture all requests)
app.add_middleware(MetricsMiddleware)

# Add rate limiting middleware
app.add_middleware(RateLimitMiddleware)

# Add authentication middleware (optional - endpoints can also use Depends)
# Commented out to allow endpoints to handle auth via dependencies
# app.add_middleware(AuthenticationMiddleware)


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
    """Health check endpoint."""
    return {"status": "healthy"}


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
