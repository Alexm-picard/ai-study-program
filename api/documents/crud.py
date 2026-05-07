"""Document CRUD endpoints."""

import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from sqlalchemy import case, literal, tuple_
from sqlalchemy import update as sa_update
from sqlalchemy.orm import Session

from api.pagination import decode_cursor, encode_cursor

from api.auth import get_current_user
from api.documents.schemas import (
    ChunkItem,
    DocumentChunksResponse,
    DocumentDeletionResponse,
    DocumentListResponse,
    DocumentRecoveryResponse,
    DownloadUrlResponse,
    ReprocessAckResponse,
    DocumentStatusResponse,
)
from api.documents.upload import _process_document_background
from models.chunk import Chunk
from models.database import get_db
from models.document import Document, ProcessingStatus
from models.user import User
from services.audit_log import AuditEventType, get_audit_logger
from services.storage_client import StorageError, get_storage_client

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/{document_id}/status", response_model=DocumentStatusResponse)
async def get_document_status(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentStatusResponse:
    document = (
        db.query(Document)
        .filter(Document.document_id == document_id, Document.user_id == current_user.user_id)
        .first()
    )
    if not document:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return DocumentStatusResponse.model_validate(document)


@router.get("/", response_model=DocumentListResponse)
async def list_documents(
    page: int = 1,
    page_size: int = 20,
    cursor: str | None = Query(None, description="Opaque keyset cursor from a previous response"),
    search: str | None = Query(None, max_length=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentListResponse:
    """List a user's documents.

    Supports two pagination modes:

    * **Keyset** (preferred): client supplies ``?cursor=...`` from the
      previous response. O(log n) per page — scales to arbitrary history.
    * **Offset** (legacy): client supplies ``?page=N&page_size=K``. Kept
      for existing frontend callers. Degrades at large offsets.

    When both are supplied, ``cursor`` wins and ``page`` is ignored.
    """
    if page < 1:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Page must be >= 1")
    if page_size < 1 or page_size > 100:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Page size must be between 1 and 100"
        )

    base_query = db.query(Document).filter(
        Document.user_id == current_user.user_id, Document.deleted_at.is_(None)
    )
    if search:
        base_query = base_query.filter(Document.title.ilike(f"%{search}%"))

    decoded = decode_cursor(cursor) if cursor else None

    # COUNT is only meaningful on the first page in keyset mode — clients
    # driving an infinite-scroll UI don't need it after the first request.
    # For offset-mode callers we always return it to preserve prior shape.
    if decoded is None:
        total = base_query.count()
    else:
        total = 0

    ordered = base_query.order_by(Document.created_at.desc(), Document.document_id.desc())

    if decoded is not None:
        cursor_ts, cursor_id = decoded
        # Strict < on the composite key guarantees stability when many docs
        # share the same created_at timestamp.
        ordered = ordered.filter(
            tuple_(Document.created_at, Document.document_id) < (cursor_ts, cursor_id)
        )
        documents = ordered.limit(page_size + 1).all()
    else:
        documents = ordered.offset((page - 1) * page_size).limit(page_size + 1).all()

    # We fetched one extra row to detect "more available"; if present, pop
    # it and encode the (timestamp, id) of the last *returned* row as the
    # next cursor.
    next_cursor: str | None = None
    if len(documents) > page_size:
        documents = documents[:page_size]
    if documents:
        last = documents[-1]
        # Only advertise a next_cursor when we actually know there's more
        # data. In offset mode we use the simple total-count check; in
        # keyset mode we advertise whenever the page was full.
        if decoded is not None:
            # Full page in keyset mode => there's likely more to fetch.
            if len(documents) == page_size:
                next_cursor = encode_cursor(last.created_at, last.document_id)
        elif total > page * page_size:
            next_cursor = encode_cursor(last.created_at, last.document_id)

    return DocumentListResponse(
        documents=[DocumentStatusResponse.model_validate(doc) for doc in documents],
        total=total,
        page=page,
        page_size=page_size,
        next_cursor=next_cursor,
    )


@router.post(
    "/{document_id}/reprocess",
    response_model=ReprocessAckResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def reprocess_document(
    document_id: UUID,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReprocessAckResponse:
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
        return ReprocessAckResponse(
            message="Document is already processed",
            document_id=str(document_id),
        )

    document.retry_count = 0
    document.processing_status = ProcessingStatus.PENDING
    document.error_message = None
    db.commit()

    storage_path = document.storage_uri.split("/", 3)[-1] if document.storage_uri else ""
    message_body = {
        "document_id": str(document.document_id),
        "user_id": str(current_user.user_id),
        "storage_path": storage_path,
        "file_type": document.file_type.value,
        "processing_id": str(uuid4()),
    }
    background_tasks.add_task(_process_document_background, message_body)
    logger.info("Reprocessing triggered for document_id=%s", document_id)
    return ReprocessAckResponse(
        message="Processing re-triggered",
        document_id=str(document_id),
    )


@router.delete("/{document_id}", response_model=DocumentDeletionResponse)
async def delete_document(
    request: Request,
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentDeletionResponse:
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

    deleted_at = datetime.now(timezone.utc)
    permanent_delete_at = deleted_at + timedelta(days=30)
    document.deleted_at = deleted_at
    document.permanent_delete_at = permanent_delete_at
    db.execute(
        sa_update(User)
        .where(User.user_id == current_user.user_id)
        .values(
            storage_used=case(
                (User.storage_used > document.file_size, User.storage_used - document.file_size),
                else_=literal(0),
            )
        )
        .execution_options(synchronize_session="fetch")
    )
    db.commit()

    audit_logger = get_audit_logger()
    audit_logger.log_document_operation(
        event_type=AuditEventType.DOCUMENT_DELETE,
        user_id=current_user.user_id,
        document_id=document.document_id,
        ip_address=request.client.host if request.client else "unknown",
        user_agent=request.headers.get("user-agent"),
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
    permanent_delete_at = document.permanent_delete_at
    if permanent_delete_at is not None and permanent_delete_at.tzinfo is None:
        permanent_delete_at = permanent_delete_at.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) > permanent_delete_at:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Recovery period has expired.")

    document.deleted_at = None
    document.permanent_delete_at = None
    result = db.execute(
        sa_update(User)
        .where(
            User.user_id == current_user.user_id,
            User.storage_used + document.file_size <= User.storage_limit,
        )
        .values(storage_used=User.storage_used + document.file_size)
        .execution_options(synchronize_session="fetch")
    )
    if result.rowcount == 0:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Recovery would exceed storage quota.",
        )
    chunks_count = db.query(Chunk).filter(Chunk.document_id == document.document_id).count()
    db.commit()

    get_audit_logger().log_document_recovery(
        user_id=current_user.user_id,
        document_id=document.document_id,
        ip_address=request.client.host if request.client else "unknown",
        user_agent=request.headers.get("user-agent"),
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
    doc = (
        db.query(Document)
        .filter(Document.document_id == document_id, Document.user_id == current_user.user_id)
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
            ChunkItem(chunk_id=str(c.chunk_id), content=c.content, chunk_index=c.chunk_index)
            for c in chunks
        ],
    )


@router.get("/{document_id}/download-url", response_model=DownloadUrlResponse)
async def get_document_download_url(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DownloadUrlResponse:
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
    storage_path = doc.storage_uri.split("/", 3)[-1]
    try:
        signed_url = get_storage_client().get_signed_url(storage_path, expires_in=300)
    except StorageError as exc:
        # get_signed_url wraps Supabase/boto errors in StorageError; any
        # other exception would be a programmer bug worth surfacing.
        logger.error("Failed to generate signed URL for document %s: %s", document_id, exc)
        raise HTTPException(status_code=500, detail="Failed to generate download URL")
    return DownloadUrlResponse(signed_url=signed_url, file_type=doc.file_type.value)
