"""Tests for the per-request Postgres RLS GUC setter in models/database.py.

Migration 0004 enforces `app.current_user_id` on documents/chunks/flashcards/
chat_sessions/chat_messages.  Without this hook, every request against those
tables returns empty (reads) or raises (writes) — producing production 500s.

SQLite cannot validate the actual RLS behaviour (no RLS engine), so these tests
verify the contract:

1. ``set_rls_user`` tags ``session.info["current_user_id"]``.
2. ``set_rls_user`` issues ``SELECT set_config(...)`` on Postgres only.
3. The ``after_begin`` event listener re-applies the GUC after a new
   transaction begins on a tagged session, and is a no-op on SQLite.
"""

from __future__ import annotations

import uuid
from unittest.mock import MagicMock

import pytest


def test_set_rls_user_tags_session_info():
    from models.database import set_rls_user

    # Fake session with a sqlite-like bind so we don't emit SQL
    session = MagicMock()
    session.info = {}
    session.get_bind.return_value.dialect.name = "sqlite"

    uid = uuid.uuid4()
    set_rls_user(session, uid)

    assert session.info["current_user_id"] == str(uid)
    session.execute.assert_not_called()


def test_set_rls_user_no_bind_is_safe():
    """If the session has no bind yet, we must not crash or emit SQL."""
    from models.database import set_rls_user

    session = MagicMock()
    session.info = {}
    session.get_bind.return_value = None

    set_rls_user(session, uuid.uuid4())
    session.execute.assert_not_called()


def test_set_rls_user_emits_set_config_on_postgres():
    from sqlalchemy import text  # noqa: F401 — imported for parity with prod path

    from models.database import set_rls_user

    session = MagicMock()
    session.info = {}
    session.get_bind.return_value.dialect.name = "postgresql"

    uid = uuid.uuid4()
    set_rls_user(session, uid)

    # One execute call, with the exact GUC name + the uid bind param
    assert session.execute.call_count == 1
    args, _ = session.execute.call_args
    sql_stmt, params = args
    assert "set_config" in str(sql_stmt)
    assert "app.current_user_id" in str(sql_stmt)
    assert params == {"uid": str(uid)}


def test_after_begin_listener_noops_on_sqlite():
    """The production event listener must silently pass on non-postgres dialects."""
    from models.database import _apply_rls_guc

    connection = MagicMock()
    connection.dialect.name = "sqlite"
    session = MagicMock()
    session.info = {"current_user_id": str(uuid.uuid4())}

    _apply_rls_guc(session, transaction=MagicMock(), connection=connection)

    connection.execute.assert_not_called()


def test_after_begin_listener_noops_when_session_untagged():
    """Sessions that never called set_rls_user should not emit SET."""
    from models.database import _apply_rls_guc

    connection = MagicMock()
    connection.dialect.name = "postgresql"
    session = MagicMock()
    session.info = {}

    _apply_rls_guc(session, transaction=MagicMock(), connection=connection)

    connection.execute.assert_not_called()


def test_after_begin_listener_applies_guc_on_postgres():
    """A tagged session starting a new tx must re-emit set_config."""
    from models.database import _apply_rls_guc

    connection = MagicMock()
    connection.dialect.name = "postgresql"
    uid = str(uuid.uuid4())
    session = MagicMock()
    session.info = {"current_user_id": uid}

    _apply_rls_guc(session, transaction=MagicMock(), connection=connection)

    assert connection.execute.call_count == 1
    args, _ = connection.execute.call_args
    sql_stmt, params = args
    assert "set_config" in str(sql_stmt)
    assert params == {"uid": uid}


@pytest.mark.parametrize("uid", [uuid.uuid4(), str(uuid.uuid4())])
def test_set_rls_user_accepts_uuid_or_str(uid):
    """Callers may pass either a UUID object or a pre-stringified one."""
    from models.database import set_rls_user

    session = MagicMock()
    session.info = {}
    session.get_bind.return_value.dialect.name = "sqlite"

    set_rls_user(session, uid)

    assert session.info["current_user_id"] == str(uid)


def test_scope_also_switches_role_when_configured(monkeypatch):
    """With RLS_DB_ROLE set, one statement sets both the user and the role."""
    from api.config import settings
    from models.database import set_rls_user

    monkeypatch.setattr(settings, "rls_db_role", "app_user")
    session = MagicMock()
    session.info = {}
    session.get_bind.return_value.dialect.name = "postgresql"

    uid = uuid.uuid4()
    set_rls_user(session, uid)

    assert session.execute.call_count == 1
    sql_stmt, params = session.execute.call_args[0]
    assert "set_config('role', :role, true)" in str(sql_stmt)
    assert params == {"uid": str(uid), "role": "app_user"}
