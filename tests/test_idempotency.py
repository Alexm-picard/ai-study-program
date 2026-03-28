"""
Unit tests for workers/idempotency.py — IdempotencyStore.

The conftest stubs workers.idempotency at the sys.modules level, so we must
import the real module directly via importlib after temporarily removing the
stub, or by importing the source file's symbols without going through the
stub entry point.

We use a simpler approach: import the real module source by file path.
"""

import importlib.util
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest


def _load_real_idempotency():
    """Load the real workers/idempotency.py, bypassing the conftest stub."""
    module_path = Path(__file__).parent.parent / "workers" / "idempotency.py"
    spec = importlib.util.spec_from_file_location("workers.idempotency_real", module_path)
    mod = importlib.util.module_from_spec(spec)

    # Patch api.secrets inside the module before executing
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


_idempotency_mod = _load_real_idempotency()
IdempotencyStore = _idempotency_mod.IdempotencyStore
ProcessingState = _idempotency_mod.ProcessingState


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_redis():
    """Return a MagicMock that mimics a redis.Redis client."""
    return MagicMock()


@pytest.fixture
def store(mock_redis):
    """Return an IdempotencyStore backed by mock_redis."""
    return IdempotencyStore(redis_client=mock_redis)


# ---------------------------------------------------------------------------
# _get_key
# ---------------------------------------------------------------------------


def test_get_key_has_processing_prefix(store):
    key = store._get_key("abc123")
    assert key == "processing:abc123"


def test_get_key_is_deterministic(store):
    assert store._get_key("x") == store._get_key("x")


# ---------------------------------------------------------------------------
# check_processing_id
# ---------------------------------------------------------------------------


def test_check_processing_id_returns_none_when_key_missing(store, mock_redis):
    mock_redis.get.return_value = None
    result = store.check_processing_id("pid-1")
    assert result is None


def test_check_processing_id_returns_in_progress_state(store, mock_redis):
    mock_redis.get.return_value = ProcessingState.IN_PROGRESS.value
    result = store.check_processing_id("pid-1")
    assert result == ProcessingState.IN_PROGRESS


def test_check_processing_id_returns_completed_state(store, mock_redis):
    mock_redis.get.return_value = ProcessingState.COMPLETED.value
    result = store.check_processing_id("pid-1")
    assert result == ProcessingState.COMPLETED


def test_check_processing_id_returns_failed_state(store, mock_redis):
    mock_redis.get.return_value = ProcessingState.FAILED.value
    result = store.check_processing_id("pid-1")
    assert result == ProcessingState.FAILED


def test_check_processing_id_calls_redis_get_with_correct_key(store, mock_redis):
    mock_redis.get.return_value = None
    store.check_processing_id("test-pid")
    mock_redis.get.assert_called_once_with("processing:test-pid")


# ---------------------------------------------------------------------------
# mark_processing_id
# ---------------------------------------------------------------------------


def test_mark_processing_id_calls_setex_with_correct_args(store, mock_redis):
    store.mark_processing_id("pid-1", ProcessingState.COMPLETED)
    mock_redis.setex.assert_called_once_with("processing:pid-1", 86400, "COMPLETED")


def test_mark_processing_id_uses_custom_ttl(store, mock_redis):
    store.mark_processing_id("pid-1", ProcessingState.IN_PROGRESS, ttl=3600)
    mock_redis.setex.assert_called_once_with("processing:pid-1", 3600, "IN_PROGRESS")


def test_mark_processing_id_uses_failed_state(store, mock_redis):
    store.mark_processing_id("pid-1", ProcessingState.FAILED)
    mock_redis.setex.assert_called_once_with("processing:pid-1", 86400, "FAILED")


# ---------------------------------------------------------------------------
# is_already_processed
# ---------------------------------------------------------------------------


def test_is_already_processed_returns_false_when_key_absent(store, mock_redis):
    mock_redis.get.return_value = None
    assert store.is_already_processed("pid-1") is False


def test_is_already_processed_returns_true_when_key_present(store, mock_redis):
    mock_redis.get.return_value = ProcessingState.IN_PROGRESS.value
    assert store.is_already_processed("pid-1") is True


def test_is_already_processed_returns_true_for_completed(store, mock_redis):
    mock_redis.get.return_value = ProcessingState.COMPLETED.value
    assert store.is_already_processed("pid-1") is True


def test_is_already_processed_returns_true_for_failed(store, mock_redis):
    mock_redis.get.return_value = ProcessingState.FAILED.value
    assert store.is_already_processed("pid-1") is True


# ---------------------------------------------------------------------------
# try_claim — atomic SET NX
# ---------------------------------------------------------------------------


def test_try_claim_returns_true_when_key_newly_set(store, mock_redis):
    mock_redis.set.return_value = True
    assert store.try_claim("pid-1") is True


def test_try_claim_returns_false_when_key_already_exists(store, mock_redis):
    mock_redis.set.return_value = None  # Redis SET NX returns None when key exists
    assert store.try_claim("pid-1") is False


def test_try_claim_calls_redis_set_with_nx_and_ex(store, mock_redis):
    mock_redis.set.return_value = True
    store.try_claim("pid-1")
    mock_redis.set.assert_called_once_with("processing:pid-1", "IN_PROGRESS", nx=True, ex=86400)


def test_try_claim_uses_custom_ttl(store, mock_redis):
    mock_redis.set.return_value = True
    store.try_claim("pid-1", ttl=3600)
    mock_redis.set.assert_called_once_with("processing:pid-1", "IN_PROGRESS", nx=True, ex=3600)


def test_try_claim_returns_false_when_set_returns_false(store, mock_redis):
    mock_redis.set.return_value = False
    assert store.try_claim("pid-1") is False


# ---------------------------------------------------------------------------
# ProcessingState enum
# ---------------------------------------------------------------------------


def test_processing_state_values():
    assert ProcessingState.IN_PROGRESS.value == "IN_PROGRESS"
    assert ProcessingState.COMPLETED.value == "COMPLETED"
    assert ProcessingState.FAILED.value == "FAILED"


def test_processing_state_is_string_enum():
    assert isinstance(ProcessingState.IN_PROGRESS, str)
