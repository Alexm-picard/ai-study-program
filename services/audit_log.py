"""Audit logging service for security and compliance."""

import logging
from typing import Dict, Optional, Any
from datetime import datetime, timedelta
from uuid import UUID
from enum import Enum

# FIX: Removed unused get_db import (sessions are now opened via SessionLocal
# directly inside each method to ensure proper cleanup via finally blocks).
from sqlalchemy import Column, String, DateTime, JSON, Integer
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from models.database import Base


logger = logging.getLogger(__name__)


class AuditEventType(Enum):
    """Types of audit events."""

    # Authentication events
    LOGIN_SUCCESS = "login_success"
    LOGIN_FAILURE = "login_failure"
    LOGOUT = "logout"
    TOKEN_REFRESH = "token_refresh"
    PASSWORD_CHANGE = "password_change"

    # Document events
    DOCUMENT_UPLOAD = "document_upload"
    DOCUMENT_DELETE = "document_delete"
    DOCUMENT_DOWNLOAD = "document_download"

    # API key events
    API_KEY_CREATE = "api_key_create"
    API_KEY_USE = "api_key_use"
    API_KEY_REVOKE = "api_key_revoke"

    # Access events
    UNAUTHORIZED_ACCESS = "unauthorized_access"
    RATE_LIMIT_EXCEEDED = "rate_limit_exceeded"

    # Data management events
    DATA_EXPORT = "data_export"
    ACCOUNT_DELETE = "account_delete"
    DOCUMENT_RECOVERY = "document_recovery"


class AuditLog(Base):
    """Audit log database model."""

    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_type = Column(String(50), nullable=False, index=True)
    user_id = Column(PGUUID(as_uuid=True), nullable=True, index=True)
    ip_address = Column(String(45), nullable=True)  # IPv6 max length
    user_agent = Column(String(500), nullable=True)
    event_data = Column(JSON, nullable=True)
    timestamp = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    success = Column(String(10), nullable=False)  # "success" or "failure"

    def to_dict(self) -> Dict:
        """Convert audit log to dictionary."""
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


