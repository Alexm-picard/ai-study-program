"""Document upload endpoint and related helpers."""

import logging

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
from api.security import scan_file_content, validate_file_content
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


def _choose_chunking_strategy(file_type: FileType, user_id: str | None = None) -> ChunkingStrategy:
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


def _publish_to_queue_backend(message: dict, document_id: str) -> bool:
    """Publish *message* to the configured durable queue backend.

    Returns True when the message was successfully enqueued on the remote
    queue, False otherwise (including the case where no remote queue is
    configured). The return value lets the caller decide whether the in-
    process ``BackgroundTasks`` fallback is still needed, so work is run
    exactly once per upload.
    """
    if getattr(settings, "queue_backend", "background") != "sqs":
        return False
    try:
        from services.sqs_client import get_sqs_client

        client = get_sqs_client()
        message_id = client.publish_document_processing(message)
        if message_id:
            logger.info(
                "Document enqueued via SQS: message_id=%s document_id=%s", message_id, document_id
            )
            return True
        return False
    except Exception as exc:
        # Broad catch is deliberate here: SQSClient may raise boto-specific
        # classes (ClientError, EndpointConnectionError) OR ImportError
        # if boto3 isn't installed. The fall-through to in-process task is
        # the safety net, so failure to publish is a warning, not a 500.
        logger.warning("SQS publish failed, will fall back to in-process task: %s", exc)
        return False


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
            # Top-level worker loop: must swallow everything to avoid
            # nuking the thread pool that subsequent uploads share.
            # Traceback lands in Sentry via logger.exception.
            logger.exception(
                "Background processing failed: document_id=%s", message.get("document_id")
            )


@router.post("/upload", response_model=DocumentUploadResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: str | None = Form(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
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

    # Magic-byte check: the declared extension + Content-Type pair can be
    # spoofed, so verify the first bytes of the payload actually match.
    if not validate_file_content(file_content, file_type.value):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File contents do not match the declared type.",
        )

    # Content-hazard scan: reject PDFs with active content (JavaScript,
    # launch actions) and DOCX files with macros / ActiveX / embedded
    # executables. These are legitimate office features for other use
    # cases but have no place on a study platform.
    ok, reason = scan_file_content(file_content, file_type.value)
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File rejected: {reason}",
        )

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
        # Best-effort cache invalidation — Redis being down must not block
        # a successful upload. A stale cache entry is harmless because it
        # will be superseded by a fresh query embedding anyway.
        logger.warning("Semantic cache invalidation failed (non-fatal): %s", exc)

    # Mutually-exclusive dispatch: prefer the durable queue when configured.
    # Only fall back to BackgroundTasks when the remote publish didn't happen,
    # so the worker runs exactly once per upload. ``idempotency_store`` in
    # ``workers/idempotency.py`` remains as a belt-and-braces guard against
    # retry delivery, but it is no longer the primary dedup mechanism.
    try:
        published = _publish_to_queue_backend(message_body, str(document.document_id))
    except Exception as exc:
        # Second layer of defence in case ``_publish_to_queue_backend`` itself
        # raises despite its own try/except (e.g. during settings lookup).
        # We must never 500 a successful upload on a queue-dispatch error.
        logger.warning("Queue publish raised unexpectedly, falling back: %s", exc)
        published = False

    if published:
        logger.info("Document dispatched via durable queue: document_id=%s", document.document_id)
    else:
        background_tasks.add_task(_process_document_background, message_body)
        logger.info(
            "Document queued for in-process background processing: document_id=%s",
            document.document_id,
        )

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
