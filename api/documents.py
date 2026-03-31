"""Document upload and management endpoints."""

import hashlib
from datetime import datetime, timedelta
from typing import List, Optional
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
    Request,
)
from pydantic import BaseModel
from sqlalchemy.orm import Session
import logging

logger = logging.getLogger(__name__)

from api.auth import get_current_user
from api.config import settings
from api.security import sanitize_input, sanitize_filename
from models.database import get_db, SessionLocal
from models.document import Document, FileType, ProcessingStatus, ChunkingStrategy
from models.chunk import Chunk
from models.user import User, SubscriptionTier
from services.analytics import track_document_uploaded
from services.audit_log import get_audit_logger, AuditEventType
from services.storage_client import get_storage_client, StorageUploadError
from services.semantic_cache import get_semantic_cache_manager
from workers.document_processor import process_document_message


def _publish_to_queue_backend(message: dict, document_id: str) -> None:
    """Publish a document processing message to the configured secondary queue.

    Dispatches based on ``settings.queue_backend``:
    - ``sqs``        → AWS SQS (production; free tier)
    - ``qstash``     → Upstash QStash (legacy production path)
    - ``background`` → no-op (BackgroundTasks above is sufficient for dev)

    All failures are swallowed — BackgroundTasks is the primary path.
    """
    backend = getattr(settings, "queue_backend", "background")

    if backend == "sqs":
        try:
            from services.sqs_client import get_sqs_client

            client = get_sqs_client()
            message_id = client.publish_document_processing(message)
            if message_id:
                logger.info(
                    "Document enqueued via SQS: message_id=%s document_id=%s",
                    message_id,
                    document_id,
                )
        except Exception as exc:
            logger.warning("SQS publish skipped (non-fatal): %s", exc)

    elif backend == "qstash":
        try:
            from services.qstash_client import get_qstash_client

            destination_url = f"{settings.supabase_url}/functions/v1/process-document"
            qstash_client = get_qstash_client()
            message_id = qstash_client.publish_document_processing(message, destination_url)
            logger.info(
                "Document enqueued via QStash: message_id=%s document_id=%s",
                message_id,
                document_id,
            )
        except Exception as exc:
            logger.warning("QStash publish skipped (non-fatal): %s", exc)

    # backend == "background" → no-op; BackgroundTasks handles it


def _process_document_background(message: dict) -> None:
    """Background task: process a document directly, bypassing QStash."""
    db = SessionLocal()
    try:
        result = process_document_message(message, db)
        logger.info(
            "Background processing completed: document_id=%s result=%s",
            message.get("document_id"),
            result,
        )
    except Exception as exc:
        logger.error(
            "Background processing failed: document_id=%s error=%s",
            message.get("document_id"),
            exc,
            exc_info=True,
        )
    finally:
        db.close()


# Router for document endpoints
router = APIRouter(prefix="/documents", tags=["documents"])


# Pydantic models
class DocumentUploadResponse(BaseModel):
    """Document upload response."""

    document_id: UUID
    status: ProcessingStatus
    s3_uri: str
    estimated_processing_time: int  # seconds


class DocumentStatusResponse(BaseModel):
    """Document status response."""

    document_id: UUID
    title: str
    file_type: FileType
    file_size: int
    processing_status: ProcessingStatus
    total_chunks: int
    created_at: datetime
    processed_at: Optional[datetime]
    error_message: Optional[str]
    drive_file_id: Optional[str] = None

    class Config:
        from_attributes = True


class DocumentListResponse(BaseModel):
    """Document list response with pagination."""

    documents: List[DocumentStatusResponse]
    total: int
    page: int
    page_size: int


# File type validation
ALLOWED_EXTENSIONS = {
    "pdf": FileType.PDF,
    "png": FileType.IMAGE,
    "jpg": FileType.IMAGE,
    "jpeg": FileType.IMAGE,
    "mp3": FileType.AUDIO,
    "wav": FileType.AUDIO,
    "txt": FileType.TEXT,
    "docx": FileType.DOCX,
}

ALLOWED_CONTENT_TYPES = {
    "application/pdf": FileType.PDF,
    "image/png": FileType.IMAGE,
    "image/jpeg": FileType.IMAGE,
    "audio/mpeg": FileType.AUDIO,
    "audio/wav": FileType.AUDIO,
    "audio/x-wav": FileType.AUDIO,
    "text/plain": FileType.TEXT,
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": FileType.DOCX,
}


