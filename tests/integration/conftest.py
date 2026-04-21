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
