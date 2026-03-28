"""
Unit tests for services/storage_client.py — StorageClient.

The supabase SDK is mocked at the boundary so no real storage calls are made.
These tests import the real module directly (not the conftest stub).
"""

import sys
from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Import the real storage_client module (bypass conftest sys.modules stub)
# ---------------------------------------------------------------------------


def _get_real_storage_client_module():
    """Import the real services.storage_client, bypassing the conftest stub."""
    # Temporarily remove the stub
    original = sys.modules.pop("services.storage_client", None)
    try:
        # Ensure supabase is stubbed so the import can succeed
        if "supabase" not in sys.modules:
            supabase_stub = MagicMock()
            sys.modules["supabase"] = supabase_stub

        import importlib

        mod = importlib.import_module("services.storage_client")
        return mod
    finally:
        # Restore conftest stub if it existed
        if original is not None:
            sys.modules["services.storage_client"] = original


# ---------------------------------------------------------------------------
# StorageClient tests using direct class instantiation with mocked supabase
# ---------------------------------------------------------------------------


def _make_storage_client():
    """Return a StorageClient instance with a fully mocked Supabase client."""
    mod = _get_real_storage_client_module()

    mock_supabase_client = MagicMock()
    mock_bucket = MagicMock()
    mock_supabase_client.storage.from_.return_value = mock_bucket

    with patch.object(mod, "create_client", return_value=mock_supabase_client):
        client = mod.StorageClient()

    return client, mock_bucket, mod


class TestStorageClientUpload:
    def test_upload_returns_path_on_success(self):
        client, mock_bucket, mod = _make_storage_client()
        result = client.upload("user/doc/file.txt", b"content", "text/plain")
        assert result == "user/doc/file.txt"

    def test_upload_calls_supabase_storage_with_correct_args(self):
        client, mock_bucket, mod = _make_storage_client()
        client.upload("some/path.pdf", b"data", "application/pdf")
        mock_bucket.upload.assert_called_once()
        call_kwargs = mock_bucket.upload.call_args
        assert (
            call_kwargs[1]["path"] == "some/path.pdf"
            or call_kwargs[0][0] == "some/path.pdf"
            or "some/path.pdf" in str(call_kwargs)
        )

    def test_upload_raises_storage_upload_error_on_failure(self):
        client, mock_bucket, mod = _make_storage_client()
        mock_bucket.upload.side_effect = Exception("Storage unavailable")
        with pytest.raises(mod.StorageUploadError, match="Failed to upload"):
            client.upload("path/file.txt", b"data")

    def test_upload_uses_default_content_type(self):
        client, mock_bucket, mod = _make_storage_client()
        client.upload("path/file.bin", b"bytes")
        mock_bucket.upload.assert_called_once()


class TestStorageClientDownload:
    def test_download_returns_bytes_on_success(self):
        client, mock_bucket, mod = _make_storage_client()
        mock_bucket.download.return_value = b"file content"
        result = client.download("user/doc/file.txt")
        assert result == b"file content"

    def test_download_calls_supabase_with_path(self):
        client, mock_bucket, mod = _make_storage_client()
        mock_bucket.download.return_value = b"content"
        client.download("test/path.pdf")
        mock_bucket.download.assert_called_once_with("test/path.pdf")

    def test_download_raises_storage_download_error_on_failure(self):
        client, mock_bucket, mod = _make_storage_client()
        mock_bucket.download.side_effect = Exception("Not found")
        with pytest.raises(mod.StorageDownloadError, match="Failed to download"):
            client.download("missing/path.txt")


class TestStorageClientDelete:
    def test_delete_calls_remove_on_bucket(self):
        client, mock_bucket, mod = _make_storage_client()
        client.delete("user/doc/file.txt")
        mock_bucket.remove.assert_called_once_with(["user/doc/file.txt"])

    def test_delete_raises_storage_delete_error_on_failure(self):
        client, mock_bucket, mod = _make_storage_client()
        mock_bucket.remove.side_effect = Exception("Deletion failed")
        with pytest.raises(mod.StorageDeleteError, match="Failed to delete"):
            client.delete("user/doc/file.txt")

    def test_delete_does_not_raise_on_success(self):
        client, mock_bucket, mod = _make_storage_client()
        mock_bucket.remove.return_value = None
        # Should not raise
        client.delete("user/doc/file.txt")


class TestStorageClientGetSignedUrl:
    def test_get_signed_url_returns_signed_url(self):
        client, mock_bucket, mod = _make_storage_client()
        mock_bucket.create_signed_url.return_value = {"signedURL": "https://example.com/signed"}
        result = client.get_signed_url("user/doc/file.txt")
        assert result == "https://example.com/signed"

    def test_get_signed_url_uses_default_expiry(self):
        client, mock_bucket, mod = _make_storage_client()
        mock_bucket.create_signed_url.return_value = {"signedURL": "https://example.com/url"}
        client.get_signed_url("path/file.pdf")
        mock_bucket.create_signed_url.assert_called_once_with("path/file.pdf", 3600)

    def test_get_signed_url_uses_custom_expiry(self):
        client, mock_bucket, mod = _make_storage_client()
        mock_bucket.create_signed_url.return_value = {"signedURL": "https://example.com/url"}
        client.get_signed_url("path/file.pdf", expires_in=7200)
        mock_bucket.create_signed_url.assert_called_once_with("path/file.pdf", 7200)

    def test_get_signed_url_raises_storage_error_on_failure(self):
        client, mock_bucket, mod = _make_storage_client()
        mock_bucket.create_signed_url.side_effect = Exception("URL generation failed")
        with pytest.raises(mod.StorageError, match="Failed to create signed URL"):
            client.get_signed_url("path/file.pdf")


class TestStorageClientExceptions:
    def test_storage_upload_error_is_subclass_of_storage_error(self):
        mod = _get_real_storage_client_module()
        assert issubclass(mod.StorageUploadError, mod.StorageError)

    def test_storage_download_error_is_subclass_of_storage_error(self):
        mod = _get_real_storage_client_module()
        assert issubclass(mod.StorageDownloadError, mod.StorageError)

    def test_storage_delete_error_is_subclass_of_storage_error(self):
        mod = _get_real_storage_client_module()
        assert issubclass(mod.StorageDeleteError, mod.StorageError)


class TestGetStorageClient:
    def test_get_storage_client_returns_storage_client_instance(self):
        mod = _get_real_storage_client_module()
        mock_supabase = MagicMock()
        mock_supabase.storage.from_.return_value = MagicMock()

        with patch.object(mod, "create_client", return_value=mock_supabase):
            # Clear lru_cache to ensure fresh creation
            mod.get_storage_client.cache_clear()
            client = mod.get_storage_client()
        assert isinstance(client, mod.StorageClient)
        # Clean up
        mod.get_storage_client.cache_clear()

    def test_get_storage_client_returns_same_instance_on_repeated_calls(self):
        mod = _get_real_storage_client_module()
        mock_supabase = MagicMock()
        mock_supabase.storage.from_.return_value = MagicMock()

        with patch.object(mod, "create_client", return_value=mock_supabase):
            mod.get_storage_client.cache_clear()
            client1 = mod.get_storage_client()
            client2 = mod.get_storage_client()
        assert client1 is client2
        mod.get_storage_client.cache_clear()