def _choose_chunking_strategy(
    file_type: FileType, user_id: Optional[str] = None
) -> ChunkingStrategy:
    """Select chunking strategy for the given file type.

    PDF/IMAGE/AUDIO always use FIXED_SIZE (paragraph boundaries are unreliable).
    TEXT/DOCX participate in the A/B chunking experiment when a user_id is
    supplied; otherwise fall back to SEMANTIC_PARAGRAPH.
    """
    if file_type not in (FileType.TEXT, FileType.DOCX):
        return ChunkingStrategy.FIXED_SIZE

    if user_id is None:
        return ChunkingStrategy.SEMANTIC_PARAGRAPH

    from services.ab_testing import get_experiment_manager, CHUNKING_EXPERIMENT

    manager = get_experiment_manager()
    variant = manager.assign_variant(user_id, CHUNKING_EXPERIMENT)
    manager.track_assignment(user_id, CHUNKING_EXPERIMENT, variant)

    strategy_map = {
        "fixed_size": ChunkingStrategy.FIXED_SIZE,
        "sliding_window": ChunkingStrategy.SLIDING_WINDOW,
        "semantic_paragraph": ChunkingStrategy.SEMANTIC_PARAGRAPH,
    }
    return strategy_map.get(variant, ChunkingStrategy.SEMANTIC_PARAGRAPH)


def get_file_size_limit(tier: SubscriptionTier) -> int:
    """Get file size limit based on subscription tier."""
    if tier == SubscriptionTier.FREE:
        return 50 * 1024 * 1024  # 50MB
    elif tier == SubscriptionTier.PREMIUM:
        return 500 * 1024 * 1024  # 500MB
    else:  # ENTERPRISE
        return 500 * 1024 * 1024  # 500MB


# All registered file types are now supported.
_UNSUPPORTED_FILE_TYPES: set = set()
_UNSUPPORTED_MESSAGES: dict = {}


def validate_file_type(filename: str, content_type: str) -> FileType:
    """
    Validate file type against whitelist.

    Checks both file extension and Content-Type header.  Raises HTTPException
    with a clear message for unsupported-but-recognised types (IMAGE, AUDIO).
    """
    extension = filename.lower().split(".")[-1] if "." in filename else ""

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File type not supported. Allowed types: {', '.join(ALLOWED_EXTENSIONS.keys())}",
        )

    if content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Content-Type not supported: {content_type}",
        )

    extension_file_type = ALLOWED_EXTENSIONS[extension]
    content_type_file_type = ALLOWED_CONTENT_TYPES[content_type]

    if extension_file_type != content_type_file_type:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File extension does not match Content-Type",
        )

    # Reject file types whose processing pipeline is not yet implemented.
    # Doing this here (before storage upload) keeps the error fast and avoids
    # wasting Supabase storage on files that will never be processed.
    if extension_file_type in _UNSUPPORTED_FILE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=_UNSUPPORTED_MESSAGES[extension_file_type],
        )

    return extension_file_type


