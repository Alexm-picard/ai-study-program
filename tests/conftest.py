"""
Shared pytest fixtures for StudyForesight tests.

Strategy:
- Stub all third-party modules that are not installed / unavailable in test
  environments (Pinecone, Supabase, QStash, Clerk, Redis, PostHog, Sentry …)
  via sys.modules before any app module is imported.
- Use SQLite in-memory for all DB operations so tests have zero external deps.
- Override FastAPI's `get_db` and `get_current_user` dependencies so every
  test runs with a known User row and a clean, isolated DB session.
"""

import sys
import uuid
from datetime import datetime, timezone
from types import ModuleType
from unittest.mock import MagicMock

import pytest

# All tests collected by this conftest are unit tests unless explicitly marked integration.
# The autouse fixture below ensures the mark is applied automatically.


def pytest_collection_modifyitems(items):
    for item in items:
        if "integration" not in str(item.fspath):
            item.add_marker(pytest.mark.unit)


# ---------------------------------------------------------------------------
# Stub unavailable third-party packages before any app import
# ---------------------------------------------------------------------------


def _make_stub(name: str) -> ModuleType:
    mod = ModuleType(name)
    mod.__spec__ = MagicMock()
    return mod


def _install_stub(name: str) -> MagicMock:
    """Install a MagicMock as sys.modules[name] and return it."""
    stub = MagicMock()
    stub.__name__ = name
    sys.modules[name] = stub
    return stub


# Clerk
for _mod in [
    "clerk_backend_api",
    "clerk_backend_api.models",
    "clerk_backend_api.models.user",
]:
    if _mod not in sys.modules:
        _install_stub(_mod)

# pgvector — stub the SQLAlchemy extension so models import cleanly without Postgres
if "pgvector" not in sys.modules:
    _pgvector_stub = _install_stub("pgvector")

if "pgvector.sqlalchemy" not in sys.modules:
    from sqlalchemy import Text as _Text

    _pgvector_sqlalchemy_stub = ModuleType("pgvector.sqlalchemy")

    class _VectorType(_Text):
        """Stub pgvector Vector type that maps to TEXT in SQLite."""

        def __init__(self, dim=None):
            super().__init__()

    _pgvector_sqlalchemy_stub.Vector = _VectorType
    sys.modules["pgvector.sqlalchemy"] = _pgvector_sqlalchemy_stub

# Supabase / storage
for _mod in ["supabase", "supabase.client"]:
    if _mod not in sys.modules:
        _install_stub(_mod)

# QStash
for _mod in ["qstash", "qstash.client"]:
    if _mod not in sys.modules:
        _install_stub(_mod)

# Svix (webhook verification)
for _mod in ["svix", "svix.webhooks"]:
    if _mod not in sys.modules:
        _install_stub(_mod)

# PostHog
if "posthog" not in sys.modules:
    _install_stub("posthog")

# Sentry — patch init to a no-op so tests never send events to production Sentry
import sentry_sdk as _sentry_sdk

_sentry_sdk.init = lambda *a, **kw: None

# Stripe
if "stripe" not in sys.modules:
    # Stripe needs a real-shaped stub (not a generic MagicMock) so the
    # webhook handler's ``stripe.Webhook.construct_event`` and
    # ``stripe.error.SignatureVerificationError`` references work.
    # Tests then patch the construct_event method per-case.
    _stripe_mod = ModuleType("stripe")
    _stripe_error_mod = ModuleType("stripe.error")

    class _StubSignatureVerificationError(Exception):
        pass

    _stripe_error_mod.SignatureVerificationError = _StubSignatureVerificationError

    class _StubWebhook:
        @staticmethod
        def construct_event(payload, sig_header, secret):
            raise NotImplementedError("test-only stub — patch this in your test")

    _stripe_mod.error = _stripe_error_mod
    _stripe_mod.Webhook = _StubWebhook
    sys.modules["stripe"] = _stripe_mod
    sys.modules["stripe.error"] = _stripe_error_mod

# Resend
if "resend" not in sys.modules:
    _install_stub("resend")

# numpy (used by semantic_cache) — install a lightweight stub if not present
try:
    import numpy  # noqa: F401
except ImportError:
    _install_stub("numpy")

