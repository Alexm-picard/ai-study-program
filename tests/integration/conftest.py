"""Integration test fixtures using testcontainers + real Postgres/pgvector.

These fixtures spin up a real Postgres container with the pgvector extension
enabled, run Alembic migrations against it, and expose a SQLAlchemy Session
for tests to use. The container is shared across the test session to avoid
the cost of boot + migration on every test.

Scope boundary: this conftest only applies to tests under ``tests/integration``.
The unit-test conftest at ``tests/conftest.py`` installs sys.modules stubs for
pgvector, Supabase, Clerk, QStash, Redis, etc. Those stubs are still active
when integration tests run (pytest does not unload parent conftests), but
because integration tests construct their own engine/session directly from
real Postgres and import models from ``models/``, the stubs do not interfere
with the database-facing behaviour we care about here.
"""

import os
import subprocess

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from testcontainers.postgres import PostgresContainer

POSTGRES_IMAGE = "pgvector/pgvector:pg16"


@pytest.fixture(scope="session")
def pg_container():
    """Start a Postgres+pgvector container for the whole test session."""
    with PostgresContainer(POSTGRES_IMAGE) as container:
        yield container


@pytest.fixture(scope="session")
def pg_engine(pg_container):
    """SQLAlchemy engine bound to the containerised Postgres.

    Enables the ``vector`` extension and applies all Alembic migrations so
    the schema matches production.
    """
    url = pg_container.get_connection_url()
    engine = create_engine(url, echo=False)

    # Enable pgvector extension (required before migrations create Vector columns).
    with engine.connect() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        conn.commit()

    # Run all alembic migrations against the container DB.
    env = os.environ.copy()
    env["DIRECT_DATABASE_URL"] = url
    # Resolve the repo root from this file's location rather than hardcoding a path
    # (this file lives at <repo>/tests/integration/conftest.py).
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    result = subprocess.run(  # noqa: S603, S607 - trusted internal command, not user input
        ["python", "-m", "alembic", "upgrade", "head"],
        env=env,
        capture_output=True,
        text=True,
        cwd=repo_root,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Alembic failed: {result.stderr}")

    # Create a non-superuser role for RLS enforcement tests.
    #
    # Postgres superusers and roles with BYPASSRLS always skip RLS, even
    # when ``FORCE ROW LEVEL SECURITY`` is set. The default testcontainers
    # user is a superuser, so any test querying with the default role
    # would never see RLS in action. The cross-tenant matrix tests
    # ``SET LOCAL ROLE app_rls_test`` to a role that lacks both
    # superuser and BYPASSRLS, so the policies actually fire.
    with engine.connect() as conn:
        conn.execute(text("DROP ROLE IF EXISTS app_rls_test"))
        conn.execute(text("CREATE ROLE app_rls_test NOSUPERUSER NOBYPASSRLS LOGIN"))
        conn.execute(text("GRANT USAGE ON SCHEMA public TO app_rls_test"))
        conn.execute(
            text(
                "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO app_rls_test"
            )
        )
        conn.execute(text("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO app_rls_test"))
        conn.commit()

    yield engine
    engine.dispose()


@pytest.fixture
def pg_session(pg_engine):
    """Per-test SQLAlchemy session. Rolls back on teardown for isolation."""
    Session = sessionmaker(bind=pg_engine)
    session = Session()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


# ---------------------------------------------------------------------------
# Back-compat aliases
# ---------------------------------------------------------------------------
# Earlier integration tests referenced ``integration_engine`` / ``integration_db``
# fixture names. Keep those working by re-exporting the new ones under the old
# names so we don't have to rewrite existing tests in one go.


@pytest.fixture(scope="session")
def integration_engine(pg_engine):
    return pg_engine


@pytest.fixture
def integration_db(pg_session):
    return pg_session


@pytest.fixture
def strict_client(pg_session):
    """FastAPI TestClient with ``raise_server_exceptions=True`` for integration
    tests that hit the HTTP layer.

    The unit-tier client (``tests/conftest.py::client``) sets this to False on
    purpose — many unit tests assert on a response code even when the handler
    internally raised and was mapped to a 500. That's fine for unit coverage
    but hides regressions in anything the handler delegates to at run time
    (Sentry wiring, JWT decode, DB connection).

    Integration tests must not hide those, so this fixture propagates server
    exceptions and binds ``get_db`` to the real containerised Postgres
    session. Tests opt in by requesting ``strict_client`` as a fixture.
    """
    from fastapi.testclient import TestClient

    from api.main import app
    from models.database import get_db

    def _override_get_db():
        try:
            yield pg_session
        finally:
            pass  # session lifecycle is owned by the pg_session fixture

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app, raise_server_exceptions=True) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_db, None)
