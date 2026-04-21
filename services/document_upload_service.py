"""
Document upload validation and orchestration service.

Extracts business logic from the upload route handler into a testable,
reusable service layer.  The API handler becomes a thin adapter that
delegates to this service.
"""

import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from sqlalchemy import update as sa_update
from sqlalchemy.orm import Session

from api.config import settings
from api.security import sanitize_filename, sanitize_input
from models.document import ChunkingStrategy, Document, FileType, ProcessingStatus
from models.user import SubscriptionTier, User
from services.storage_client import StorageUploadError, get_storage_client

logger = logging.getLogger(__name__)


# ------------------------------------------------------------------ #
# Value objects
# ------------------------------------------------------------------ #


@dataclass(frozen=True)
class UploadValidationResult:
    """Result of pre-upload validation checks."""

    file_type: FileType
    file_hash: str
    file_size: int
    sanitized_title: str
    sanitized_filename: str


@dataclass(frozen=True)
class UploadResult:
    """Result of a successful document upload + DB persist."""

    document: Document
    storage_path: str
    processing_message: dict
    estimated_processing_time: int


# ------------------------------------------------------------------ #
# Constants
# ------------------------------------------------------------------ #

FILE_SIZE_LIMITS: dict[SubscriptionTier, int] = {
    SubscriptionTier.FREE: 50 * 1024 * 1024,  # 50 MB
    SubscriptionTier.PREMIUM: 500 * 1024 * 1024,  # 500 MB
    SubscriptionTier.ENTERPRISE: 500 * 1024 * 1024,  # 500 MB
}


# ------------------------------------------------------------------ #
# Exceptions (raise these — the router maps them to HTTP codes)
# ------------------------------------------------------------------ #


class UploadValidationError(Exception):
    """Raised when an upload fails a validation rule."""

    def __init__(self, detail: str, status_code: int = 400):
        self.detail = detail
        self.status_code = status_code
        super().__init__(detail)


class DuplicateFileError(UploadValidationError):
    """Raised when a user uploads a file they already have."""

    def __init__(self, existing_title: str):
        super().__init__(
            detail=f"A file with identical content already exists: '{existing_title}'",
            status_code=409,
        )


class StorageQuotaExceededError(UploadValidationError):
    """Raised when an upload would exceed the user's storage quota."""

    def __init__(self, used: int, limit: int, file_size: int):
        super().__init__(
            detail=(
                f"Upload would exceed storage quota. "
                f"Used: {used}, Limit: {limit}, File: {file_size}"
            ),
            status_code=413,
        )


# ------------------------------------------------------------------ #
# Service
# ------------------------------------------------------------------ #


class DocumentUploadService:
    """Validates, stores, and persists new document uploads."""

    def validate_upload(
        self,
        file_content: bytes,
        file_type: FileType,
        filename: str,
        title: Optional[str],
        user: User,
        db: Session,
    ) -> UploadValidationResult:
        """Run all pre-upload validation checks.

        Raises:
            UploadValidationError / DuplicateFileError / StorageQuotaExceededError
        """
        file_size = len(file_content)
        file_hash = hashlib.sha256(file_content).hexdigest()

        # Duplicate check
        existing = (
            db.query(Document)
            .filter(
                Document.user_id == user.user_id,
                Document.file_hash == file_hash,
                Document.deleted_at.is_(None),
            )
            .first()
        )
        if existing:
            raise DuplicateFileError(existing.title)

        # Tier-based size limit
        size_limit = FILE_SIZE_LIMITS.get(
            user.subscription_tier, FILE_SIZE_LIMITS[SubscriptionTier.FREE]
        )
        if file_size > size_limit:
            raise UploadValidationError(
                detail=(
                    f"File size ({file_size} bytes) exceeds limit "
                    f"for {user.subscription_tier} tier ({size_limit} bytes)"
                ),
            )

        # Storage quota
        if user.storage_used + file_size > user.storage_limit:
            raise StorageQuotaExceededError(user.storage_used, user.storage_limit, file_size)

        return UploadValidationResult(
            file_type=file_type,
            file_hash=file_hash,
            file_size=file_size,
            sanitized_title=sanitize_input(title or filename, max_length=255),
            sanitized_filename=sanitize_filename(filename),
        )

    def persist_and_enqueue(
        self,
        validated: UploadValidationResult,
        file_content: bytes,
        content_type: str,
        user: User,
        chunking_strategy: ChunkingStrategy,
        db: Session,
    ) -> UploadResult:
        """Upload to storage, create Document row, and build processing message.

        Raises:
            UploadValidationError on storage failure.
        """
        document_id = uuid4()
        storage_path = f"{user.user_id}/{document_id}/{validated.sanitized_filename}"
        storage_uri = f"supabase://{settings.supabase_storage_bucket}/{storage_path}"

        # Upload to Supabase Storage
        try:
            storage_client = get_storage_client()
            storage_client.upload(storage_path, file_content, content_type)
        except StorageUploadError as e:
            logger.error("Failed to upload file to storage: %s", e)
            raise UploadValidationError(detail="Failed to upload file to storage", status_code=500)

        # Create Document row
        document = Document(
            document_id=document_id,
            user_id=user.user_id,
            title=validated.sanitized_title,
            file_type=validated.file_type,
            storage_uri=storage_uri,
            file_size=validated.file_size,
            file_hash=validated.file_hash,
            processing_status=ProcessingStatus.PENDING,
            chunking_strategy=chunking_strategy,
            created_at=datetime.now(timezone.utc),
        )
        db.add(document)

        # Atomic quota increment — WHERE clause prevents exceeding the limit under concurrency
        result = db.execute(
            sa_update(User)
            .where(
                User.user_id == user.user_id,
                User.storage_used + validated.file_size <= User.storage_limit,
            )
            .values(storage_used=User.storage_used + validated.file_size)
            .execution_options(synchronize_session="fetch")
        )
        if result.rowcount == 0:
            db.rollback()
            raise UploadValidationError(detail="Storage quota exceeded", status_code=413)
        db.commit()
        db.refresh(document)

        # Build processing message
        processing_id = uuid4()
        message = {
            "document_id": str(document.document_id),
            "user_id": str(user.user_id),
            "storage_path": storage_path,
            "file_type": validated.file_type.value,
            "processing_id": str(processing_id),
        }

        estimated_time = min(120, max(30, validated.file_size // (1024 * 1024) * 10))

        return UploadResult(
            document=document,
            storage_path=storage_path,
            processing_message=message,
            estimated_processing_time=estimated_time,
        )


# Singleton
_upload_service: DocumentUploadService | None = None


def get_document_upload_service() -> DocumentUploadService:
    global _upload_service
    if _upload_service is None:
        _upload_service = DocumentUploadService()
    return _upload_service