# ---------------------------------------------------------------------------
# Patch api.secrets before importing the app (it tries to call AWS/GCP)
# ---------------------------------------------------------------------------
_secrets_mod = ModuleType("api.secrets")
_mock_secrets_manager = MagicMock()
_mock_secrets_manager.get_secret.return_value = ""
_secrets_mod.get_secrets_manager = lambda: _mock_secrets_manager
_secrets_mod.SecretsManager = MagicMock
sys.modules["api.secrets"] = _secrets_mod

# ---------------------------------------------------------------------------
# Patch services that import unavailable SDKs at module level
# ---------------------------------------------------------------------------

# semantic_cache imports redis, numpy, and api.secrets — stub the module
_sem_cache_mod = ModuleType("services.semantic_cache")
_mock_cache_mgr = MagicMock()
_mock_cache_mgr.check_exact_match_cache.return_value = MagicMock(is_hit=False)
_mock_cache_mgr.check_cache.return_value = MagicMock(is_hit=False)
_mock_cache_mgr.store_cache.return_value = None
_mock_cache_mgr.invalidate_user_cache.return_value = 0
_sem_cache_mod.get_semantic_cache_manager = lambda **_kw: _mock_cache_mgr
_sem_cache_mod.CacheHit = MagicMock
_sem_cache_mod.CacheMiss = MagicMock
sys.modules["services.semantic_cache"] = _sem_cache_mod

# vector_search — stub so tests don't need a real Postgres + pgvector
_vector_search_mod = ModuleType("services.vector_search")
_vector_search_mod.vector_search = MagicMock(return_value=[])
_vector_search_mod.vector_search_multi = MagicMock(return_value=[])
_vector_search_mod.VectorSearchResult = MagicMock
_vector_search_mod.create_hnsw_index = MagicMock()
sys.modules["services.vector_search"] = _vector_search_mod

# storage_client
_storage_client_mod = ModuleType("services.storage_client")


class _MockStorageClient:
    def upload(self, path, file_content, content_type="application/octet-stream"):
        return path

    def download(self, path):
        return b""

    def delete(self, path):
        pass

    def get_signed_url(self, path, expires_in=3600):
        return f"https://example.com/{path}?token=mock"


class StorageError(Exception):
    """Base class for storage failures (mirrors services/storage_client.py)."""

    pass


class StorageUploadError(StorageError):
    pass


class StorageDownloadError(StorageError):
    pass


class StorageDeleteError(StorageError):
    pass


_storage_client_mod.StorageClient = _MockStorageClient
_storage_client_mod.StorageError = StorageError
_storage_client_mod.StorageUploadError = StorageUploadError
_storage_client_mod.StorageDownloadError = StorageDownloadError
_storage_client_mod.StorageDeleteError = StorageDeleteError
_storage_client_mod.get_storage_client = lambda: _MockStorageClient()
sys.modules["services.storage_client"] = _storage_client_mod

# qstash_client
_qstash_client_mod = ModuleType("services.qstash_client")
_mock_qstash = MagicMock()
_mock_qstash.publish_document_processing.return_value = "mock-message-id"
_qstash_client_mod.get_qstash_client = lambda: _mock_qstash
sys.modules["services.qstash_client"] = _qstash_client_mod

# analytics — no-op
_analytics_mod = ModuleType("services.analytics")
_analytics_mod.track_document_uploaded = lambda **_kw: None
_analytics_mod.track_query_made = lambda **_kw: None
_analytics_mod.track_flashcard_reviewed = lambda **_kw: None
_analytics_mod.track_subscription_changed = lambda **_kw: None
_analytics_mod.track_chat_session_created = lambda **_kw: None
_analytics_mod.track_chat_message_sent = lambda **_kw: None
_analytics_mod.track_experiment_assigned = lambda **_kw: None
_analytics_mod.track_experiment_outcome = lambda **_kw: None
_analytics_mod.track_user_signed_up = lambda **_kw: None
_analytics_mod.track_flashcard_created = lambda **_kw: None
_analytics_mod.track_flashcards_exported = lambda **_kw: None
_analytics_mod.track_payment_failed = lambda **_kw: None
_analytics_mod._get_client = lambda: None
sys.modules["services.analytics"] = _analytics_mod

