"""Google Drive integration endpoints."""

import asyncio
import base64
import hashlib
import logging
import os
import re
import secrets
from datetime import datetime, timedelta
from typing import List, Optional
from uuid import UUID, uuid4

# Google returns extra scopes (openid, profile, email) even when not requested.
# Without this, requests-oauthlib raises a ScopeChanged warning as an error.
os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")


def _s256_challenge(verifier: str) -> str:
    """Compute the S256 PKCE code_challenge from a verifier."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


# Matches valid Google Drive file/folder IDs (alphanumeric, hyphen, underscore)
_DRIVE_ID_RE = re.compile(r"^[a-zA-Z0-9_\-]{1,200}$")

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
import io
import redis as _redis

from api.auth import get_current_user
from api.config import settings
from models.database import get_db, SessionLocal
from models.user import User
from models.oauth_token import OAuthToken
from services.encryption import encryption_service

logger = logging.getLogger(__name__)

# Router for Google Drive endpoints
router = APIRouter(prefix="/integrations/google-drive", tags=["google-drive"])

# Unprefixed router for the OAuth redirect URI that Google calls back to
oauth_router = APIRouter(tags=["google-drive"])

# ---------------------------------------------------------------------------
# OAuth state storage — Redis with TTL (replaces in-memory dict which lost
# all in-flight sessions on every pod restart / deploy).
# ---------------------------------------------------------------------------
_STATE_TTL_SECONDS = 600  # 10 minutes


def _get_redis() -> _redis.Redis:
    return _redis.from_url(settings.redis_url, decode_responses=True)


def _save_oauth_state(state: str, user_id: str) -> None:
    """Persist an OAuth state token in Redis with a 10-minute TTL."""
    try:
        r = _get_redis()
        r.setex(f"oauth_state:{state}", _STATE_TTL_SECONDS, user_id)
    except Exception as exc:
        logger.warning("Could not save OAuth state to Redis: %s", exc)


def _pop_oauth_state(state: str) -> Optional[str]:
    """
    Atomically retrieve and delete an OAuth state token from Redis.
    Returns the user_id string or None if the state is missing / expired.
    """
    try:
        r = _get_redis()
        user_id = r.getdel(f"oauth_state:{state}")
        return user_id  # None if key didn't exist (expired or invalid)
    except Exception as exc:
        logger.warning("Could not retrieve OAuth state from Redis: %s", exc)
        return None


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------


class OAuthUrlResponse(BaseModel):
    authorization_url: str
    state: str


class OAuthCallbackRequest(BaseModel):
    code: str
    state: str


class OAuthCallbackResponse(BaseModel):
    success: bool
    message: str


class DriveFile(BaseModel):
    file_id: str
    name: str
    mime_type: str
    size: int
    modified_time: str
    thumbnail_link: Optional[str] = None


class DriveFileListResponse(BaseModel):
    files: List[DriveFile]
    next_page_token: Optional[str]


class ImportFileRequest(BaseModel):
    drive_file_id: str


class ImportFileResponse(BaseModel):
    success: bool
    document_id: Optional[UUID]
    message: str


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

SCOPES = [
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/drive.metadata.readonly",
]

# Maps Google Workspace MIME types to (export_mime_type, new_extension).
# Files with these types must be exported (not downloaded directly).
_GOOGLE_EXPORT_MAP: dict[str, tuple[str, str]] = {
    "application/vnd.google-apps.document": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "docx",
    ),
    "application/vnd.google-apps.presentation": ("application/pdf", "pdf"),
    "application/vnd.google-apps.spreadsheet": ("text/plain", "txt"),
}

# Maps non-standard MIME types Drive may return to the canonical ones our
# validate_file_type function recognises.
_MIME_NORMALISE: dict[str, str] = {
    "audio/mp3": "audio/mpeg",
    "audio/x-mp3": "audio/mpeg",
    "audio/x-wav": "audio/wav",
    "image/jpg": "image/jpeg",
}


def _resolve_drive_file(file_name: str, mime_type: str) -> tuple[str, str, str | None]:
    """
    Return (resolved_filename, resolved_mime_type, export_mime_type_or_None).

    For Google Workspace files the caller must use the Drive export API instead
    of get_media(); export_mime_type is non-None in that case.
    For regular files export_mime_type is None (use get_media as normal).
    """
    if mime_type in _GOOGLE_EXPORT_MAP:
        export_mime, ext = _GOOGLE_EXPORT_MAP[mime_type]
        # Strip any existing extension and replace with export extension
        base = file_name.rsplit(".", 1)[0] if "." in file_name else file_name
        return f"{base}.{ext}", export_mime, export_mime

    # Normalise known MIME aliases
    resolved_mime = _MIME_NORMALISE.get(mime_type, mime_type)

    # Ensure filename has an extension consistent with the MIME type when the
    # Drive file was stored without one (rare but possible).
    _MIME_TO_EXT = {
        "application/pdf": "pdf",
        "image/png": "png",
        "image/jpeg": "jpg",
        "audio/mpeg": "mp3",
        "audio/wav": "wav",
        "text/plain": "txt",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    }
    if "." not in file_name and resolved_mime in _MIME_TO_EXT:
        file_name = f"{file_name}.{_MIME_TO_EXT[resolved_mime]}"

    return file_name, resolved_mime, None


def get_oauth_flow() -> Flow:
    return Flow.from_client_config(
        {
            "web": {
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [settings.google_redirect_uri],
            }
        },
        scopes=SCOPES,
        redirect_uri=settings.google_redirect_uri,
    )


def get_stored_credentials(user_id: UUID, db: Session) -> Optional[Credentials]:
    token = (
        db.query(OAuthToken)
        .filter(OAuthToken.user_id == user_id, OAuthToken.provider == "google_drive")
        .first()
    )
    if not token:
        return None

    access_token = encryption_service.decrypt(token.encrypted_access_token)
    refresh_token = (
        encryption_service.decrypt(token.encrypted_refresh_token)
        if token.encrypted_refresh_token
        else None
    )
    return Credentials(
        token=access_token,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
    )


async def refresh_credentials_if_needed(
    credentials: Credentials, user_id: UUID, db: Session
) -> Credentials:
    if credentials.expired and credentials.refresh_token:
        from google.auth.transport.requests import Request

        await asyncio.to_thread(credentials.refresh, Request())

        token = (
            db.query(OAuthToken)
            .filter(OAuthToken.user_id == user_id, OAuthToken.provider == "google_drive")
            .first()
        )
        if token:
            token.encrypted_access_token = encryption_service.encrypt(credentials.token)
            if credentials.refresh_token:
                token.encrypted_refresh_token = encryption_service.encrypt(
                    credentials.refresh_token
                )
            token.expires_at = datetime.utcnow() + timedelta(
                seconds=credentials.expiry.timestamp() - datetime.utcnow().timestamp()
            )
            token.updated_at = datetime.utcnow()
            db.commit()

    return credentials


def _process_imported_document_background(message: dict) -> None:
    """Background task to process a Google Drive imported document."""
    from workers.document_processor import process_document_message

    db = SessionLocal()
    try:
        result = process_document_message(message, db)
        logger.info(
            "Google Drive background processing completed: document_id=%s result=%s",
            message.get("document_id"),
            result,
        )
    except Exception as exc:
        logger.error(
            "Google Drive background processing failed: document_id=%s error=%s",
            message.get("document_id"),
            exc,
            exc_info=True,
        )
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/authorize", response_model=OAuthUrlResponse)
async def initiate_oauth(
    current_user: User = Depends(get_current_user),
) -> OAuthUrlResponse:
    """Initiate Google Drive OAuth flow."""
    flow = get_oauth_flow()
    state = secrets.token_urlsafe(32)

    # Generate a PKCE code verifier. We do this explicitly because Google
    # Cloud Console may enforce PKCE on the client, which means the token
    # exchange will fail with "Missing code verifier" if we don't send one.
    # oauthlib auto-computes the code_challenge (S256) from the verifier when
    # we pass code_verifier= to authorization_url().
    code_verifier = secrets.token_urlsafe(43)

    # Store state + verifier in Redis with TTL before building the URL
    _save_oauth_state(state, str(current_user.user_id))
    try:
        r = _get_redis()
        r.setex(f"oauth_verifier:{state}", _STATE_TTL_SECONDS, code_verifier)
        logger.info(
            "OAuth flow started: state=%s user_id=%s verifier_stored=True",
            state[:8] + "...",
            current_user.user_id,
        )
    except Exception as exc:
        logger.warning("Could not save code verifier to Redis: %s", exc)
        logger.info(
            "OAuth flow started: state=%s user_id=%s verifier_stored=False",
            state[:8] + "...",
            current_user.user_id,
        )

    authorization_url, _ = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        state=state,
        prompt="consent",
        code_challenge=_s256_challenge(code_verifier),
        code_challenge_method="S256",
    )

    return OAuthUrlResponse(authorization_url=authorization_url, state=state)


@router.post("/callback", response_model=OAuthCallbackResponse)
async def handle_oauth_callback(
    request: OAuthCallbackRequest,
    db: Session = Depends(get_db),
) -> OAuthCallbackResponse:
    """
    Handle Google OAuth callback.

    State is retrieved and atomically deleted from Redis (getdel) so replay
    attacks are impossible — each state token can only be consumed once.
    """
    # Atomically retrieve + delete the state from Redis
    user_id_str = _pop_oauth_state(request.state)
    if not user_id_str:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OAuth state. Please restart the authorization flow.",
        )

    user_id = UUID(user_id_str)

    try:
        flow = get_oauth_flow()
        await asyncio.to_thread(lambda: flow.fetch_token(code=request.code))
        credentials = flow.credentials
    except Exception as exc:
        logger.warning("Failed to exchange authorization code: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to exchange authorization code",
        )

    encrypted_access_token = encryption_service.encrypt(credentials.token)
    encrypted_refresh_token = (
        encryption_service.encrypt(credentials.refresh_token) if credentials.refresh_token else None
    )
    expires_at = datetime.utcnow() + timedelta(seconds=3600)
    if credentials.expiry:
        expires_at = credentials.expiry.replace(tzinfo=None)

    existing_token = (
        db.query(OAuthToken)
        .filter(OAuthToken.user_id == user_id, OAuthToken.provider == "google_drive")
        .first()
    )
    if existing_token:
        existing_token.encrypted_access_token = encrypted_access_token
        existing_token.encrypted_refresh_token = encrypted_refresh_token
        existing_token.expires_at = expires_at
        existing_token.updated_at = datetime.utcnow()
    else:
        db.add(
            OAuthToken(
                token_id=uuid4(),
                user_id=user_id,
                provider="google_drive",
                encrypted_access_token=encrypted_access_token,
                encrypted_refresh_token=encrypted_refresh_token,
                expires_at=expires_at,
            )
        )
    db.commit()

    return OAuthCallbackResponse(success=True, message="Google Drive connected successfully")


@router.get("/files", response_model=DriveFileListResponse)
async def list_drive_files(
    folder_id: str = Query("root"),
    page_token: Optional[str] = Query(None),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DriveFileListResponse:
    """List files from Google Drive."""
    credentials = get_stored_credentials(current_user.user_id, db)
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google Drive not connected. Please authorize first.",
        )
    credentials = await refresh_credentials_if_needed(credentials, current_user.user_id, db)

    if folder_id != "root" and not _DRIVE_ID_RE.match(folder_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid folder ID format",
        )

    try:
        service = build("drive", "v3", credentials=credentials)
        results = await asyncio.to_thread(
            lambda: service.files()
            .list(
                q=f"'{folder_id}' in parents and trashed=false",
                pageSize=page_size,
                pageToken=page_token,
                fields="nextPageToken, files(id, name, mimeType, size, modifiedTime, thumbnailLink)",
            )
            .execute()
        )
        return DriveFileListResponse(
            files=[
                DriveFile(
                    file_id=f["id"],
                    name=f["name"],
                    mime_type=f["mimeType"],
                    size=int(f.get("size", 0)),
                    modified_time=f["modifiedTime"],
                    thumbnail_link=f.get("thumbnailLink"),
                )
                for f in results.get("files", [])
            ],
            next_page_token=results.get("nextPageToken"),
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to list Google Drive files: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list Google Drive files",
        )


@router.post("/import", response_model=ImportFileResponse)
async def import_file_from_drive(
    request: ImportFileRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ImportFileResponse:
    """
    Import a file from Google Drive.

    Files are stored in Supabase and queued for background processing (text
    extraction → chunking → embedding) in the same way as direct uploads.
    Uses smart chunking strategy selection (TEXT/DOCX → SEMANTIC_PARAGRAPH).
    """
    from models.document import Document, ProcessingStatus
    from api.documents import validate_file_type, _choose_chunking_strategy
    from services.storage_client import get_storage_client, StorageUploadError
    from api.security import sanitize_filename

    if not _DRIVE_ID_RE.match(request.drive_file_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Drive file ID format",
        )

    credentials = get_stored_credentials(current_user.user_id, db)
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google Drive not connected. Please authorize first.",
        )
    credentials = await refresh_credentials_if_needed(credentials, current_user.user_id, db)

    try:
        service = build("drive", "v3", credentials=credentials)
        file_metadata = await asyncio.to_thread(
            lambda: service.files()
            .get(fileId=request.drive_file_id, fields="id, name, mimeType, size")
            .execute()
        )

        file_name = file_metadata["name"]
        file_size = int(file_metadata.get("size", 0))
        mime_type = file_metadata["mimeType"]

        # Resolve Google Workspace types → export format and normalise MIME aliases
        file_name, mime_type, export_mime_type = _resolve_drive_file(file_name, mime_type)
        logger.info(
            "Drive import: original_name=%s resolved_name=%s resolved_mime=%s export=%s",
            file_metadata["name"],
            file_name,
            mime_type,
            export_mime_type,
        )

        if current_user.storage_used + file_size > current_user.storage_limit:
            return ImportFileResponse(
                success=False,
                document_id=None,
                message=(
                    f"Import would exceed storage quota. "
                    f"Used: {current_user.storage_used}, Limit: {current_user.storage_limit}, "
                    f"File: {file_size}"
                ),
            )

        try:
            file_type = validate_file_type(file_name, mime_type)
        except HTTPException as exc:
            return ImportFileResponse(
                success=False, document_id=None, message=f"File type not supported: {exc.detail}"
            )

        # Download from Drive (sync Google API client — run in thread to avoid blocking event loop)
        def _download() -> bytes:
            if export_mime_type:
                # Google Workspace file — must export to a supported format
                req_obj = service.files().export_media(
                    fileId=request.drive_file_id, mimeType=export_mime_type
                )
            else:
                req_obj = service.files().get_media(fileId=request.drive_file_id)
            buf = io.BytesIO()
            downloader = MediaIoBaseDownload(buf, req_obj)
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
            return ImportFileResponse(
                success=False,
                document_id=None,
                message="Failed to upload to storage",
            )

        # Use smart chunking strategy (TEXT/DOCX → semantic paragraphs)
        document = Document(
            document_id=document_id,
            user_id=current_user.user_id,
            title=file_name,
            file_type=file_type,
            s3_uri=storage_uri,
            file_size=file_size,
            processing_status=ProcessingStatus.PENDING,
            chunking_strategy=_choose_chunking_strategy(file_type, str(current_user.clerk_user_id)),
            created_at=datetime.utcnow(),
            drive_file_id=request.drive_file_id,
        )
        db.add(document)
        current_user.storage_used += file_size
        db.commit()
        db.refresh(document)

        processing_id = uuid4()
        message_body = {
            "document_id": str(document.document_id),
            "user_id": str(current_user.user_id),
            "storage_path": storage_path,
            "file_type": file_type.value,
            "processing_id": str(processing_id),
        }

        # Queue for background processing (same pipeline as direct uploads)
        background_tasks.add_task(_process_imported_document_background, message_body)
        logger.info(
            "Google Drive import queued for background processing: document_id=%s",
            document.document_id,
        )

        return ImportFileResponse(
            success=True,
            document_id=document.document_id,
            message=f"'{file_name}' imported and queued for processing",
        )

    except Exception as exc:
        logger.exception("Google Drive import failed: %s", exc)
        return ImportFileResponse(
            success=False,
            document_id=None,
            message="Failed to import from Google Drive. Please try again.",
        )


@router.get("/status")
async def drive_connection_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Return whether the current user has Google Drive connected."""
    credentials = get_stored_credentials(current_user.user_id, db)
    return {"connected": credentials is not None}


