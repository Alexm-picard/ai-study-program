"""Google Drive import endpoint."""

import asyncio
import io
import logging
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import update as sa_update
from sqlalchemy.orm import Session

import api.google_drive as _gd
from api.auth import get_current_user
from api.config import settings
from models.database import get_db
from models.document import Document, ProcessingStatus
from models.user import User

logger = logging.getLogger(__name__)


@_gd.router.post("/import", response_model=_gd.ImportFileResponse)
async def import_file_from_drive(
    request: _gd.ImportFileRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> _gd.ImportFileResponse:
    from api.documents.upload import _choose_chunking_strategy, validate_file_type
    from api.security import sanitize_filename
    from services.storage_client import StorageUploadError, get_storage_client

    if not _gd._DRIVE_ID_RE.match(request.drive_file_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid Drive file ID format"
        )

    credentials = _gd.get_stored_credentials(current_user.user_id, db)
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google Drive not connected. Please authorize first.",
        )
    credentials = await _gd.refresh_credentials_if_needed(credentials, current_user.user_id, db)

    try:
        service = _gd.build("drive", "v3", credentials=credentials)
        file_metadata = await asyncio.to_thread(
            lambda: service.files()
            .get(fileId=request.drive_file_id, fields="id, name, mimeType, size")
            .execute()
        )

        file_name = file_metadata["name"]
        file_size = int(file_metadata.get("size", 0))
        mime_type = file_metadata["mimeType"]

        file_name, mime_type, export_mime_type = _gd._resolve_drive_file(file_name, mime_type)
        logger.info(
            "Drive import: original_name=%s resolved_name=%s resolved_mime=%s export=%s",
            file_metadata["name"],
            file_name,
            mime_type,
            export_mime_type,
        )

        if file_size > current_user.storage_limit:
            return _gd.ImportFileResponse(
                success=False,
                document_id=None,
                message=f"File size ({file_size}) exceeds storage limit ({current_user.storage_limit})",
            )

        try:
            file_type = validate_file_type(file_name, mime_type)
        except HTTPException as exc:
            return _gd.ImportFileResponse(
                success=False, document_id=None, message=f"File type not supported: {exc.detail}"
            )

        def _download() -> bytes:
            if export_mime_type:
                req_obj = service.files().export_media(
                    fileId=request.drive_file_id, mimeType=export_mime_type
                )
            else:
                req_obj = service.files().get_media(fileId=request.drive_file_id)
            buf = io.BytesIO()
            downloader = _gd.MediaIoBaseDownload(buf, req_obj)
            done = False
            while not done:
                _, done = downloader.next_chunk()
            buf.seek(0)
            return buf.read()

        file_content = await asyncio.to_thread(_download)

        sanitized_filename = sanitize_filename(file_name)
        document_id = uuid4()
        storage_path = f"{current_user.user_id}/{document_id}/{sanitized_filename}"
        storage_uri = f"supabase://{settings.supabase_storage_bucket}/{storage_path}"

        try:
            get_storage_client().upload(storage_path, file_content, mime_type)
        except StorageUploadError as exc:
            logger.error("Failed to upload imported file to storage: %s", exc)
            return _gd.ImportFileResponse(
                success=False, document_id=None, message="Failed to upload to storage"
            )

        document = Document(
            document_id=document_id,
            user_id=current_user.user_id,
            title=file_name,
            file_type=file_type,
            storage_uri=storage_uri,
            file_size=file_size,
            processing_status=ProcessingStatus.PENDING,
            chunking_strategy=_choose_chunking_strategy(file_type, str(current_user.clerk_user_id)),
            created_at=datetime.now(timezone.utc),
            drive_file_id=request.drive_file_id,
        )
        db.add(document)
        result = db.execute(
            sa_update(User)
            .where(
                User.user_id == current_user.user_id,
                User.storage_used + file_size <= User.storage_limit,
            )
            .values(storage_used=User.storage_used + file_size)
            .execution_options(synchronize_session="fetch")
        )
        if result.rowcount == 0:
            db.rollback()
            return _gd.ImportFileResponse(
                success=False, document_id=None, message="Storage quota exceeded"
            )
        db.commit()
        db.refresh(document)

        message_body = {
            "document_id": str(document.document_id),
            "user_id": str(current_user.user_id),
            "storage_path": storage_path,
            "file_type": file_type.value,
            "processing_id": str(uuid4()),
        }

        background_tasks.add_task(_gd._process_imported_document_background, message_body)
        logger.info(
            "Google Drive import queued for background processing: document_id=%s",
            document.document_id,
        )

        return _gd.ImportFileResponse(
            success=True,
            document_id=document.document_id,
            message=f"'{file_name}' imported and queued for processing",
        )

    except Exception as exc:
        # Last-resort catch: the inner blocks already handle StorageUploadError
        # and HTTPException explicitly. Everything else (googleapiclient
        # HttpError, httpx.HTTPError, DB failure) funnels here so the endpoint
        # never 500s on a user action. Full traceback is logged + captured
        # by Sentry.
        logger.exception("Google Drive import failed: %s", exc)
        return _gd.ImportFileResponse(
            success=False,
            document_id=None,
            message="Failed to import from Google Drive. Please try again.",
        )