# audit_log — no-op logger
_audit_mod = ModuleType("services.audit_log")
_mock_audit_logger = MagicMock()
_audit_mod.get_audit_logger = lambda: _mock_audit_logger
_audit_mod.AuditLogger = MagicMock
from enum import Enum as _Enum


class _AuditEventType(_Enum):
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


_audit_mod.AuditEventType = _AuditEventType
sys.modules["services.audit_log"] = _audit_mod

# monitoring
_monitoring_mod = ModuleType("services.monitoring")
_mock_metrics = MagicMock()
_mock_metrics.get_all_metrics.return_value = {}
_mock_metrics.record_latency.return_value = None
_mock_metrics.record_request.return_value = None
_monitoring_mod.get_metrics_collector = lambda: _mock_metrics
sys.modules["services.monitoring"] = _monitoring_mod

# workers.embeddings
_embeddings_mod = ModuleType("workers.embeddings")
_mock_embedding_gen = MagicMock()
_mock_embedding_gen.generate_single_embedding.return_value = [0.1] * 768
_mock_embedding_gen.generate_embeddings.return_value = [[0.1] * 768]
_embeddings_mod.get_embedding_generator = lambda: _mock_embedding_gen
sys.modules["workers.embeddings"] = _embeddings_mod

# workers.document_processor — heavy dep, stub it
_doc_processor_mod = ModuleType("workers.document_processor")
_doc_processor_mod.process_document_message = MagicMock(
    return_value={"success": True, "message": "ok", "document_id": "test-doc"}
)
sys.modules["workers.document_processor"] = _doc_processor_mod

# workers.idempotency
_idempotency_mod = ModuleType("workers.idempotency")
_idempotency_mod.try_claim = MagicMock(return_value=True)


# DurableIdempotencyStore — Postgres-backed dedup. The stub mimics the
# real interface (try_claim/mark_completed/mark_failed) so the Stripe
# webhook handler and document processor work in unit tests without a
# real DB.
class _DurableIdempotencyStoreStub:
    def __init__(self, *_args, **_kwargs):
        pass

    def try_claim(self, db, message_id, source):
        return True

    def mark_completed(self, db, message_id, result_hash=None):
        return None

    def mark_failed(self, db, message_id):
        return None


_idempotency_mod.DurableIdempotencyStore = _DurableIdempotencyStoreStub
sys.modules["workers.idempotency"] = _idempotency_mod

# PyMuPDF (fitz) — heavy native dep, stub it
if "fitz" not in sys.modules:
    _install_stub("fitz")

# mammoth — DOCX to HTML converter
if "mammoth" not in sys.modules:
    _install_stub("mammoth")

# pydub — audio processing
for _mod in ["pydub", "pydub.audio_segment"]:
    if _mod not in sys.modules:
        _install_stub(_mod)

# python-magic — MIME detection
if "magic" not in sys.modules:
    _magic_stub = _install_stub("magic")
    _magic_stub.from_buffer = MagicMock(return_value="application/octet-stream")

# workers.preview package and submodules — stub to avoid heavy deps
_preview_pkg = ModuleType("workers.preview")
sys.modules["workers.preview"] = _preview_pkg

_preview_base = ModuleType("workers.preview.base")


class _MockPreviewResult:
    def __init__(self, preview_type="text", content=None, metadata=None):
        self.preview_type = preview_type
        self.content = content or []
        self.metadata = metadata


_preview_base.PreviewResult = _MockPreviewResult
sys.modules["workers.preview.base"] = _preview_base

for _sub in [
    "workers.preview.pdf_preview",
    "workers.preview.docx_preview",
    "workers.preview.txt_preview",
    "workers.preview.image_preview",
    "workers.preview.audio_preview",
]:
    _install_stub(_sub)

_preview_dispatcher = ModuleType("workers.preview.dispatcher")
_preview_dispatcher.detect_mime = MagicMock(return_value="text/plain")
_preview_dispatcher.get_preview_handler = MagicMock(return_value=None)
_preview_dispatcher.MIME_TO_HANDLER = {}
sys.modules["workers.preview.dispatcher"] = _preview_dispatcher

