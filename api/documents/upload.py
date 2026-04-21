"""Document upload endpoint and related helpers."""

import logging
from typing import Optional

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from api.auth import get_current_user
from api.config import settings
from api.documents.schemas import DocumentUploadResponse
from models.database import SessionLocal, get_db
from models.document import ChunkingStrategy, FileType
from models.user import SubscriptionTier, User
from services.analytics import track_document_uploaded
from services.audit_log import AuditEventType, get_audit_logger
from services.document_upload_service import UploadValidationError, get_document_upload_service
from services.idempotency import get_idempotency_service
from services.semantic_cache import get_semantic_cache_manager
from workers.document_processor import process_document_message

_idem = get_idempotency_service()


def _cached_upload_response(idempotency_key: str, user_id: str) -> JSONResponse | None:
    cached = _idem.get(idempotency_key, user_id)
    if cached:
        return JSONResponse(status_code=cached["status_code"], content=cached["body"])
    return None


def _store_upload_idempotency(idempotency_key: str, user_id: str, body: dict) -> None:
    _idem.store(idempotency_key, user_id, 202, body)


logger = logging.getLogger(__name__)

router = APIRouter()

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


def validate_file_type(filename: str, content_type: str) -> FileType:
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
    ext_ft = ALLOWED_EXTENSIONS[extension]
    ct_ft = ALLOWED_CONTENT_TYPES[content_type]
    if ext_ft != ct_ft:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File extension does not match Content-Type",
        )
    return ext_ft


def get_file_size_limit(tier: SubscriptionTier) -> int:
    if tier == SubscriptionTier.FREE:
        return 50 * 1024 * 1024
    return 500 * 1024 * 1024


def _choose_chunking_strategy(
    file_type: FileType, user_id: Optional[str] = None
) -> ChunkingStrategy:
    if file_type not in (FileType.TEXT, FileType.DOCX):
        return ChunkingStrategy.FIXED_SIZE
    if user_id is None:
        return ChunkingStrategy.SEMANTIC_EMBEDDING
    from services.ab_testing import CHUNKING_EXPERIMENT, get_experiment_manager

    manager = get_experiment_manager()
    variant = manager.assign_variant(user_id, CHUNKING_EXPERIMENT)
    manager.track_assignment(user_id, CHUNKING_EXPERIMENT, variant)
    return {
        "fixed_size": ChunkingStrategy.FIXED_SIZE,
        "sliding_window": ChunkingStrategy.SLIDING_WINDOW,
        "semantic_paragraph": ChunkingStrategy.SEMANTIC_PARAGRAPH,
        "semantic_embedding": ChunkingStrategy.SEMANTIC_EMBEDDING,
    }.get(variant, ChunkingStrategy.SEMANTIC_EMBEDDING)


def _publish_to_queue_backend(message: dict, document_id: str) -> None:
    if getattr(settings, "queue_backend", "background") != "sqs":
        return
    try:
        from services.sqs_client import get_sqs_client

        client = get_sqs_client()
        message_id = client.publish_document_processing(message)
        if message_id:
            logger.info(
                "Document enqueued via SQS: message_id=%s document_id=%s", message_id, document_id
            )
    except Exception as exc:
        logger.warning("SQS publish skipped (non-fatal): %s", exc)


def _process_document_background(message: dict) -> None:
    with SessionLocal() as db:
        try:
            result = process_document_message(message, db)
            logger.info(
                "Background processing completed: document_id=%s result=%s",
                message.get("document_id"),
                result,
            )
        except Exception:
            logger.exception(
                "Background processing failed: document_id=%s", message.get("document_id")
            )


@router.post("/upload", response_model=DocumentUploadResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
) -> DocumentUploadResponse:
    if idempotency_key:
        cached = _cached_upload_response(idempotency_key, str(current_user.user_id))
        if cached:
            return cached  # type: ignore[return-value]

    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file must include a filename."
        )

    file_type = validate_file_type(file.filename, file.content_type)
    file_content = await file.read()

    upload_service = get_document_upload_service()
    try:
        validated = upload_service.validate_upload(
            file_content=file_content,
            file_type=file_type,
            filename=file.filename,
            title=title,
            user=current_user,
            db=db,
        )
        result = upload_service.persist_and_enqueue(
            validated=validated,
            file_content=file_content,
            content_type=file.content_type,
            user=current_user,
            chunking_strategy=_choose_chunking_strategy(file_type, str(current_user.clerk_user_id)),
            db=db,
        )
    except UploadValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)

    document = result.document
    message_body = result.processing_message

    try:
        cache_manager = get_semantic_cache_manager()
        invalidated = cache_manager.invalidate_user_cache(current_user.user_id)
        if invalidated:
            logger.info(
                "Invalidated %d semantic cache entries for user %s",
                invalidated,
                current_user.user_id,
            )
    except Exception as exc:
        logger.warning("Semantic cache invalidation failed (non-fatal): %s", exc)

    background_tasks.add_task(_process_document_background, message_body)
    logger.info("Document queued for background processing: document_id=%s", document.document_id)

    try:
        _publish_to_queue_backend(message_body, str(document.document_id))
    except Exception as exc:
        logger.warning("Secondary queue publish failed (non-fatal): %s", exc)

    audit_logger = get_audit_logger()
    ip_address = request.client.host if request.client else "unknown"
    audit_logger.log_document_operation(
        event_type=AuditEventType.DOCUMENT_UPLOAD,
        user_id=current_user.user_id,
        document_id=document.document_id,
        ip_address=ip_address,
        user_agent=request.headers.get("user-agent"),
        file_name=file.filename,
        file_size=validated.file_size,
    )
    track_document_uploaded(
        user_id=str(current_user.user_id),
        document_id=str(document.document_id),
        file_type=file_type.value,
        file_size=validated.file_size,
    )

    response = DocumentUploadResponse(
        document_id=document.document_id,
        status=document.processing_status,
        storage_uri=document.storage_uri,
        estimated_processing_time=result.estimated_processing_time,
    )
    if idempotency_key:
        _store_upload_idempotency(
            idempotency_key, str(current_user.user_id), response.model_dump(mode="json")
        )
    return response
