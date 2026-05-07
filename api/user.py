"""User data management endpoints."""

import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

from api.auth import get_current_user
from models.chunk import Chunk
from models.database import get_db
from models.document import Document
from models.flashcard import Flashcard
from models.study_session import StudySession
from models.user import User
from services.audit_log import AuditEventType, get_audit_logger

# Router for user endpoints
router = APIRouter(prefix="/user", tags=["user"])


# Pydantic models
class ChunkExport(BaseModel):
    """Chunk data for export."""

    chunk_id: UUID
    document_id: UUID
    content: str
    chunk_index: int
    token_count: int
    metadata: dict | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DocumentExport(BaseModel):
    """Document data for export."""

    document_id: UUID
    title: str
    file_type: str
    file_size: int
    processing_status: str
    total_chunks: int
    created_at: datetime
    processed_at: datetime | None
    chunks: list[ChunkExport]

    model_config = ConfigDict(from_attributes=True)


class FlashcardExport(BaseModel):
    """Flashcard data for export."""

    card_id: str
    question: str
    answer: str
    source_chunk_id: str | None
    easiness_factor: float
    interval: int
    repetitions: int
    next_review_time: datetime
    created_at: datetime
    last_reviewed_at: datetime | None


class StudySessionExport(BaseModel):
    """Study session data for export."""

    session_id: UUID
    start_time: datetime
    end_time: datetime | None
    questions_asked: int
    flashcards_reviewed: int
    average_confidence: float
    topics_discussed: list[str] | None

    model_config = ConfigDict(from_attributes=True)


class UserDataExport(BaseModel):
    """Complete user data export."""

    user_id: UUID
    email: str
    subscription_tier: str
    storage_used: int
    storage_limit: int
    created_at: datetime
    documents: list[DocumentExport]
    flashcards: list[FlashcardExport]
    study_sessions: list[StudySessionExport]
    export_date: datetime


