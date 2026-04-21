"""
Tests for services/audit_log.py — AuditLogger methods.

conftest.py stubs out services.audit_log, so we remove that stub,
import the real module, and test the full logic with the SQLite in-memory DB.

AuditLogger.log_event opens its own SessionLocal() internally, so we patch
SessionLocal to inject the test db_session.
"""

import sys
import uuid
from datetime import datetime, timezone
from unittest.mock import patch

# Remove conftest stub and import real module
_audit_stub = sys.modules.pop("services.audit_log", None)

try:
    import services.audit_log as _real_audit
finally:
    if _audit_stub is not None:
        sys.modules["services.audit_log"] = _audit_stub


AuditLogger = _real_audit.AuditLogger
AuditEventType = _real_audit.AuditEventType
AuditLog = _real_audit.AuditLog
get_audit_logger = _real_audit.get_audit_logger

# Ensure the audit_logs table exists in the test SQLite DB.
# conftest runs Base.metadata.create_all() before this file is imported, so the
# AuditLog table (defined in the stubbed-out module) was not included.
# We create it explicitly here so tests that write to it don't get OperationalError.
from tests.conftest import _test_engine  # noqa: E402

AuditLog.__table__.create(_test_engine, checkfirst=True)


# ---------------------------------------------------------------------------
# AuditLog.to_dict
# ---------------------------------------------------------------------------


def test_audit_log_to_dict_contains_required_fields():
    log = AuditLog(
        event_type="login_success",
        user_id=None,
        ip_address="1.2.3.4",
        user_agent="Mozilla/5.0",
        event_data={"email": "test@example.com"},
        timestamp=datetime(2026, 1, 1, 10, 0, 0),
        success="success",
    )
    d = log.to_dict()
    assert d["event_type"] == "login_success"
    assert d["ip_address"] == "1.2.3.4"
    assert d["success"] == "success"
    assert d["user_id"] is None


def test_audit_log_to_dict_converts_user_id_to_string():
    uid = uuid.uuid4()
    log = AuditLog(
        event_type="document_upload",
        user_id=uid,
        ip_address="127.0.0.1",
        user_agent=None,
        event_data={},
        timestamp=datetime.now(timezone.utc),
        success="success",
    )
    d = log.to_dict()
    assert d["user_id"] == str(uid)


# ---------------------------------------------------------------------------
# AuditLogger.log_event — using the db_session fixture
# ---------------------------------------------------------------------------


def _patched_logger(db_session):
    """Return an AuditLogger whose SessionLocal() returns the test db_session."""
    logger = AuditLogger()

    class _SessionCtxMgr:
        def __init__(self):
            self._session = db_session

        def add(self, obj):
            return self._session.add(obj)

        def commit(self):
            return self._session.commit()

        def close(self):
            pass  # Don't close the test session

    with patch("services.audit_log.SessionLocal", return_value=_SessionCtxMgr()):
        return logger


def _patch_session(db_session):
    """
    Context manager that patches models.database.SessionLocal to return the
    test session, and prevents it from being closed between calls.
    """
    import contextlib

    @contextlib.contextmanager
    def _ctx():
        original_close = db_session.close
        db_session.close = lambda: None  # Prevent closing the shared test session
        try:
            with patch("models.database.SessionLocal", return_value=db_session):
                yield db_session
        finally:
            db_session.close = original_close

    return _ctx()


def test_log_event_stores_record_in_db(db_session):
    with _patch_session(db_session):
        logger = AuditLogger()
        logger.log_event(
            event_type=AuditEventType.LOGIN_SUCCESS,
            user_id=uuid.uuid4(),
            ip_address="10.0.0.1",
            user_agent="TestAgent/1.0",
            success=True,
        )

    logs = db_session.query(AuditLog).filter(AuditLog.event_type == "login_success").all()
    assert len(logs) == 1
    assert logs[0].success == "success"
    assert logs[0].ip_address == "10.0.0.1"


def test_log_event_marks_failure_when_success_false(db_session):
    with _patch_session(db_session):
        logger = AuditLogger()
        logger.log_event(
            event_type=AuditEventType.LOGIN_FAILURE,
            success=False,
        )

    logs = db_session.query(AuditLog).filter(AuditLog.event_type == "login_failure").all()
    assert logs[0].success == "failure"


def test_log_event_does_not_raise_when_db_fails():
    """AuditLogger must swallow errors so callers continue unaffected."""
    with patch("models.database.SessionLocal", side_effect=Exception("DB down")):
        logger = AuditLogger()
        logger.log_event(
            event_type=AuditEventType.LOGIN_SUCCESS,
            success=True,
        )
    # No exception raised — test passes


# ---------------------------------------------------------------------------
# AuditLogger.log_authentication
# ---------------------------------------------------------------------------


def test_log_authentication_passes_email_and_reason(db_session):
    uid = uuid.uuid4()
    with _patch_session(db_session):
        logger = AuditLogger()
        logger.log_authentication(
            event_type=AuditEventType.LOGIN_FAILURE,
            user_id=uid,
            ip_address="5.5.5.5",
            user_agent=None,
            success=False,
            email="bad@example.com",
            reason="wrong_password",
        )

    logs = db_session.query(AuditLog).filter(AuditLog.event_type == "login_failure").all()
    assert len(logs) >= 1
    assert logs[0].event_data["email"] == "bad@example.com"
    assert logs[0].event_data["reason"] == "wrong_password"


# ---------------------------------------------------------------------------
# AuditLogger.log_document_operation
# ---------------------------------------------------------------------------