# workers.preview_worker — stub to avoid heavy deps in tests
_preview_worker_mod = ModuleType("workers.preview_worker")
_preview_worker_mod.process_preview = MagicMock(return_value=None)
_preview_worker_mod.process_preview_background = MagicMock(return_value=None)
sys.modules["workers.preview_worker"] = _preview_worker_mod

# workers.preview_generator — stub so document_processor tests don't need PyMuPDF/pydub
_preview_gen_mod = ModuleType("workers.preview_generator")
_preview_gen_mod.generate_preview = MagicMock(
    return_value={"type": "text", "content": [], "metadata": None}
)
_preview_gen_mod.FILE_TYPE_TO_MIME = {
    "PDF": "application/pdf",
    "DOCX": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "TEXT": "text/plain",
    "IMAGE": "image/jpeg",
    "AUDIO": "audio/mpeg",
}
sys.modules["workers.preview_generator"] = _preview_gen_mod

# ---------------------------------------------------------------------------
# Now it is safe to import app modules
# ---------------------------------------------------------------------------

import os

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-tests-only-xxxxxxxx")
os.environ.setdefault("INTERNAL_API_SECRET", "test-internal-secret-for-tests-only")
os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("CLOUDFLARE_ACCOUNT_ID", "test-account")
os.environ.setdefault("CLOUDFLARE_API_TOKEN", "test-token")

# Disable rate limiting at the Redis level before the middleware is created.
#
# RateLimitMiddleware.__init__ calls Redis.from_url() inside a try/except; if
# the call raises any exception it sets self.redis_client = None, which makes
# the middleware skip all rate-limit checks (the safe/fail-open path).
# Patching here ensures the middleware is created with no Redis, regardless of
# whether a local Redis server happens to be reachable during the test run.
import redis as _redis_module


def _mock_redis_from_url(url, *args, **kwargs):
    raise Exception("Redis disabled in test environment")


_redis_module.Redis.from_url = staticmethod(_mock_redis_from_url)  # type: ignore[assignment]

import uuid as _uuid_module

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.types import String as _Str

# ---------------------------------------------------------------------------
# UUID compatibility shim for SQLite
#
# The production models use sqlalchemy.dialects.postgresql.UUID(as_uuid=True).
# SQLite has no native UUID type.  We monkey-patch the PG UUID type to render
# as a VARCHAR(36) when compiled against the SQLite dialect so that
# Base.metadata.create_all() succeeds without modifying any model files.
# ---------------------------------------------------------------------------
from sqlalchemy.types import TypeDecorator as _TD