@router.get("/export", response_model=UserDataExport)
async def export_user_data(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserDataExport:
    """
    Export all user data in JSON format.

    Requirements: 20.1

    Exports:
    - All documents with their chunks
    - All flashcards
    - Study session history

    This endpoint supports GDPR right to data portability.
    """
    # Get all documents with chunks (excluding soft-deleted)
    documents = (
        db.query(Document)
        .filter(
            Document.user_id == current_user.user_id,
            Document.deleted_at.is_(None),  # Exclude soft-deleted documents
        )
        .all()
    )

    documents_export = []
    for doc in documents:
        # Get chunks for this document
        chunks = (
            db.query(Chunk)
            .filter(Chunk.document_id == doc.document_id, Chunk.user_id == current_user.user_id)
            .order_by(Chunk.chunk_index)
            .all()
        )

        chunks_export = [
            ChunkExport(
                chunk_id=chunk.chunk_id,
                document_id=chunk.document_id,
                content=chunk.content,
                chunk_index=chunk.chunk_index,
                token_count=chunk.token_count,
                metadata=chunk.chunk_metadata,
                created_at=chunk.created_at,
            )
            for chunk in chunks
        ]

        documents_export.append(
            DocumentExport(
                document_id=doc.document_id,
                title=doc.title,
                file_type=doc.file_type.value,
                file_size=doc.file_size,
                processing_status=doc.processing_status.value,
                total_chunks=doc.total_chunks,
                created_at=doc.created_at,
                processed_at=doc.processed_at,
                chunks=chunks_export,
            )
        )

    # Get all flashcards from Postgres (migrated from DynamoDB in Phase 3)
    # Flashcard.user_id stores the clerk_user_id string for lookup
    flashcards_export = []
    try:
        clerk_id = current_user.clerk_user_id or str(current_user.user_id)
        flashcard_rows = db.query(Flashcard).filter(Flashcard.user_id == clerk_id).all()

        for fc in flashcard_rows:
            flashcards_export.append(
                FlashcardExport(
                    card_id=fc.card_id,
                    question=fc.question,
                    answer=fc.answer,
                    source_chunk_id=fc.source_chunk_id,
                    easiness_factor=fc.easiness_factor,
                    interval=fc.interval,
                    repetitions=fc.repetitions,
                    next_review_time=fc.next_review_time,
                    created_at=fc.created_at,
                    last_reviewed_at=fc.last_reviewed_at,
                )
            )
    except SQLAlchemyError as e:
        # Roll back any aborted transaction state. Narrow to SQLAlchemyError
        # so non-DB issues (programmer bugs, model-renames) propagate.
        logger.error("DB error exporting flashcards: %s", e)
        db.rollback()

    # Get all study sessions
    study_sessions = (
        db.query(StudySession)
        .filter(StudySession.user_id == current_user.user_id)
        .order_by(StudySession.start_time.desc())
        .all()
    )

    study_sessions_export = [
        StudySessionExport(
            session_id=session.session_id,
            start_time=session.start_time,
            end_time=session.end_time,
            questions_asked=session.questions_asked,
            flashcards_reviewed=session.flashcards_reviewed,
            average_confidence=session.average_confidence,
            topics_discussed=session.topics_discussed,
        )
        for session in study_sessions
    ]

    # Log data export
    audit_logger = get_audit_logger()
    ip_address = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("user-agent")

    audit_logger.log_data_export(
        user_id=current_user.user_id,
        ip_address=ip_address,
        user_agent=user_agent,
        documents_count=len(documents_export),
        flashcards_count=len(flashcards_export),
        sessions_count=len(study_sessions_export),
    )

    return UserDataExport(
        user_id=current_user.user_id,
        email=current_user.email,
        subscription_tier=current_user.subscription_tier.value,
        storage_used=current_user.storage_used,
        storage_limit=current_user.storage_limit,
        created_at=current_user.created_at,
        documents=documents_export,
        flashcards=flashcards_export,
        study_sessions=study_sessions_export,
        export_date=datetime.now(timezone.utc),
    )


class AccountDeletionResponse(BaseModel):
    """Account deletion response."""

    message: str
    deleted_at: datetime
    permanent_delete_at: datetime
    recovery_period_days: int


@router.delete("/account", response_model=AccountDeletionResponse)
async def delete_account(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AccountDeletionResponse:
    """
    Delete user account with 30-day recovery period.

    Requirements: 20.2, 20.3, 12.7

    Soft deletes:
    - User account
    - All documents
    - All chunks
    - All study sessions

    Data is recoverable for 30 days, after which it will be permanently deleted.
    This endpoint supports GDPR right to be forgotten.
    """
    # Check if already deleted
    if current_user.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Account is already marked for deletion"
        )

    # Set deletion timestamps
    deleted_at = datetime.now(timezone.utc)
    permanent_delete_at = deleted_at + timedelta(days=30)

    # Soft delete user account
    current_user.deleted_at = deleted_at
    current_user.permanent_delete_at = permanent_delete_at

    # Soft delete all documents
    documents = (
        db.query(Document)
        .filter(Document.user_id == current_user.user_id, Document.deleted_at.is_(None))
        .all()
    )

    for doc in documents:
        doc.deleted_at = deleted_at
        doc.permanent_delete_at = permanent_delete_at

    # Note: Chunks and study sessions will be cascade deleted when user is permanently deleted
    # For now, they remain in the database but are inaccessible due to user soft delete

    db.commit()

    # Log account deletion
    audit_logger = get_audit_logger()
    ip_address = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("user-agent")

    audit_logger.log_account_deletion(
        user_id=current_user.user_id, ip_address=ip_address, user_agent=user_agent, soft_delete=True
    )

    return AccountDeletionResponse(
        message="Account marked for deletion. You have 30 days to recover your account.",
        deleted_at=deleted_at,
        permanent_delete_at=permanent_delete_at,
        recovery_period_days=30,
    )


@router.post("/account/recover", response_model=dict)
async def recover_account(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """
    Recover a soft-deleted account within the 30-day recovery period.

    Requirements: 20.2, 20.3

    Restores:
    - User account
    - All documents
    - All chunks (via document relationship)
    """
    # Check if account is deleted
    if current_user.deleted_at is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Account is not marked for deletion"
        )

    # Check if recovery period has expired
    permanent_delete_at = current_user.permanent_delete_at
    if permanent_delete_at is not None and permanent_delete_at.tzinfo is None:
        permanent_delete_at = permanent_delete_at.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) > permanent_delete_at:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Recovery period has expired. Account data has been permanently deleted.",
        )

    # Restore user account
    current_user.deleted_at = None
    current_user.permanent_delete_at = None

    # Restore all documents
    documents = (
        db.query(Document)
        .filter(Document.user_id == current_user.user_id, Document.deleted_at.isnot(None))
        .all()
    )

    for doc in documents:
        doc.deleted_at = None
        doc.permanent_delete_at = None

    db.commit()

    # Log account recovery
    audit_logger = get_audit_logger()
    ip_address = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("user-agent")

    audit_logger.log_event(
        event_type=AuditEventType.ACCOUNT_DELETE,  # Reuse event type with recovery flag
        user_id=current_user.user_id,
        ip_address=ip_address,
        user_agent=user_agent,
        event_data={"action": "recover"},
        success=True,
    )

    return {"message": "Account successfully recovered", "documents_restored": len(documents)}
