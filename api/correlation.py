"""
Request correlation ID middleware.

Generates a unique ``X-Request-ID`` for every incoming request and stores
it in a ``contextvars.ContextVar`` so that any code running in the same
async task can include it in log records — enabling end-to-end tracing
of a request through upload, processing, embedding, and response.

Usage in log output:
    2024-01-15 10:23:45 INFO  [req=abc123] Document queued for processing

The middleware also echoes the ID back in the ``X-Request-ID`` response
header so clients can correlate their requests with server logs.
"""

import contextvars
import logging
import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

# ContextVar holding the current request's correlation ID.
# Defaults to "-" when accessed outside a request context.
request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")


class CorrelationIDMiddleware(BaseHTTPMiddleware):
    """Attach a correlation ID to every request."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        # Prefer a client-supplied ID (e.g. from an API gateway); generate one otherwise.
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        token = request_id_var.set(req_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            return response
        finally:
            request_id_var.reset(token)


class CorrelationIDFilter(logging.Filter):
    """Inject ``request_id`` into every log record.

    Add to a logging formatter with ``%(request_id)s``.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


def get_correlation_id() -> str:
    """Return the current request's correlation ID, or "-" if outside a request.

    Convenience accessor used by exception handlers and structured loggers
    that want the correlation ID without touching the underlying ContextVar.
    """
    return request_id_var.get()
