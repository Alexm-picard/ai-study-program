"""
Unit tests for services/pinecone_client.py — get_pinecone_index.

The Pinecone SDK is mocked. These tests import the real module directly.
"""

import sys
import importlib
from unittest.mock import MagicMock, patch


def _get_real_pinecone_module():
    """Import the real services.pinecone_client module, bypassing the conftest stub."""
    original = sys.modules.pop("services.pinecone_client", None)
    try:
        mod = importlib.import_module("services.pinecone_client")
        return mod
    finally:
        if original is not None:
            sys.modules["services.pinecone_client"] = original


class TestGetPineconeIndex:
    def setup_method(self):
        self.mod = _get_real_pinecone_module()

    def test_get_pinecone_index_returns_index_object(self):
        mock_index = MagicMock()
        mock_pc_instance = MagicMock()
        mock_pc_instance.Index.return_value = mock_index
        mock_pinecone_cls = MagicMock(return_value=mock_pc_instance)

        with patch.object(self.mod, "Pinecone", mock_pinecone_cls):
            self.mod.get_pinecone_index.cache_clear()
            index = self.mod.get_pinecone_index()

        assert index is mock_index
        self.mod.get_pinecone_index.cache_clear()

    def test_get_pinecone_index_uses_api_key_from_settings(self):
        mock_index = MagicMock()
        mock_pc_instance = MagicMock()
        mock_pc_instance.Index.return_value = mock_index
        mock_pinecone_cls = MagicMock(return_value=mock_pc_instance)

        with patch.object(self.mod, "Pinecone", mock_pinecone_cls):
            self.mod.get_pinecone_index.cache_clear()
            self.mod.get_pinecone_index()

        mock_pinecone_cls.assert_called_once()
        # api_key should be passed
        call_kwargs = mock_pinecone_cls.call_args
        assert "api_key" in call_kwargs[1] or len(call_kwargs[0]) > 0
        self.mod.get_pinecone_index.cache_clear()

    def test_get_pinecone_index_uses_index_name_from_settings(self):
        mock_index = MagicMock()
        mock_pc_instance = MagicMock()
        mock_pc_instance.Index.return_value = mock_index
        mock_pinecone_cls = MagicMock(return_value=mock_pc_instance)

        from api.config import settings

        expected_index_name = settings.pinecone_index_name

        with patch.object(self.mod, "Pinecone", mock_pinecone_cls):
            self.mod.get_pinecone_index.cache_clear()
            self.mod.get_pinecone_index()

        mock_pc_instance.Index.assert_called_once_with(expected_index_name)
        self.mod.get_pinecone_index.cache_clear()

    def test_get_pinecone_index_returns_same_instance_on_repeated_calls(self):
        mock_index = MagicMock()
        mock_pc_instance = MagicMock()
        mock_pc_instance.Index.return_value = mock_index
        mock_pinecone_cls = MagicMock(return_value=mock_pc_instance)

        with patch.object(self.mod, "Pinecone", mock_pinecone_cls):
            self.mod.get_pinecone_index.cache_clear()
            idx1 = self.mod.get_pinecone_index()
            idx2 = self.mod.get_pinecone_index()

        assert idx1 is idx2
        self.mod.get_pinecone_index.cache_clear()

    def test_get_pinecone_index_creates_pinecone_only_once(self):
        mock_index = MagicMock()
        mock_pc_instance = MagicMock()
        mock_pc_instance.Index.return_value = mock_index
        mock_pinecone_cls = MagicMock(return_value=mock_pc_instance)

        with patch.object(self.mod, "Pinecone", mock_pinecone_cls):
            self.mod.get_pinecone_index.cache_clear()
            self.mod.get_pinecone_index()
            self.mod.get_pinecone_index()
            self.mod.get_pinecone_index()

        # Pinecone() constructor called only once due to lru_cache
        assert mock_pinecone_cls.call_count == 1
        self.mod.get_pinecone_index.cache_clear()
