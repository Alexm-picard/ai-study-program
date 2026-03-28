"""
Direct unit tests for workers/idempotency.py — IdempotencyStore.

These import the real module and mock Redis directly.
The test_idempotency.py already exists in the test suite but covers the
conftest stub; this file tests the actual implementation.
"""

import sys
import importlib
from unittest.mock import MagicMock, patch

import pytest


def _get_real_idempotency_module():
    """Import the real workers.idempotency module, bypassing the conftest stub."""
    original = sys.modules.pop("workers.idempotency", None)
    try:
        mod = importlib.import_module("workers.idempotency")
        return mod
    finally:
        if original is not None:
            sys.modules["workers.idempotency"] = original


@pytest.fixture
def mod():
    return _get_real_idempotency_module()


@pytest.fixture
def mock_redis():
    r = MagicMock()
    return r


@pytest.fixture
def store(mod, mock_redis):
    return mod.IdempotencyStore(redis_client=mock_redis)


# ---------------------------------------------------------------------------
# ProcessingState enum
# ---------------------------------------------------------------------------


class TestProcessingState:
    def test_in_progress_value(self, mod):
        assert mod.ProcessingState.IN_PROGRESS == "IN_PROGRESS"

    def test_completed_value(self, mod):
        assert mod.ProcessingState.COMPLETED == "COMPLETED"

    def test_failed_value(self, mod):
        assert mod.ProcessingState.FAILED == "FAILED"


# ---------------------------------------------------------------------------
# _get_key
# ---------------------------------------------------------------------------


class TestGetKey:
    def test_key_has_processing_prefix(self, store):
        key = store._get_key("abc123")
        assert key == "processing:abc123"

    def test_key_includes_processing_id(self, store):
        key = store._get_key("my-proc-id")
        assert "my-proc-id" in key


# ---------------------------------------------------------------------------
# check_processing_id
# ---------------------------------------------------------------------------


class TestCheckProcessingId:
    def test_returns_none_when_key_not_set(self, store, mock_redis):
        mock_redis.get.return_value = None
        result = store.check_processing_id("proc_001")
        assert result is None

    def test_returns_completed_state_when_set(self, store, mock_redis, mod):
        mock_redis.get.return_value = "COMPLETED"
        result = store.check_processing_id("proc_001")
        assert result == mod.ProcessingState.COMPLETED

    def test_returns_in_progress_state(self, store, mock_redis, mod):
        mock_redis.get.return_value = "IN_PROGRESS"
        result = store.check_processing_id("proc_002")
        assert result == mod.ProcessingState.IN_PROGRESS

    def test_returns_failed_state(self, store, mock_redis, mod):
        mock_redis.get.return_value = "FAILED"
        result = store.check_processing_id("proc_003")
        assert result == mod.ProcessingState.FAILED

    def test_calls_redis_get_with_correct_key(self, store, mock_redis):
        mock_redis.get.return_value = None
        store.check_processing_id("my-id")
        mock_redis.get.assert_called_once_with("processing:my-id")


# ---------------------------------------------------------------------------
# mark_processing_id
# ---------------------------------------------------------------------------


class TestMarkProcessingId:
    def test_calls_setex_with_correct_key(self, store, mock_redis, mod):
        store.mark_processing_id("proc_mark_01", mod.ProcessingState.COMPLETED)
        mock_redis.setex.assert_called_once()
        call_args = mock_redis.setex.call_args
        assert call_args[0][0] == "processing:proc_mark_01"

    def test_calls_setex_with_state_value(self, store, mock_redis, mod):
        store.mark_processing_id("proc_mark_02", mod.ProcessingState.FAILED)
        call_args = mock_redis.setex.call_args
        assert call_args[0][2] == "FAILED"

    def test_uses_default_ttl_of_86400(self, store, mock_redis, mod):
        store.mark_processing_id("proc_mark_03", mod.ProcessingState.IN_PROGRESS)
        call_args = mock_redis.setex.call_args
        assert call_args[0][1] == 86400

    def test_uses_custom_ttl(self, store, mock_redis, mod):
        store.mark_processing_id("proc_mark_04", mod.ProcessingState.COMPLETED, ttl=3600)
        call_args = mock_redis.setex.call_args
        assert call_args[0][1] == 3600