@router.delete("/disconnect")
async def disconnect_drive(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Revoke Google Drive access and delete stored OAuth tokens."""
    import httpx

    token = (
        db.query(OAuthToken)
        .filter(OAuthToken.user_id == current_user.user_id, OAuthToken.provider == "google_drive")
        .first()
    )
    if not token:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Google Drive is not connected.",
        )

    # Best-effort: revoke with Google so the token is invalidated server-side too
    try:
        access_token = encryption_service.decrypt(token.encrypted_access_token)
        await asyncio.to_thread(
            lambda: httpx.post(
                "https://oauth2.googleapis.com/revoke",
                params={"token": access_token},
                timeout=5,
            )
        )
    except Exception as exc:
        logger.warning("Could not revoke Google token (proceeding with local delete): %s", exc)

    db.delete(token)
    db.commit()
    logger.info("Google Drive disconnected for user_id=%s", current_user.user_id)
    return {"disconnected": True}


@router.get("/files/{drive_file_id}/thumbnail")
async def get_drive_thumbnail(
    drive_file_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Return the thumbnail link for a Drive file."""
    if not _DRIVE_ID_RE.match(drive_file_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Drive file ID format",
        )

    credentials = get_stored_credentials(current_user.user_id, db)
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google Drive not connected.",
        )
    credentials = await refresh_credentials_if_needed(credentials, current_user.user_id, db)

    try:
        service = build("drive", "v3", credentials=credentials)
        file_meta = await asyncio.to_thread(
            lambda: service.files().get(fileId=drive_file_id, fields="thumbnailLink").execute()
        )
        thumbnail_link = file_meta.get("thumbnailLink")
        if thumbnail_link:
            # Upscale to a reasonable card size
            thumbnail_link = thumbnail_link.replace("=s220", "=s400")
            if "=s" not in thumbnail_link:
                thumbnail_link += "=s400"
        return {"thumbnail_link": thumbnail_link}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to fetch Drive thumbnail for file_id=%s: %s", drive_file_id, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch thumbnail",
        )


