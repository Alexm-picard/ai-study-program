"""Dependency for restricting endpoints to internal/scraper IPs."""

from fastapi import HTTPException, Request, status

from api.config import settings


def require_internal_network(request: Request) -> None:
    """Reject requests from IPs not in METRICS_ALLOWED_IPS.

    Protects operational endpoints (e.g. /metrics) from public exposure.
    Configure via the METRICS_ALLOWED_IPS env var (comma-separated).
    """
    allowed = {ip.strip() for ip in settings.metrics_allowed_ips.split(",") if ip.strip()}
    client_ip = request.client.host if request.client else None
    if client_ip not in allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden",
        )
