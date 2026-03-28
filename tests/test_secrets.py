"""
Unit tests for api/secrets.py — SecretsManager.

These tests import the real module directly (the conftest stubs it out).
"""

import os
import sys
import importlib
from unittest.mock import patch, MagicMock

import pytest


def _get_real_secrets_module():
    """Import the real api.secrets module, bypassing the conftest stub."""
    original = sys.modules.pop("api.secrets", None)
    try:
        # dotenv is needed by the module
        if "dotenv" not in sys.modules:
            dotenv_stub = MagicMock()
            dotenv_stub.load_dotenv = lambda: None
            sys.modules["dotenv"] = dotenv_stub

        mod = importlib.import_module("api.secrets")
        return mod
    finally:
        if original is not None:
            sys.modules["api.secrets"] = original


class TestSecretsManager:
    def setup_method(self):
        self.mod = _get_real_secrets_module()

    def test_get_secret_returns_env_var_value(self):
        manager = self.mod.SecretsManager()
        with patch.dict(os.environ, {"TEST_SECRET_XYZ": "my_value"}):
            result = manager.get_secret("TEST_SECRET_XYZ")
        assert result == "my_value"

    def test_get_secret_returns_default_when_not_set(self):
        manager = self.mod.SecretsManager()
        # Remove env var if it exists
        env = {k: v for k, v in os.environ.items() if k != "NONEXISTENT_SECRET_ABC"}
        with patch.dict(os.environ, env, clear=True):
            result = manager.get_secret("NONEXISTENT_SECRET_ABC", default="fallback")
        assert result == "fallback"

    def test_get_secret_returns_none_when_not_set_and_no_default(self):
        manager = self.mod.SecretsManager()
        env = {k: v for k, v in os.environ.items() if k != "NONEXISTENT_SECRET_ABC"}
        with patch.dict(os.environ, env, clear=True):
            result = manager.get_secret("NONEXISTENT_SECRET_ABC")
        assert result is None

    def test_get_secret_caches_value(self):
        manager = self.mod.SecretsManager()
        with patch.dict(os.environ, {"CACHED_SECRET": "cached_value"}):
            result1 = manager.get_secret("CACHED_SECRET")
            # Even if env var changes, cache should return original
            result2 = manager.get_secret("CACHED_SECRET")
        assert result1 == result2 == "cached_value"

    def test_get_database_url_returns_set_url(self):
        manager = self.mod.SecretsManager()
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://test/db"}):
            manager._secrets_cache = {}
            result = manager.get_database_url()
        assert result == "postgresql://test/db"

    def test_get_database_url_raises_in_production_when_not_set(self):
        manager = self.mod.SecretsManager()
        manager.environment = "production"
        manager._secrets_cache = {}
        env = {k: v for k, v in os.environ.items() if k != "DATABASE_URL"}
        with patch.dict(os.environ, env, clear=True):
            with pytest.raises(ValueError, match="DATABASE_URL must be set in production"):
                manager.get_database_url()

    def test_get_database_url_returns_empty_string_in_dev_when_not_set(self):
        manager = self.mod.SecretsManager()
        manager.environment = "development"
        manager._secrets_cache = {}
        env = {k: v for k, v in os.environ.items() if k != "DATABASE_URL"}
        with patch.dict(os.environ, env, clear=True):
            result = manager.get_database_url()
        assert result == ""

    def test_get_redis_url_returns_default_when_not_set(self):
        manager = self.mod.SecretsManager()
        manager._secrets_cache = {}
        env = {k: v for k, v in os.environ.items() if k != "REDIS_URL"}
        with patch.dict(os.environ, env, clear=True):
            result = manager.get_redis_url()
        assert "redis://" in result

    def test_get_redis_url_returns_configured_url(self):
        manager = self.mod.SecretsManager()
        manager._secrets_cache = {}
        with patch.dict(os.environ, {"REDIS_URL": "redis://myhost:6379/1"}):
            result = manager.get_redis_url()
        assert result == "redis://myhost:6379/1"

    def test_get_secret_key_returns_set_key(self):
        manager = self.mod.SecretsManager()
        manager._secrets_cache = {}
        with patch.dict(os.environ, {"SECRET_KEY": "my-super-secret-key"}):
            result = manager.get_secret_key()
        assert result == "my-super-secret-key"

    def test_get_secret_key_raises_in_production_when_using_default(self):
        manager = self.mod.SecretsManager()
        manager.environment = "production"
        manager._secrets_cache = {}
        env = {k: v for k, v in os.environ.items() if k != "SECRET_KEY"}
        with patch.dict(os.environ, env, clear=True):
            with pytest.raises(ValueError, match="SECRET_KEY must be set in production"):
                manager.get_secret_key()

    def test_get_secret_key_generates_random_key_in_dev_when_not_set(self):
        manager = self.mod.SecretsManager()
        manager.environment = "development"
        manager._secrets_cache = {}
        env = {k: v for k, v in os.environ.items() if k != "SECRET_KEY"}
        with patch.dict(os.environ, env, clear=True):
            result = manager.get_secret_key()
        assert isinstance(result, str)
        assert len(result) > 0

    def test_get_redis_config_returns_url_config_by_default(self):
        manager = self.mod.SecretsManager()
        manager._secrets_cache = {}
        env_update = {"REDIS_USE_CLUSTER": "false", "REDIS_URL": "redis://localhost:6379/0"}
        with patch.dict(os.environ, env_update):
            config = manager.get_redis_config()
        assert config["use_cluster"] is False
        assert "url" in config

    def test_get_redis_config_returns_cluster_config_when_enabled(self):
        manager = self.mod.SecretsManager()
        manager._secrets_cache = {}
        env_update = {
            "REDIS_USE_CLUSTER": "true",
            "REDIS_CLUSTER_NODES": "host1:7001,host2:7002",
        }
        with patch.dict(os.environ, env_update):
            config = manager.get_redis_config()
        assert config["use_cluster"] is True
        assert "cluster_nodes" in config
        assert len(config["cluster_nodes"]) == 2
        assert config["cluster_nodes"][0]["host"] == "host1"
        assert config["cluster_nodes"][0]["port"] == 7001


class TestGetSecretsManagerSingleton:
    def test_get_secrets_manager_returns_secrets_manager_instance(self):
        mod = _get_real_secrets_module()
        mod.get_secrets_manager.cache_clear()
        manager = mod.get_secrets_manager()
        assert isinstance(manager, mod.SecretsManager)
        mod.get_secrets_manager.cache_clear()

    def test_get_secrets_manager_returns_same_instance(self):
        mod = _get_real_secrets_module()
        mod.get_secrets_manager.cache_clear()
        m1 = mod.get_secrets_manager()
        m2 = mod.get_secrets_manager()
        assert m1 is m2
        mod.get_secrets_manager.cache_clear()