class AuditLogger:
    """
    Service for logging security and compliance events.

    Logs:
    - All authentication attempts (success and failure)
    - All document uploads and deletions
    - All API key usage
    - Unauthorized access attempts
    """

    def __init__(self):
        """Initialize audit logger."""
        pass

    def log_event(
        self,
        event_type: AuditEventType,
        user_id: Optional[UUID] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        event_data: Optional[Dict[str, Any]] = None,
        success: bool = True,
    ) -> None:
        """
        Log an audit event.

        Args:
            event_type: Type of event
            user_id: User ID (if applicable)
            ip_address: Client IP address
            user_agent: Client user agent
            event_data: Additional event data
            success: Whether the event was successful
        """
        # FIX: Previously used next(get_db()) which leaked the session because
        # the generator's finally clause (db.close()) was never reached.
        # Using the generator as a context manager via SessionLocal directly.
        try:
            from models.database import SessionLocal

            db = SessionLocal()
            try:
                audit_log = AuditLog(
                    event_type=event_type.value,
                    user_id=user_id,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    event_data=event_data or {},
                    timestamp=datetime.utcnow(),
                    success="success" if success else "failure",
                )
                db.add(audit_log)
                db.commit()
            finally:
                db.close()

            log_message = (
                f"AUDIT: {event_type.value} - " f"user_id={user_id}, " f"success={success}"
            )
            if success:
                logger.info(log_message)
            else:
                logger.warning(log_message)

        except Exception as e:
            logger.error(f"Failed to write audit log: {e}")
            # Don't raise - audit logging failures shouldn't break the application

    def log_authentication(
        self,
        event_type: AuditEventType,
        user_id: Optional[UUID],
        ip_address: str,
        user_agent: Optional[str],
        success: bool,
        email: Optional[str] = None,
        reason: Optional[str] = None,
    ) -> None:
        """
        Log an authentication event.

        Args:
            event_type: Type of authentication event
            user_id: User ID (if known)
            ip_address: Client IP address
            user_agent: Client user agent
            success: Whether authentication was successful
            email: Email address used for authentication
            reason: Reason for failure (if applicable)
        """
        event_data = {}
        if email:
            event_data["email"] = email
        if reason:
            event_data["reason"] = reason

        self.log_event(
            event_type=event_type,
            user_id=user_id,
            ip_address=ip_address,
            user_agent=user_agent,
            event_data=event_data,
            success=success,
        )

    def log_document_operation(
        self,
        event_type: AuditEventType,
        user_id: UUID,
        document_id: UUID,
        ip_address: str,
        user_agent: Optional[str],
        file_name: Optional[str] = None,
        file_size: Optional[int] = None,
    ) -> None:
        """
        Log a document operation.

        Args:
            event_type: Type of document event
            user_id: User ID
            document_id: Document ID
            ip_address: Client IP address
            user_agent: Client user agent
            file_name: Name of the file
            file_size: Size of the file in bytes
        """
        event_data = {"document_id": str(document_id)}
        if file_name:
            event_data["file_name"] = file_name
        if file_size:
            event_data["file_size"] = file_size

        self.log_event(
            event_type=event_type,
            user_id=user_id,
            ip_address=ip_address,
            user_agent=user_agent,
            event_data=event_data,
            success=True,
        )

    def log_api_key_usage(
        self, user_id: UUID, api_key_id: str, ip_address: str, endpoint: str, success: bool = True
    ) -> None:
        """
        Log API key usage.

        Args:
            user_id: User ID
            api_key_id: API key identifier
            ip_address: Client IP address
            endpoint: API endpoint accessed
            success: Whether the request was successful
        """
        event_data = {"api_key_id": api_key_id, "endpoint": endpoint}

        self.log_event(
            event_type=AuditEventType.API_KEY_USE,
            user_id=user_id,
            ip_address=ip_address,
            user_agent=None,
            event_data=event_data,
            success=success,
        )

    def log_unauthorized_access(
        self, ip_address: str, user_agent: Optional[str], endpoint: str, reason: str
    ) -> None:
        """
        Log an unauthorized access attempt.

        Args:
            ip_address: Client IP address
            user_agent: Client user agent
            endpoint: Endpoint that was accessed
            reason: Reason for denial
        """
        event_data = {"endpoint": endpoint, "reason": reason}

        self.log_event(
            event_type=AuditEventType.UNAUTHORIZED_ACCESS,
            user_id=None,
            ip_address=ip_address,
            user_agent=user_agent,
            event_data=event_data,
            success=False,
        )

    def log_data_export(
        self,
        user_id: UUID,
        ip_address: str,
        user_agent: Optional[str],
        documents_count: int,
        flashcards_count: int,
        sessions_count: int,
    ) -> None:
        """
        Log a data export event.

        Args:
            user_id: User ID
            ip_address: Client IP address
            user_agent: Client user agent
            documents_count: Number of documents exported
            flashcards_count: Number of flashcards exported
            sessions_count: Number of study sessions exported
        """
        event_data = {
            "documents_count": documents_count,
            "flashcards_count": flashcards_count,
            "sessions_count": sessions_count,
        }

        self.log_event(
            event_type=AuditEventType.DATA_EXPORT,
            user_id=user_id,
            ip_address=ip_address,
            user_agent=user_agent,
            event_data=event_data,
            success=True,
        )

    def log_account_deletion(
        self, user_id: UUID, ip_address: str, user_agent: Optional[str], soft_delete: bool = True
    ) -> None:
        """
        Log an account deletion event.

        Args:
            user_id: User ID
            ip_address: Client IP address
            user_agent: Client user agent
            soft_delete: Whether this is a soft delete (recoverable)
        """
        event_data = {"soft_delete": soft_delete}

        self.log_event(
            event_type=AuditEventType.ACCOUNT_DELETE,
            user_id=user_id,
            ip_address=ip_address,
            user_agent=user_agent,
            event_data=event_data,
            success=True,
        )

    def log_document_recovery(
        self, user_id: UUID, document_id: UUID, ip_address: str, user_agent: Optional[str]
    ) -> None:
        """
        Log a document recovery event.

        Args:
            user_id: User ID
            document_id: Document ID
            ip_address: Client IP address
            user_agent: Client user agent
        """
        event_data = {"document_id": str(document_id)}

        self.log_event(
            event_type=AuditEventType.DOCUMENT_RECOVERY,
            user_id=user_id,
            ip_address=ip_address,
            user_agent=user_agent,
            event_data=event_data,
            success=True,
        )

    def get_user_audit_logs(self, user_id: UUID, limit: int = 100, offset: int = 0) -> list[Dict]:
        """
        Get audit logs for a specific user.

        Args:
            user_id: User ID
            limit: Maximum number of logs to return
            offset: Offset for pagination

        Returns:
            List of audit log dictionaries
        """
        # FIX: Session leak — same pattern as log_event; using SessionLocal directly.
        try:
            from models.database import SessionLocal

            db = SessionLocal()
            try:
                logs = (
                    db.query(AuditLog)
                    .filter(AuditLog.user_id == user_id)
                    .order_by(AuditLog.timestamp.desc())
                    .limit(limit)
                    .offset(offset)
                    .all()
                )
                return [log.to_dict() for log in logs]
            finally:
                db.close()

        except Exception as e:
            logger.error(f"Failed to retrieve audit logs: {e}")
            return []

    def get_recent_failed_logins(self, minutes: int = 60, limit: int = 100) -> list[Dict]:
        """
        Get recent failed login attempts.

        Args:
            minutes: Number of minutes to look back
            limit: Maximum number of logs to return

        Returns:
            List of failed login audit logs
        """
        # FIX: Session leak — same pattern as log_event; using SessionLocal directly.
        try:
            from models.database import SessionLocal

            db = SessionLocal()
            try:
                cutoff_time = datetime.utcnow() - timedelta(minutes=minutes)
                logs = (
                    db.query(AuditLog)
                    .filter(
                        AuditLog.event_type == AuditEventType.LOGIN_FAILURE.value,
                        AuditLog.timestamp >= cutoff_time,
                        AuditLog.success == "failure",
                    )
                    .order_by(AuditLog.timestamp.desc())
                    .limit(limit)
                    .all()
                )
                return [log.to_dict() for log in logs]
            finally:
                db.close()

        except Exception as e:
            logger.error(f"Failed to retrieve failed login logs: {e}")
            return []


# Global audit logger instance
_audit_logger: Optional[AuditLogger] = None


def get_audit_logger() -> AuditLogger:
    """Get or create the global audit logger instance."""
    global _audit_logger
    if _audit_logger is None:
        _audit_logger = AuditLogger()
    return _audit_logger
