"""
Unit tests for services/qstash_client.py — QStashClient.

The qstash SDK is mocked at the boundary. These tests import the real module
directly (bypassing the conftest stub).
"""

import sys
import importlib
from unittest.mock import MagicMock, patch


def _get_real_qstash_module():
    """Import the real services.qstash_client module, bypassing the conftest stub."""
    original = sys.modules.pop("services.qstash_client", None)
    try:
        mod = importlib.import_module("services.qstash_client")
        return mod
    finally:
        if original is not None:
            sys.modules["services.qstash_client"] = original


# ---------------------------------------------------------------------------
# _qstash_base_url helper
# ---------------------------------------------------------------------------


class TestQStashBaseUrl:
    def setup_method(self):
        self.mod = _get_real_qstash_module()

    def test_returns_scheme_and_host_from_full_url(self):
        result = self.mod._qstash_base_url("https://qstash.upstash.io/v2/publish/")
        assert result == "https://qstash.upstash.io"

    def test_returns_none_for_empty_string(self):
        result = self.mod._qstash_base_url("")
        assert result is None

    def test_returns_none_for_none_input(self):
        result = self.mod._qstash_base_url(None)
        assert result is None

    def test_returns_scheme_and_host_without_path(self):
        result = self.mod._qstash_base_url("https://myhost.example.com")
        assert result == "https://myhost.example.com"

    def test_returns_scheme_and_host_ignoring_path(self):
        result = self.mod._qstash_base_url("https://api.example.com/some/deep/path?foo=bar")
        assert result == "https://api.example.com"

    def test_handles_http_scheme(self):
        result = self.mod._qstash_base_url("http://localhost:8080/publish/")
        assert result == "http://localhost:8080"

    def test_returns_none_when_no_scheme_or_netloc(self):
        result = self.mod._qstash_base_url("not-a-url")
        assert result is None


# ---------------------------------------------------------------------------
# QStashClient — publish_document_processing
# ---------------------------------------------------------------------------


class TestQStashClientPublishDocumentProcessing:
    def setup_method(self):
        self.mod = _get_real_qstash_module()

    def _make_client(self):
        """Create a QStashClient with a mocked QStash SDK instance."""
        mock_qstash_instance = MagicMock()
        mock_message_response = MagicMock()
        mock_message_response.message_id = "msg_test_123"
        mock_qstash_instance.message.publish_json.return_value = mock_message_response

        mock_qstash_cls = MagicMock(return_value=mock_qstash_instance)

        with patch.object(self.mod, "QStash", mock_qstash_cls):
            client = self.mod.QStashClient(token="test_token")

        return client, mock_qstash_instance

    def test_publish_document_processing_returns_message_id(self):
        client, mock_qstash = self._make_client()
        message_id = client.publish_document_processing(
            message_body={"document_id": "doc123"},
            destination_url="https://example.com/webhook",
        )
        assert message_id == "msg_test_123"

    def test_publish_document_processing_calls_publish_json_with_correct_url(self):
        client, mock_qstash = self._make_client()
        client.publish_document_processing(
            message_body={"document_id": "doc456"},
            destination_url="https://api.example.com/process",
        )
        call_kwargs = mock_qstash.message.publish_json.call_args
        assert call_kwargs[1]["url"] == "https://api.example.com/process"

    def test_publish_document_processing_sends_message_body(self):
        client, mock_qstash = self._make_client()
        body = {"document_id": "abc", "user_id": "user1", "file_type": "PDF"}
        client.publish_document_processing(
            message_body=body,
            destination_url="https://example.com/process",
        )
        call_kwargs = mock_qstash.message.publish_json.call_args
        assert call_kwargs[1]["body"] == body

    def test_publish_document_processing_includes_content_type_header(self):
        client, mock_qstash = self._make_client()
        client.publish_document_processing(
            message_body={"x": 1},
            destination_url="https://example.com",
        )
        call_kwargs = mock_qstash.message.publish_json.call_args
        headers = call_kwargs[1]["headers"]
        assert headers["Content-Type"] == "application/json"


# ---------------------------------------------------------------------------
# get_qstash_client singleton
# ---------------------------------------------------------------------------


class TestGetQStashClient:
    def setup_method(self):
        self.mod = _get_real_qstash_module()

    def test_get_qstash_client_returns_qstash_client_instance(self):
        mock_qstash_instance = MagicMock()
        mock_qstash_cls = MagicMock(return_value=mock_qstash_instance)

        with patch.object(self.mod, "QStash", mock_qstash_cls):
            self.mod.get_qstash_client.cache_clear()
            client = self.mod.get_qstash_client()
        assert isinstance(client, self.mod.QStashClient)
        self.mod.get_qstash_client.cache_clear()

    def test_get_qstash_client_returns_same_instance(self):
        mock_qstash_instance = MagicMock()
        mock_qstash_cls = MagicMock(return_value=mock_qstash_instance)

        with patch.object(self.mod, "QStash", mock_qstash_cls):
            self.mod.get_qstash_client.cache_clear()
            c1 = self.mod.get_qstash_client()
            c2 = self.mod.get_qstash_client()
        assert c1 is c2
        self.mod.get_qstash_client.cache_clear()
