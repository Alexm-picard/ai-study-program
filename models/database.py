"""Database connection and session management."""

from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError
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
# Row-Level Security: per-transaction scope.
#
# Every user-scoped table has a ``user_isolation`` policy that reads
# ``current_setting('app.current_user_id', true)::uuid``. Policies only apply
# to roles that cannot bypass them, and Supabase's ``postgres`` login role has
# BYPASSRLS, so setting the GUC is not enough on its own: the transaction must
# also run as a restricted role (``settings.rls_db_role``, migration 0011).
#
# ``set_rls_user(session, user_id)`` tags the session with the authenticated
# UUID and scopes the currently open transaction. The ``after_begin`` event
# listener then re-applies the scope on any subsequent transaction started on
# the same session (e.g. after a mid-request commit).
#
# Sessions that are never tagged (webhooks, workers, audit logging) stay on the
# connecting role: they act for the system rather than for one user.
# ---------------------------------------------------------------------------


def _apply_scope(executor, uid: str) -> None:  # type: ignore[no-untyped-def]
    """Set the acting user, and the restricted role if configured, for this transaction.

    ``set_config(..., true)`` is ``SET LOCAL``: both settings revert when the
    transaction ends, so they cannot leak through a pooled connection.
    """
    if settings.rls_db_role:
        executor.execute(
            text(
                "SELECT set_config('app.current_user_id', :uid, true), "
                "set_config('role', :role, true)"
            ),
            {"uid": uid, "role": settings.rls_db_role},
        )
        return
    executor.execute(
        text("SELECT set_config('app.current_user_id', :uid, true)"),
        {"uid": uid},
    )


def set_rls_user(session: Session, user_id) -> None:
    """Tag ``session`` so Postgres RLS policies see ``user_id`` as the acting user.

    - Stores the UUID in ``session.info`` so the ``after_begin`` hook re-applies
      it on every new transaction in this session.
    - Scopes the *already-open* transaction (if any) immediately too.

    Silent no-op on non-Postgres dialects (SQLite in tests) so nothing blows up.
    """
    uid = str(user_id)
    session.info["current_user_id"] = uid

    bind = session.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        return

    _apply_scope(session, uid)


@event.listens_for(SessionLocal, "after_begin")
def _apply_rls_guc(session: Session, transaction, connection) -> None:  # type: ignore[no-untyped-def]
    """Re-apply the RLS scope every time a fresh transaction begins on the session."""
    if connection.dialect.name != "postgresql":
        return
    uid = session.info.get("current_user_id")
    if not uid:
        return
    _apply_scope(connection, uid)


# ---------------------------------------------------------------------------
# Bypass window
#
# Two kinds of path need rows the acting user's policies hide:
#
#   * Pre-auth: ``api.auth.get_current_user`` looks up ``users`` by the JWT
#     ``sub`` claim, and ``api.webhooks`` creates ``users`` rows, before any
#     user UUID is known.
#   * Deliberate cross-user reads, after the handler has authorised them:
#     inviting a collaborator by email, opening a share link, listing
#     collaborators' emails, and computing a study pack's shared streak.
#
# ``rls_bypass`` returns to the connecting role for the block, then restores
# the user's scope. Keep blocks small and free of commits: a commit starts a
# new transaction, which ``after_begin`` scopes to the user again. Do not nest.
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
        if settings.rls_db_role:
            self._session.execute(text("SELECT set_config('role', 'none', true)"))
        else:
            self._session.execute(text("SET LOCAL row_security = off"))
        self._applied = True
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        # Without a restricted role there is nothing to restore: SET LOCAL
        # ends with the transaction.
        uid = self._session.info.get("current_user_id")
        if not (self._applied and settings.rls_db_role and uid):
            return None
        try:
            _apply_scope(self._session, uid)
        except SQLAlchemyError:
            # A failed transaction rejects every statement until rollback, and
            # the next one is re-scoped by ``after_begin``. Only swallow this
            # when the block already raised, so the original error surfaces.
            if exc_type is None:
                raise
        return None


def rls_bypass(session: Session) -> _RlsBypassCtx:
    """Run a block on the connecting role instead of the acting user's.

    For the paths listed above only. Usage::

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