@router.post("/upload", response_model=DocumentUploadResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentUploadResponse:
    """
    Upload a document for processing.

    Requirements: 1.1, 1.2, 14.1, 14.2, 14.3

    - Validates file type against whitelist (PDF, PNG, JPG, MP3, WAV, TXT, DOCX)
    - Validates file size based on subscription tier (50MB free, 500MB premium)
    - Generates unique documentId and S3 URI
    - Returns 202 response with documentId and estimated processing time
    """
    # FIX: file.filename can be None when the client omits the filename in the
    # multipart form. Guard against AttributeError in validate_file_type.
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file must include a filename.",
        )

    # Validate file type
    file_type = validate_file_type(file.filename, file.content_type)

    # Read file content to get size
    file_content = await file.read()
    file_size = len(file_content)

    # Compute SHA-256 hash and reject exact duplicates for this user
    file_hash = hashlib.sha256(file_content).hexdigest()
    existing = (
        db.query(Document)
        .filter(
            Document.user_id == current_user.user_id,
            Document.file_hash == file_hash,
            Document.deleted_at.is_(None),
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A file with identical content already exists: '{existing.title}'",
        )

    # Validate file size based on tier
    size_limit = get_file_size_limit(current_user.subscription_tier)
    if file_size > size_limit:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File size ({file_size} bytes) exceeds limit for {current_user.subscription_tier} tier ({size_limit} bytes)",
        )

    # Check storage quota (will be enforced in next subtask)
    if current_user.storage_used + file_size > current_user.storage_limit:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Upload would exceed storage quota. Used: {current_user.storage_used}, Limit: {current_user.storage_limit}, File: {file_size}",
        )

    # Generate document ID
    document_id = uuid4()

    # Sanitize inputs before building the storage path
    document_title = sanitize_input(title or file.filename, max_length=255)
    sanitized_filename = sanitize_filename(file.filename)

    # Build Supabase Storage path: {userId}/{documentId}/{filename}
    storage_path = f"{current_user.user_id}/{document_id}/{sanitized_filename}"
    storage_uri = f"supabase://{settings.supabase_storage_bucket}/{storage_path}"

    # Upload to Supabase Storage (private bucket, server-managed encryption)
    try:
        storage_client = get_storage_client()
        storage_client.upload(storage_path, file_content, file.content_type)
    except StorageUploadError as e:
        logger.error("Failed to upload file to storage: %s", e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to upload file to storage",
        )

    document = Document(
        document_id=document_id,
        user_id=current_user.user_id,
        title=document_title,
        file_type=file_type,
        s3_uri=storage_uri,
        file_size=file_size,
        file_hash=file_hash,
        processing_status=ProcessingStatus.PENDING,
        chunking_strategy=_choose_chunking_strategy(file_type, str(current_user.clerk_user_id)),
        created_at=datetime.utcnow(),
    )

    db.add(document)

    # Increment user's storage used
    current_user.storage_used += file_size

    db.commit()
    db.refresh(document)

    # Invalidate this user's RAG semantic cache.  Any cached answers may be
    # stale now that new content is being added — better to recompute fresh
    # responses than serve answers that ignore the new document.
    try:
        cache_manager = get_semantic_cache_manager()
        invalidated = cache_manager.invalidate_user_cache(current_user.user_id)
        if invalidated:
            logger.info(
                "Invalidated %d semantic cache entries for user %s after upload",
                invalidated,
                current_user.user_id,
            )
    except Exception as exc:
        # Cache invalidation is best-effort; never block an upload for it.
        logger.warning("Semantic cache invalidation failed (non-fatal): %s", exc)

    # Trigger processing via FastAPI BackgroundTasks (works in local dev and production)
    processing_id = uuid4()
    message_body = {
        "document_id": str(document.document_id),
        "user_id": str(current_user.user_id),
        "storage_path": storage_path,
        "file_type": file_type.value,
        "processing_id": str(processing_id),
    }
    background_tasks.add_task(_process_document_background, message_body)
    logger.info(
        "Document queued for background processing: document_id=%s",
        document.document_id,
    )

    # Secondary queue backend (non-fatal; BackgroundTasks above is the primary path)
    try:
        _publish_to_queue_backend(message_body, str(document.document_id))
    except Exception as exc:
        logger.warning("Secondary queue publish failed (non-fatal): %s", exc)

    # Estimate processing time based on file size
    # Rough estimate: 30-120 seconds depending on file size
    estimated_time = min(120, max(30, file_size // (1024 * 1024) * 10))

    # Log document upload
    audit_logger = get_audit_logger()
    ip_address = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("user-agent")

    audit_logger.log_document_operation(
        event_type=AuditEventType.DOCUMENT_UPLOAD,
        user_id=current_user.user_id,
        document_id=document.document_id,
        ip_address=ip_address,
        user_agent=user_agent,
        file_name=file.filename,
        file_size=file_size,
    )

    track_document_uploaded(
        user_id=str(current_user.user_id),
        document_id=str(document.document_id),
        file_type=file_type.value,
        file_size=file_size,
    )

    return DocumentUploadResponse(
        document_id=document.document_id,
        status=document.processing_status,
        s3_uri=document.s3_uri,
        estimated_processing_time=estimated_time,
    )


@router.get("/{document_id}/status", response_model=DocumentStatusResponse)
async def get_document_status(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentStatusResponse:
    """
    Get document processing status.

    Requirements: 1.9

    - Returns current processing status (PENDING, PROCESSING, COMPLETED, FAILED)
    - Filters by authenticated user's userId
    """
    document = (
        db.query(Document)
        .filter(Document.document_id == document_id, Document.user_id == current_user.user_id)
        .first()
    )

    if not document:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    return DocumentStatusResponse.model_validate(document)


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    page: int = 1,
    page_size: int = 20,
    search: Optional[str] = Query(None, max_length=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentListResponse:
    """
    List all documents for the authenticated user.

    Requirements: 1.10, 12.6

    - Returns all documents belonging to authenticated user
    - Supports pagination
    - Supports optional title search via `search` query parameter
    - Filters by userId for data isolation
    - Excludes soft-deleted documents
    """
    # Validate pagination parameters
    if page < 1:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Page must be >= 1")

    if page_size < 1 or page_size > 100:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Page size must be between 1 and 100"
        )

    # Base query scoped to the authenticated user, excluding soft-deleted records
    base_query = db.query(Document).filter(
        Document.user_id == current_user.user_id,
        Document.deleted_at.is_(None),
    )

    # Apply optional title search before counting and paginating
    if search:
        base_query = base_query.filter(Document.title.ilike(f"%{search}%"))

    # Get total count (after search filter)
    total = base_query.count()

    # Get paginated documents
    offset = (page - 1) * page_size
    documents = (
        base_query.order_by(Document.created_at.desc()).offset(offset).limit(page_size).all()
    )

    return DocumentListResponse(
        documents=[DocumentStatusResponse.model_validate(doc) for doc in documents],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/{document_id}/reprocess", status_code=status.HTTP_202_ACCEPTED)
async def reprocess_document(
    document_id: UUID,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """
    Re-trigger processing for a PENDING or FAILED document.

    Useful when the initial QStash delivery failed (e.g. in local dev) or when
    processing errored and you want to retry without re-uploading the file.
    """
    document = (
        db.query(Document)
        .filter(
            Document.document_id == document_id,
            Document.user_id == current_user.user_id,
            Document.deleted_at.is_(None),
        )
        .first()
    )

    if not document:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    if document.processing_status == ProcessingStatus.COMPLETED:
        return {"message": "Document is already processed", "document_id": str(document_id)}

    # Reset retry count so the processor gives it a fresh start
    document.retry_count = 0
    document.processing_status = ProcessingStatus.PENDING
    document.error_message = None
    db.commit()

    # Extract the storage path from the stored s3_uri
    # Format: supabase://{bucket}/{userId}/{documentId}/{filename}
    storage_path = document.s3_uri.split("/", 3)[-1] if document.s3_uri else ""

    message_body = {
        "document_id": str(document.document_id),
        "user_id": str(current_user.user_id),
        "storage_path": storage_path,
        "file_type": document.file_type.value,
        "processing_id": str(uuid4()),
    }
    background_tasks.add_task(_process_document_background, message_body)
    logger.info("Reprocessing triggered for document_id=%s", document_id)

    return {"message": "Processing re-triggered", "document_id": str(document_id)}


class DocumentDeletionResponse(BaseModel):
    """Document deletion response."""

    message: str
    document_id: UUID
    deleted_at: datetime
    permanent_delete_at: datetime
    recovery_period_days: int


class DocumentRecoveryResponse(BaseModel):
    """Document recovery response."""

    message: str
    document_id: UUID
    title: str
    chunks_restored: int


class ChunkItem(BaseModel):
    chunk_id: str
    content: str
    chunk_index: int


class DocumentChunksResponse(BaseModel):
    document_id: str
    document_title: str
    chunks: List[ChunkItem]


@router.delete("/{document_id}", response_model=DocumentDeletionResponse)
async def delete_document(
    request: Request,
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentDeletionResponse:
    """
    Soft delete a document with 30-day recovery period.

    Requirements: 20.7, 20.8, 13.7

    - Soft deletes the document
    - Decrements user's storageUsed
    - Allows recovery within 30 days
    - After 30 days, document will be permanently deleted
    """
    # Get document
    document = (
        db.query(Document)
        .filter(
            Document.document_id == document_id,
            Document.user_id == current_user.user_id,
            Document.deleted_at.is_(None),
        )
        .first()
    )

    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found or already deleted"
        )

    # Set deletion timestamps
    deleted_at = datetime.utcnow()
    permanent_delete_at = deleted_at + timedelta(days=30)

    # Soft delete document
    document.deleted_at = deleted_at
    document.permanent_delete_at = permanent_delete_at

    # Decrement user's storage used
    current_user.storage_used -= document.file_size

    # Ensure storage_used doesn't go negative
    if current_user.storage_used < 0:
        current_user.storage_used = 0

    db.commit()

    # Log document deletion
    audit_logger = get_audit_logger()
    ip_address = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("user-agent")

    audit_logger.log_document_operation(
        event_type=AuditEventType.DOCUMENT_DELETE,
        user_id=current_user.user_id,
        document_id=document.document_id,
        ip_address=ip_address,
        user_agent=user_agent,
        file_name=document.title,
        file_size=document.file_size,
    )

    return DocumentDeletionResponse(
        message="Document marked for deletion. You have 30 days to recover it.",
        document_id=document.document_id,
        deleted_at=deleted_at,
        permanent_delete_at=permanent_delete_at,
        recovery_period_days=30,
    )


@router.post("/{document_id}/recover", response_model=DocumentRecoveryResponse)
async def recover_document(
    request: Request,
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentRecoveryResponse:
    """
    Recover a soft-deleted document within the 30-day recovery period.

    Requirements: 20.7, 20.8

    - Restores the document
    - Restores all associated chunks
    - Increments user's storageUsed
    """
    # Get soft-deleted document
    document = (
        db.query(Document)
        .filter(
            Document.document_id == document_id,
            Document.user_id == current_user.user_id,
            Document.deleted_at.isnot(None),
        )
        .first()
    )

    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found or not deleted"
        )

    # Check if recovery period has expired
    if datetime.utcnow() > document.permanent_delete_at:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Recovery period has expired. Document has been permanently deleted.",
        )

    # Check if recovery would exceed storage quota
    if current_user.storage_used + document.file_size > current_user.storage_limit:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Recovery would exceed storage quota. Used: {current_user.storage_used}, Limit: {current_user.storage_limit}, Document: {document.file_size}",
        )

    # Restore document
    document.deleted_at = None
    document.permanent_delete_at = None

    # Increment user's storage used
    current_user.storage_used += document.file_size

    # Count chunks (they're not soft-deleted separately, just inaccessible via document)
    chunks_count = db.query(Chunk).filter(Chunk.document_id == document.document_id).count()

    db.commit()

    # Log document recovery
    audit_logger = get_audit_logger()
    ip_address = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("user-agent")

    audit_logger.log_document_recovery(
        user_id=current_user.user_id,
        document_id=document.document_id,
        ip_address=ip_address,
        user_agent=user_agent,
    )

    return DocumentRecoveryResponse(
        message="Document successfully recovered",
        document_id=document.document_id,
        title=document.title,
        chunks_restored=chunks_count,
    )


@router.get("/{document_id}/chunks", response_model=DocumentChunksResponse)
async def get_document_chunks(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentChunksResponse:
    """
    Return all text chunks for a document in order, for the document viewer.

    Only returns chunks that belong to the current user (enforced via the
    document's user_id FK — no cross-user data leakage possible).
    """
    doc = (
        db.query(Document)
        .filter(
            Document.document_id == document_id,
            Document.user_id == current_user.user_id,
        )
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    chunks = (
        db.query(Chunk)
        .filter(Chunk.document_id == document_id)
        .order_by(Chunk.chunk_index.asc())
        .all()
    )

    return DocumentChunksResponse(
        document_id=str(doc.document_id),
        document_title=doc.title,
        chunks=[
            ChunkItem(
                chunk_id=str(c.chunk_id),
                content=c.content,
                chunk_index=c.chunk_index,
            )
            for c in chunks
        ],
    )


@router.get("/{document_id}/download-url")
async def get_document_download_url(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """
    Return a short-lived signed URL for private document access (e.g. image preview).

    URL expires in 5 minutes. Only the owning user can request it.
    """
    doc = (
        db.query(Document)
        .filter(
            Document.document_id == document_id,
            Document.user_id == current_user.user_id,
            Document.deleted_at.is_(None),
        )
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    # s3_uri format: supabase://{bucket}/{userId}/{documentId}/{filename}
    storage_path = doc.s3_uri.split("/", 3)[-1]
    try:
        storage_client = get_storage_client()
        signed_url = storage_client.get_signed_url(storage_path, expires_in=300)
    except Exception as exc:
        logger.error("Failed to generate signed URL for document %s: %s", document_id, exc)
        raise HTTPException(status_code=500, detail="Failed to generate download URL")

    return {"signed_url": signed_url, "file_type": doc.file_type.value}
