"""Unit tests for workers.idempotency.DurableIdempotencyStore.

Mirrors the loader dance in ``test_idempotency.py`` so the real module is
imported without the conftest's ``workers.idempotency`` stub.
"""

import importlib.util
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest


def _load_real_idempotency():
    module_path = Path(__file__).parent.parent / "workers" / "idempotency.py"
    spec = importlib.util.spec_from_file_location("workers.idempotency_real2", module_path)
    mod = importlib.util.module_from_spec(spec)

    fake_secrets = MagicMock()
    fake_secrets.get_secrets_manager.return_value = MagicMock()
    original = sys.modules.get("api.secrets")
    sys.modules["api.secrets"] = fake_secrets
    try:
        spec.loader.exec_module(mod)
    finally:
        if original is not None:
            sys.modules["api.secrets"] = original
        else:
            sys.modules.pop("api.secrets", None)
    return mod


_mod = _load_real_idempotency()
DurableIdempotencyStore = _mod.DurableIdempotencyStore


@pytest.fixture
def mock_db():
    """A minimal SQLAlchemy-Session-shaped mock."""
    db = MagicMock()
    return db


@pytest.fixture
def store():
    return DurableIdempotencyStore()


def test_try_claim_returns_true_when_insert_takes_effect(store, mock_db):
    mock_db.execute.return_value.rowcount = 1
    assert store.try_claim(mock_db, "msg-1", source="qstash") is True
    mock_db.commit.assert_called_once()


def test_try_claim_returns_false_when_row_already_exists(store, mock_db):
    mock_db.execute.return_value.rowcount = 0
    assert store.try_claim(mock_db, "msg-dup", source="qstash") is False
    mock_db.commit.assert_called_once()


def test_try_claim_fails_closed_on_db_error(store, mock_db):
    # SQLAlchemyError is caught; return False so we don't accidentally process.
    from sqlalchemy.exc import OperationalError

    mock_db.execute.side_effect = OperationalError("stmt", {}, Exception("boom"))
    assert store.try_claim(mock_db, "msg-err", source="stripe") is False
    mock_db.rollback.assert_called_once()


def test_mark_completed_updates_status_and_hash(store, mock_db):
    store.mark_completed(mock_db, "msg-1", result_hash="abc123")
    assert mock_db.execute.called
    params = mock_db.execute.call_args[0][1]
    assert params == {"mid": "msg-1", "rhash": "abc123"}
    mock_db.commit.assert_called_once()


def test_mark_completed_allows_missing_hash(store, mock_db):
    store.mark_completed(mock_db, "msg-1")
    params = mock_db.execute.call_args[0][1]
    assert params == {"mid": "msg-1", "rhash": None}


def test_mark_failed_deletes_row_so_retry_can_reclaim(store, mock_db):
    store.mark_failed(mock_db, "msg-1")
    # Inspect SQL text to confirm semantics: we delete so retry can reclaim.
    sql = str(mock_db.execute.call_args[0][0])
    assert "DELETE FROM processed_messages" in sql
    mock_db.commit.assert_called_once()


def test_mark_failed_rolls_back_on_error(store, mock_db):
    from sqlalchemy.exc import OperationalError

    mock_db.execute.side_effect = OperationalError("stmt", {}, Exception("boom"))
    # Should not raise — errors are swallowed with a log.
    store.mark_failed(mock_db, "msg-1")
    mock_db.rollback.assert_called_once()