# ---------------------------------------------------------------------------
# is_already_processed
# ---------------------------------------------------------------------------


class TestIsAlreadyProcessed:
    def test_returns_false_when_not_set(self, store, mock_redis):
        mock_redis.get.return_value = None
        assert store.is_already_processed("proc_check_01") is False

    def test_returns_true_when_completed(self, store, mock_redis):
        mock_redis.get.return_value = "COMPLETED"
        assert store.is_already_processed("proc_check_02") is True

    def test_returns_true_when_in_progress(self, store, mock_redis):
        mock_redis.get.return_value = "IN_PROGRESS"
        assert store.is_already_processed("proc_check_03") is True

    def test_returns_true_when_failed(self, store, mock_redis):
        mock_redis.get.return_value = "FAILED"
        assert store.is_already_processed("proc_check_04") is True


# ---------------------------------------------------------------------------
# try_claim
# ---------------------------------------------------------------------------


class TestTryClaim:
    def test_returns_true_when_key_set_successfully(self, store, mock_redis):
        mock_redis.set.return_value = True
        result = store.try_claim("proc_claim_01")
        assert result is True

    def test_returns_false_when_key_already_exists(self, store, mock_redis):
        mock_redis.set.return_value = None  # SET NX returns None if key exists
        result = store.try_claim("proc_claim_02")
        assert result is False

    def test_calls_redis_set_with_nx_flag(self, store, mock_redis, mod):
        mock_redis.set.return_value = True
        store.try_claim("proc_claim_03")
        call_kwargs = mock_redis.set.call_args[1]
        assert call_kwargs.get("nx") is True

    def test_calls_redis_set_with_in_progress_value(self, store, mock_redis, mod):
        mock_redis.set.return_value = True
        store.try_claim("proc_claim_04")
        call_args = mock_redis.set.call_args
        assert call_args[0][1] == "IN_PROGRESS"

    def test_uses_default_ttl_of_86400(self, store, mock_redis, mod):
        mock_redis.set.return_value = True
        store.try_claim("proc_claim_05")
        call_kwargs = mock_redis.set.call_args[1]
        assert call_kwargs.get("ex") == 86400

    def test_uses_custom_ttl(self, store, mock_redis, mod):
        mock_redis.set.return_value = True
        store.try_claim("proc_claim_06", ttl=3600)
        call_kwargs = mock_redis.set.call_args[1]
        assert call_kwargs.get("ex") == 3600


# ---------------------------------------------------------------------------
# IdempotencyStore — auto-create from secrets manager (lines 33-37)
# ---------------------------------------------------------------------------


class TestIdempotencyStoreAutoInit:
    def test_creates_redis_from_secrets_manager_when_no_client_provided(self, mod):
        """When redis_client is None, creates redis client from secrets manager config."""

        mock_secrets = MagicMock()
        mock_secrets.get_redis_config.return_value = {"url": "redis://localhost:6379/0"}

        mock_redis_client = MagicMock()

        with patch.object(mod, "get_secrets_manager", return_value=mock_secrets):
            with patch.object(mod.redis, "from_url", return_value=mock_redis_client):
                store = mod.IdempotencyStore(redis_client=None)

        assert store.redis_client is mock_redis_client
        mock_secrets.get_secrets_manager.assert_not_called()  # Just a sanity check
        mock_secrets.get_redis_config.assert_called_once()

    def test_uses_default_redis_url_when_config_has_no_url(self, mod):
        """Falls back to default URL when config dict has no 'url' key."""
        mock_secrets = MagicMock()
        mock_secrets.get_redis_config.return_value = {}  # empty config

        mock_redis_client = MagicMock()

        with patch.object(mod, "get_secrets_manager", return_value=mock_secrets):
            with patch.object(
                mod.redis, "from_url", return_value=mock_redis_client
            ) as mock_from_url:
                store = mod.IdempotencyStore(redis_client=None)

        call_url = mock_from_url.call_args[0][0]
        assert "redis://" in call_url