# ---------------------------------------------------------------------------
# OAuth redirect handler (Google calls this URL after user authorizes)
# Registered as GET /oauth/google/callback in main.py
# ---------------------------------------------------------------------------


@oauth_router.get("/oauth/google/callback")
async def google_oauth_redirect(
    code: str = Query(...),
    state: str = Query(...),
    db: Session = Depends(get_db),
):
    """
    Handle the OAuth redirect from Google.

    Google sends GET /oauth/google/callback?code=...&state=...
    We exchange the code for tokens, store them, then redirect the browser
    back to the frontend's /drive page.
    """
    from fastapi.responses import RedirectResponse

    # Determine frontend origin from allowed_origins (first entry)
    frontend_url = (
        settings.allowed_origins[0] if settings.allowed_origins else "http://localhost:5173"
    )

    logger.info(
        "OAuth callback received: state=%s code_present=%s",
        state[:8] + "..." if state else None,
        bool(code),
    )

    user_id_str = _pop_oauth_state(state)
    logger.info("OAuth state lookup: user_id_str=%s", user_id_str)
    if not user_id_str:
        logger.error(
            "OAuth state not found in Redis — state may have expired or already been consumed"
        )
        return RedirectResponse(
            url=f"{frontend_url}/drive?error=invalid_state",
            status_code=302,
        )

    user_id = UUID(user_id_str)

    # Retrieve the PKCE code verifier saved during /authorize
    code_verifier = None
    try:
        r = _get_redis()
        code_verifier = r.getdel(f"oauth_verifier:{state}")
        logger.info("PKCE code_verifier present: %s", bool(code_verifier))
    except Exception as exc:
        logger.warning("Could not retrieve code verifier from Redis: %s", exc)

    logger.info(
        "Attempting token exchange: redirect_uri=%s client_id=%s",
        settings.google_redirect_uri,
        settings.google_client_id[:10] + "..." if settings.google_client_id else None,
    )
    try:
        flow = get_oauth_flow()
        await asyncio.to_thread(lambda: flow.fetch_token(code=code, code_verifier=code_verifier))
        credentials = flow.credentials
        logger.info(
            "Token exchange succeeded: token_present=%s refresh_token_present=%s",
            bool(credentials.token),
            bool(credentials.refresh_token),
        )
    except Exception as exc:
        logger.error("OAuth token exchange failed: %s", exc, exc_info=True)
        return RedirectResponse(
            url=f"{frontend_url}/drive?error=token_exchange_failed",
            status_code=302,
        )

    encrypted_access_token = encryption_service.encrypt(credentials.token)
    encrypted_refresh_token = (
        encryption_service.encrypt(credentials.refresh_token) if credentials.refresh_token else None
    )
    expires_at = datetime.utcnow() + timedelta(seconds=3600)
    if credentials.expiry:
        expires_at = credentials.expiry.replace(tzinfo=None)

    existing_token = (
        db.query(OAuthToken)
        .filter(OAuthToken.user_id == user_id, OAuthToken.provider == "google_drive")
        .first()
    )
    if existing_token:
        existing_token.encrypted_access_token = encrypted_access_token
        existing_token.encrypted_refresh_token = encrypted_refresh_token
        existing_token.expires_at = expires_at
        existing_token.updated_at = datetime.utcnow()
    else:
        db.add(
            OAuthToken(
                token_id=uuid4(),
                user_id=user_id,
                provider="google_drive",
                encrypted_access_token=encrypted_access_token,
                encrypted_refresh_token=encrypted_refresh_token,
                expires_at=expires_at,
            )
        )
    db.commit()

    logger.info("Google Drive connected for user_id=%s", user_id)
    return RedirectResponse(url=f"{frontend_url}/drive?connected=1", status_code=302)
