"""
Supabase Storage client for the AI Study Platform.

Replaces the previous AWS S3 boto3 client with the supabase-py SDK.
All file paths use the format: {userId}/{documentId}/{filename}
"""

import logging
from functools import lru_cache

from api.config import settings
from supabase import Client, create_client

logger = logging.getLogger(__name__)


class StorageClient:
    """Supabase Storage client for upload, download, and delete operations."""

    def __init__(self):
        self._client: Client = create_client(
            settings.supabase_url,
            settings.supabase_service_role_key,
        )
        self._bucket = settings.supabase_storage_bucket

    def upload(
        self,
        path: str,
        file_content: bytes,
        content_type: str = "application/octet-stream",
    ) -> str:
        """
        Upload a file to Supabase Storage.

        Args:
            path: Storage path in format {userId}/{documentId}/{filename}
            file_content: Raw file bytes
            content_type: MIME type of the file

        Returns:
            The storage path (used as the canonical file reference)

        Raises:
            StorageUploadError: If the upload fails
        """
        from services.circuit_breaker import CircuitOpenError, get_storage_breaker

        breaker = get_storage_breaker()
        try:
            breaker.call(
                self._client.storage.from_(self._bucket).upload,
                path=path,
                file=file_content,
                file_options={"content-type": content_type, "upsert": "false"},
            )
            return path
        except CircuitOpenError as e:
            raise StorageUploadError(
                f"Supabase Storage is temporarily unavailable (circuit open). "
                f"Retry after {e.retry_after:.0f}s."
            ) from e
        except Exception as e:
            raise StorageUploadError(f"Failed to upload file to Supabase Storage: {e}") from e

    def download(self, path: str) -> bytes:
        """
        Download a file from Supabase Storage.

        Args:
            path: Storage path in format {userId}/{documentId}/{filename}

        Returns:
            File content as bytes

        Raises:
            StorageDownloadError: If the download fails
        """
        try:
            return self._client.storage.from_(self._bucket).download(path)
        except Exception as e:
            raise StorageDownloadError(f"Failed to download file from Supabase Storage: {e}") from e

    def delete(self, path: str) -> None:
        """
        Delete a file from Supabase Storage.

        Args:
            path: Storage path in format {userId}/{documentId}/{filename}

        Raises:
            StorageDeleteError: If the deletion fails
        """
        try:
            self._client.storage.from_(self._bucket).remove([path])
        except Exception as e:
            raise StorageDeleteError(f"Failed to delete file from Supabase Storage: {e}") from e

    def get_signed_url(self, path: str, expires_in: int = 3600) -> str:
        """
        Generate a signed URL for temporary private access.

        Args:
            path: Storage path in format {userId}/{documentId}/{filename}
            expires_in: URL expiry in seconds (default 1 hour)

        Returns:
            Signed URL string
        """
        try:
            response = self._client.storage.from_(self._bucket).create_signed_url(path, expires_in)
            return response["signedURL"]
        except Exception as e:
            raise StorageError(f"Failed to create signed URL: {e}") from e


class StorageError(Exception):
    """Base storage error."""


class StorageUploadError(StorageError):
    """Raised when a file upload fails."""


class StorageDownloadError(StorageError):
    """Raised when a file download fails."""


class StorageDeleteError(StorageError):
    """Raised when a file deletion fails."""


@lru_cache
def get_storage_client() -> StorageClient:
    """Get singleton instance of StorageClient."""
    return StorageClient()
