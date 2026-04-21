"""Application exception hierarchy.

All domain-level errors inherit from :class:`AppException` and carry an HTTP
``status_code`` plus a human-readable ``detail`` string.  ``api/main.py``
registers one exception handler per base class; each handler returns a
JSON body of the form::

    {"detail": "<message>", "request_id": "<correlation id>"}

Raise these from service/repository code instead of ``HTTPException``; route
handlers can still raise ``HTTPException`` directly when they prefer to keep
FastAPI-native behaviour.
"""

from __future__ import annotations


class AppException(Exception):
    """Base class for all application-level exceptions.

    Subclasses override ``status_code`` and (optionally) the default
    ``detail`` string.  The exception message passed at construction time
    overrides the class-level default.
    """

    status_code: int = 500
    detail: str = "Internal server error"

    def __init__(self, detail: str | None = None) -> None:
        super().__init__(detail if detail is not None else self.detail)
        if detail is not None:
            self.detail = detail

    def __str__(self) -> str:  # pragma: no cover — trivial
        return self.detail


class NotFoundError(AppException):
    """Resource not found (HTTP 404)."""

    status_code = 404
    detail = "Resource not found"


class ValidationError(AppException):
    """Input failed validation (HTTP 422)."""

    status_code = 422
    detail = "Invalid input"


class AuthzError(AppException):
    """Caller lacks permission for the requested resource (HTTP 403)."""

    status_code = 403
    detail = "Forbidden"


class UpstreamError(AppException):
    """An upstream dependency failed (HTTP 502)."""

    status_code = 502
    detail = "Upstream service error"


class ConflictError(AppException):
    """Request conflicts with current resource state (HTTP 409)."""

    status_code = 409
    detail = "Conflict"


__all__ = [
    "AppException",
    "NotFoundError",
    "ValidationError",
    "AuthzError",
    "UpstreamError",
    "ConflictError",
]
