"""Database connection and session management."""

from sqlalchemy import create_engine, event, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import QueuePool

from api.config import settings

# Create database engine with optimized connection pooling
# Configuration based on Requirements 16.1 and 16.2 for performance optimization
engine = create_engine(
    settings.database_url,
    poolclass=QueuePool,
    pool_size=20,  # Maximum number of permanent connections
    max_overflow=10,  # Maximum number of connections that can be created beyond pool_size
    pool_timeout=30,  # Seconds to wait before giving up on getting a connection
    pool_recycle=3600,  # Recycle connections after 1 hour to prevent stale connections
    pool_pre_ping=True,  # Verify connections before using them
    echo_pool=False,  # Set to True for debugging connection pool issues
)

# Create session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base class for models
Base = declarative_base()


# ---------------------------------------------------------------------------
# Row-Level Security: per-transaction GUC setter.
#
# Migration 0004 enabled FORCE ROW LEVEL SECURITY on user-scoped tables with
# policies that read ``current_setting('app.current_user_id', true)::uuid``.
# Without the GUC set, SELECTs return empty and writes raise — producing the
# production 500s seen on authenticated endpoints.
#
# ``set_rls_user(session, user_id)`` tags the session with the authenticated
# UUID and sets the GUC for the currently open transaction. The ``after_begin``
# event listener then re-applies the GUC on any subsequent transaction started
# on the same session (e.g. after a mid-request commit).
# ---------------------------------------------------------------------------


def set_rls_user(session: Session, user_id) -> None:
    """Tag ``session`` so Postgres RLS policies see ``user_id`` as the acting user.

    - Stores the UUID in ``session.info`` so the ``after_begin`` hook re-applies
      it on every new transaction in this session.
    - Calls ``set_config`` immediately so the *already-open* transaction (if any)
      picks up the value too.

    Silent no-op on non-Postgres dialects (SQLite in tests) so nothing blows up.
    """
    uid = str(user_id)
    session.info["current_user_id"] = uid

    bind = session.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        return

    session.execute(
        text("SELECT set_config('app.current_user_id', :uid, true)"),
        {"uid": uid},
    )


@event.listens_for(SessionLocal, "after_begin")
def _apply_rls_guc(session: Session, transaction, connection) -> None:  # type: ignore[no-untyped-def]
    """Re-apply the RLS GUC every time a fresh transaction begins on the session."""
    if connection.dialect.name != "postgresql":
        return
    uid = session.info.get("current_user_id")
    if not uid:
        return
    connection.execute(
        text("SELECT set_config('app.current_user_id', :uid, true)"),
        {"uid": uid},
    )


# ---------------------------------------------------------------------------
# Pre-auth bypass window
#
# A handful of paths need to read/write user-scoped tables *before* any
# authenticated user exists:
#
#   * ``api.auth.get_current_user`` looks up ``users.clerk_user_id`` from
#     the JWT ``sub`` claim. At that point there is no authenticated user
#     UUID, so the ``app.current_user_id`` GUC cannot be set yet.
#   * ``api.webhooks.clerk_webhook`` creates ``users`` rows in response to
#     Clerk ``user.created`` events. No request-scoped user identity yet.
#
# With migration 0007's FORCE ROW LEVEL SECURITY on ``users``, those
# queries would return zero rows even to the ``postgres`` table owner.
# ``rls_bypass`` toggles ``row_security`` off for the duration of the
# block via ``SET LOCAL``, so it stays scoped to the current transaction
# and can never leak out. Use sparingly — every call site should be
# listed in the ADR-on-auth bootstrap.
# ---------------------------------------------------------------------------


class _RlsBypassCtx:
    """Internal — use :func:`rls_bypass`. Context manager shim."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._applied = False

    def __enter__(self) -> "_RlsBypassCtx":
        bind = self._session.get_bind()
        if bind is None or bind.dialect.name != "postgresql":
            return self
        # SET LOCAL scopes to the current transaction and reverts on commit
        # or rollback automatically — no manual restore needed in __exit__.
        self._session.execute(text("SET LOCAL row_security = off"))
        self._applied = True
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        # Intentional no-op: SET LOCAL is unset when the transaction ends.
        # If the caller does multiple commits inside the block they must
        # re-enter; that's loud at review time rather than silent at
        # runtime, which is what we want for a bypass primitive.
        return None


def rls_bypass(session: Session) -> _RlsBypassCtx:
    """Temporarily disable RLS policy enforcement for ``session``.

    Only for pre-auth bootstrap paths where ``set_rls_user`` cannot yet
    have a user_id to set. Runs ``SET LOCAL row_security = off`` so the
    bypass is scoped to the current transaction; any later ``commit()``
    restores enforcement automatically.

    Usage::

        with rls_bypass(db):
            user = db.query(User).filter(User.clerk_user_id == sub).first()
    """
    return _RlsBypassCtx(session)


def get_db():
    """Get database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_pool_stats():
    """
    Get connection pool statistics for monitoring.

    Returns:
        dict: Pool statistics including size, checked out connections, and overflow
    """
    pool = engine.pool
    return {
        "pool_size": pool.size(),
        "checked_out": pool.checkedout(),
        "overflow": pool.overflow(),
        "total_connections": pool.size() + pool.overflow(),
        "available": pool.size() - pool.checkedout(),
    }
