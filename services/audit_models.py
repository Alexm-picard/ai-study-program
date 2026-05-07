"""Audit log SQLAlchemy model and event-type enum."""

from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import JSON, Column, DateTime, Integer, String
from sqlalchemy.dialects.postgresql import UUID as PGUUID

from models.database import Base


class AuditEventType(Enum):
    """Enumerated audit event types written to ``audit_logs.event_type``."""

    LOGIN_SUCCESS = "login_success"
    LOGIN_FAILURE = "login_failure"
    LOGOUT = "logout"
    TOKEN_REFRESH = "token_refresh"
    PASSWORD_CHANGE = "password_change"
    DOCUMENT_UPLOAD = "document_upload"
    DOCUMENT_DELETE = "document_delete"
    DOCUMENT_DOWNLOAD = "document_download"
    API_KEY_CREATE = "api_key_create"
    API_KEY_USE = "api_key_use"
    API_KEY_REVOKE = "api_key_revoke"
    UNAUTHORIZED_ACCESS = "unauthorized_access"
    RATE_LIMIT_EXCEEDED = "rate_limit_exceeded"
    DATA_EXPORT = "data_export"
    ACCOUNT_DELETE = "account_delete"
    DOCUMENT_RECOVERY = "document_recovery"


class AuditLog(Base):
    """Append-only audit-log row written by ``services/audit_log.py``."""

    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_type = Column(String(50), nullable=False, index=True)
    user_id = Column(PGUUID(as_uuid=True), nullable=True, index=True)
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(String(500), nullable=True)
    event_data = Column(JSON, nullable=True)
    timestamp = Column(
        DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), index=True
    )
    success = Column(String(10), nullable=False)

    def to_dict(self) -> dict:
        """Serialise the row to a JSON-friendly dict for the export endpoint."""
        return {
            "id": self.id,
            "event_type": self.event_type,
            "user_id": str(self.user_id) if self.user_id else None,
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
            "event_data": self.event_data,
            "timestamp": self.timestamp.isoformat(),
            "success": self.success,
        }