def test_log_document_operation_stores_document_id(db_session):
    uid = uuid.uuid4()
    doc_id = uuid.uuid4()
    with _patch_session(db_session):
        logger = AuditLogger()
        logger.log_document_operation(
            event_type=AuditEventType.DOCUMENT_UPLOAD,
            user_id=uid,
            document_id=doc_id,
            ip_address="1.1.1.1",
            user_agent=None,
            file_name="test.pdf",
            file_size=4096,
        )

    logs = db_session.query(AuditLog).filter(AuditLog.event_type == "document_upload").all()
    assert len(logs) == 1
    assert logs[0].event_data["document_id"] == str(doc_id)
    assert logs[0].event_data["file_name"] == "test.pdf"
    assert logs[0].event_data["file_size"] == 4096


# ---------------------------------------------------------------------------
# AuditLogger.log_api_key_usage
# ---------------------------------------------------------------------------


def test_log_api_key_usage_stores_endpoint(db_session):
    uid = uuid.uuid4()
    with _patch_session(db_session):
        logger = AuditLogger()
        logger.log_api_key_usage(
            user_id=uid,
            api_key_id="key_abc",
            ip_address="2.2.2.2",
            endpoint="/study/query",
        )

    logs = db_session.query(AuditLog).filter(AuditLog.event_type == "api_key_use").all()
    assert len(logs) == 1
    assert logs[0].event_data["endpoint"] == "/study/query"


# ---------------------------------------------------------------------------
# AuditLogger.log_unauthorized_access
# ---------------------------------------------------------------------------


def test_log_unauthorized_access_stores_reason(db_session):
    with _patch_session(db_session):
        logger = AuditLogger()
        logger.log_unauthorized_access(
            ip_address="3.3.3.3",
            user_agent="HackerBot/1.0",
            endpoint="/admin",
            reason="invalid_token",
        )

    logs = db_session.query(AuditLog).filter(AuditLog.event_type == "unauthorized_access").all()
    assert logs[0].success == "failure"
    assert logs[0].event_data["reason"] == "invalid_token"


# ---------------------------------------------------------------------------
# AuditLogger.log_data_export
# ---------------------------------------------------------------------------


def test_log_data_export_stores_counts(db_session):
    uid = uuid.uuid4()
    with _patch_session(db_session):
        logger = AuditLogger()
        logger.log_data_export(
            user_id=uid,
            ip_address="4.4.4.4",
            user_agent=None,
            documents_count=5,
            flashcards_count=20,
            sessions_count=3,
        )

    logs = db_session.query(AuditLog).filter(AuditLog.event_type == "data_export").all()
    assert logs[0].event_data["documents_count"] == 5
    assert logs[0].event_data["flashcards_count"] == 20


# ---------------------------------------------------------------------------
# AuditLogger.log_account_deletion
# ---------------------------------------------------------------------------


def test_log_account_deletion_stores_soft_delete_flag(db_session):
    uid = uuid.uuid4()
    with _patch_session(db_session):
        logger = AuditLogger()
        logger.log_account_deletion(
            user_id=uid,
            ip_address="5.5.5.5",
            user_agent=None,
            soft_delete=True,
        )

    logs = db_session.query(AuditLog).filter(AuditLog.event_type == "account_delete").all()
    assert logs[0].event_data["soft_delete"] is True


# ---------------------------------------------------------------------------
# AuditLogger.log_document_recovery
# ---------------------------------------------------------------------------


def test_log_document_recovery_stores_document_id(db_session):
    uid = uuid.uuid4()
    doc_id = uuid.uuid4()
    with _patch_session(db_session):
        logger = AuditLogger()
        logger.log_document_recovery(
            user_id=uid,
            document_id=doc_id,
            ip_address="6.6.6.6",
            user_agent=None,
        )

    logs = db_session.query(AuditLog).filter(AuditLog.event_type == "document_recovery").all()
    assert logs[0].event_data["document_id"] == str(doc_id)


# ---------------------------------------------------------------------------
# AuditLogger.get_user_audit_logs
# ---------------------------------------------------------------------------


def test_get_user_audit_logs_returns_list(db_session):
    uid = uuid.uuid4()
    with _patch_session(db_session):
        logger = AuditLogger()

        # First add an event
        logger.log_event(
            event_type=AuditEventType.LOGIN_SUCCESS,
            user_id=uid,
            success=True,
        )
        # Then retrieve it
        logs = logger.get_user_audit_logs(user_id=uid, limit=10)

    assert isinstance(logs, list)
    assert len(logs) >= 1


def test_get_user_audit_logs_returns_empty_list_on_error():
    with patch("models.database.SessionLocal", side_effect=Exception("DB down")):
        logger = AuditLogger()
        logs = logger.get_user_audit_logs(user_id=uuid.uuid4())

    assert logs == []


# ---------------------------------------------------------------------------
# AuditLogger.get_recent_failed_logins
# ---------------------------------------------------------------------------


def test_get_recent_failed_logins_returns_list(db_session):
    with _patch_session(db_session):
        logger = AuditLogger()

        logger.log_event(
            event_type=AuditEventType.LOGIN_FAILURE,
            success=False,
        )

        logs = logger.get_recent_failed_logins(minutes=60, limit=10)

    assert isinstance(logs, list)


def test_get_recent_failed_logins_returns_empty_on_error():
    with patch("models.database.SessionLocal", side_effect=Exception("DB down")):
        logger = AuditLogger()
        logs = logger.get_recent_failed_logins()

    assert logs == []


# ---------------------------------------------------------------------------
# get_audit_logger singleton
# ---------------------------------------------------------------------------


def test_get_audit_logger_returns_same_instance():
    _real_audit._audit_logger = None
    l1 = get_audit_logger()
    l2 = get_audit_logger()
    assert l1 is l2
    _real_audit._audit_logger = None
