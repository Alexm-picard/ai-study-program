"""Tests for ``models.database.rls_bypass``.

The helper is a narrow primitive used by pre-auth paths (Clerk webhook,
JWT lookup) that need to query ``users`` before a request-scoped user
identity exists. SQLite in the test harness has no RLS, so these tests
verify the API contract (context-manager interface, no-op on non-PG
dialects, no side effects if the block succeeds) rather than the
Postgres-side row_security behaviour — which is covered by an
integration test that requires a live Postgres (see ``tests/integration``).
"""

from unittest.mock import MagicMock

from models.database import rls_bypass


def test_rls_bypass_is_noop_on_sqlite(db_session):
    # db_session is SQLite in tests — the helper must not raise.
    with rls_bypass(db_session):
        pass


def test_rls_bypass_returns_context_manager(db_session):
    ctx = rls_bypass(db_session)
    assert hasattr(ctx, "__enter__")
    assert hasattr(ctx, "__exit__")


def test_rls_bypass_does_not_alter_sqlite_query_results(db_session, test_user):
    # Sanity: the bypass must not change which rows we see on a non-PG
    # engine. A query inside the block returns exactly what a query
    # outside it does.
    from models.user import User

    outside = db_session.query(User).filter(User.user_id == test_user.user_id).first()

    with rls_bypass(db_session):
        inside = db_session.query(User).filter(User.user_id == test_user.user_id).first()

    assert outside is not None and inside is not None
    assert outside.user_id == inside.user_id


def test_rls_bypass_executes_set_local_on_postgresql():
    """On a Postgres session the helper must issue ``SET LOCAL row_security = off``."""
    from sqlalchemy import text as sa_text

    mock_session = MagicMock()
    mock_bind = MagicMock()
    mock_bind.dialect.name = "postgresql"
    mock_session.get_bind.return_value = mock_bind

    with rls_bypass(mock_session):
        pass

    # One execute call with the SET LOCAL statement.
    assert mock_session.execute.called
    call_arg = mock_session.execute.call_args[0][0]
    # Compare rendered text — SQLAlchemy wraps the raw string.
    assert "row_security" in str(call_arg.compile()) or "row_security" in str(call_arg)
    # Sanity: it's a SQLAlchemy TextClause, not a plain str.
    assert isinstance(call_arg, type(sa_text("x")))


def test_rls_bypass_does_not_execute_on_non_postgres_dialect():
    mock_session = MagicMock()
    mock_bind = MagicMock()
    mock_bind.dialect.name = "sqlite"
    mock_session.get_bind.return_value = mock_bind

    with rls_bypass(mock_session):
        pass

    mock_session.execute.assert_not_called()


def test_rls_bypass_handles_unbound_session():
    mock_session = MagicMock()
    mock_session.get_bind.return_value = None

    with rls_bypass(mock_session):
        pass

    mock_session.execute.assert_not_called()