class _UUIDasStr(_TD):
    """Store UUID as a 36-char string in SQLite."""

    impl = _Str(36)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return str(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return _uuid_module.UUID(value)


# Patch: when PG_UUID is asked to compile for SQLite, use VARCHAR(36) instead
_original_pg_uuid_init = PG_UUID.__init__


def _patched_pg_uuid_init(self, as_uuid=True, *args, **kwargs):
    _original_pg_uuid_init(self, as_uuid=as_uuid, *args, **kwargs)
    self.as_uuid = as_uuid


PG_UUID.__init__ = _patched_pg_uuid_init

from sqlalchemy.dialects.sqlite.base import SQLiteTypeCompiler as _SQLiteTypeCompiler


def _visit_UUID(self, type_, **kw):
    return "VARCHAR(36)"


_SQLiteTypeCompiler.visit_UUID = _visit_UUID

# Also patch process_bind_param and process_result_value on PG_UUID for SQLite
_original_bind = PG_UUID.bind_processor


def _uuid_bind_processor(self, dialect):
    if dialect.name == "sqlite":

        def process(value):
            return str(value) if value is not None else None

        return process
    return _original_bind(self, dialect)


PG_UUID.bind_processor = _uuid_bind_processor

_original_result = PG_UUID.result_processor


def _uuid_result_processor(self, dialect, coltype):
    if dialect.name == "sqlite":

        def process(value):
            if value is None:
                return None
            return _uuid_module.UUID(value) if self.as_uuid else value

        return process
    return _original_result(self, dialect, coltype)


PG_UUID.result_processor = _uuid_result_processor

# Also patch JSONB to use JSON for SQLite
from sqlalchemy.dialects.postgresql import JSONB as _JSONB


def _visit_JSONB(self, type_, **kw):
    return "TEXT"


_SQLiteTypeCompiler.visit_JSONB = _visit_JSONB

# JSONB bind/result processors for SQLite
import json as _json

_orig_jsonb_bind = _JSONB.bind_processor


def _jsonb_bind_processor(self, dialect):
    if dialect.name == "sqlite":

        def process(value):
            if value is None:
                return None
            return _json.dumps(value)

        return process
    return _orig_jsonb_bind(self, dialect)


_JSONB.bind_processor = _jsonb_bind_processor

_orig_jsonb_result = _JSONB.result_processor


def _jsonb_result_processor(self, dialect, coltype):
    if dialect.name == "sqlite":

        def process(value):
            if value is None:
                return None
            if isinstance(value, str):
                return _json.loads(value)
            return value

        return process
    return _orig_jsonb_result(self, dialect, coltype)


_JSONB.result_processor = _jsonb_result_processor

# Patch ARRAY (used in study_sessions.topics_discussed) to render as TEXT in SQLite
from sqlalchemy import ARRAY as _SA_ARRAY


def _visit_ARRAY(self, type_, **kw):
    return "TEXT"


_SQLiteTypeCompiler.visit_ARRAY = _visit_ARRAY

_orig_array_bind = _SA_ARRAY.bind_processor


def _array_bind_processor(self, dialect):
    if dialect.name == "sqlite":

        def process(value):
            if value is None:
                return None
            return _json.dumps(value)

        return process
    return _orig_array_bind(self, dialect)


_SA_ARRAY.bind_processor = _array_bind_processor

_orig_array_result = _SA_ARRAY.result_processor


def _array_result_processor(self, dialect, coltype):
    if dialect.name == "sqlite":

        def process(value):
            if value is None:
                return None
            if isinstance(value, str):
                return _json.loads(value)
            return value

        return process
    return _orig_array_result(self, dialect, coltype)


_SA_ARRAY.result_processor = _array_result_processor

# ---------------------------------------------------------------------------
# SQLite in-memory engine
# ---------------------------------------------------------------------------

SQLITE_URL = "sqlite:///:memory:"

# SQLite does not enforce FK constraints by default; enable them so FK errors
# surface during tests.
_test_engine = create_engine(
    SQLITE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)


@event.listens_for(_test_engine, "connect")
def _set_sqlite_pragma(dbapi_conn, _connection_record):
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


_TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=_test_engine)

# Import Base after stubs are in place
# Import all models so Base.metadata knows about every table
import models  # noqa: F401, E402
from models.database import Base  # noqa: E402

Base.metadata.create_all(bind=_test_engine)

# ---------------------------------------------------------------------------
# App import (after all stubs are installed)
# ---------------------------------------------------------------------------
from api.auth import get_current_user  # noqa: E402
from api.main import app  # noqa: E402
from models.database import get_db  # noqa: E402
from models.user import SubscriptionTier, User  # noqa: E402

# Rate limiting is already disabled via the Redis.from_url patch above.
# No further action needed.


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="function")
def db_session():
    """
    Yield a SQLAlchemy session backed by SQLite in-memory.

    Each test gets a fresh transaction that is rolled back afterwards so
    tests remain isolated from each other without recreating the schema.
    """
    connection = _test_engine.connect()
    transaction = connection.begin()
    session = _TestSessionLocal(bind=connection)

    yield session

    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture(scope="function")
def test_user(db_session):
    """Create and return a test User row in the in-memory DB."""
    user = User(
        user_id=uuid.uuid4(),
        clerk_user_id="user_test_clerk_123",
        email="testuser@example.com",
        subscription_tier=SubscriptionTier.FREE,
        storage_used=0,
        storage_limit=104857600,  # 100 MB
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture(scope="function")
def client(db_session, test_user):
    """
    FastAPI TestClient with dependency overrides for `get_db` and
    `get_current_user` so no real database or Clerk call is needed.
    """

    def _override_get_db():
        try:
            yield db_session
        finally:
            pass  # session lifecycle managed by db_session fixture

    def _override_get_current_user():
        return test_user

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_current_user] = _override_get_current_user

    with TestClient(app, raise_server_exceptions=False) as c:
        yield c

    app.dependency_overrides.clear()
