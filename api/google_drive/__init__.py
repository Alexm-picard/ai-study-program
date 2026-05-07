"""Google Drive integration package.

Exports:
    router        — APIRouter mounted at /integrations/google-drive
    oauth_router  — APIRouter for the unprefixed /oauth/google/callback endpoint

Shared helpers, Pydantic models, and third-party symbols are defined/imported
here at package level so that:
  1) tests can patch them via ``patch("api.google_drive.<name>")`` and
  2) submodule route handlers can resolve them at call time through the
     ``api.google_drive`` namespace (keeping patches effective).
"""

import asyncio
import base64
import hashlib
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from uuid import UUID

# MUST be set before any oauthlib import. Google returns extra scopes
# (openid, profile, email) even when not requested, and oauthlib reads
# this flag once at import time — setting it later (e.g. from a lifespan
# startup hook) has no effect because oauthlib has already cached strict
# behaviour. Without this, every Drive OAuth callback raises
# ``Warning: Scope has changed from ...`` during token exchange.
os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")


def configure_oauth() -> None:
    """Kept as a no-op for backwards compatibility with the lifespan startup hook.

    The actual scope-relax is set at module load time above; calling this
    function later cannot change oauthlib's behaviour.
    """


import redis as _redis
from fastapi import APIRouter
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build  # noqa: F401 — sub-modules use _gd.build()
from googleapiclient.http import (
    MediaIoBaseDownload,  # noqa: F401 — sub-modules use _gd.MediaIoBaseDownload
)
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api.config import settings
from api.google_drive.mime_map import _GOOGLE_EXPORT_MAP
from models.database import SessionLocal
from models.oauth_token import OAuthToken
from services.encryption import encryption_service

logger = logging.getLogger(__name__)

# Router for Google Drive endpoints
router = APIRouter(prefix="/integrations/google-drive", tags=["google-drive"])

# Unprefixed router for the OAuth redirect URI that Google calls back to
oauth_router = APIRouter(tags=["google-drive"])


# ---------------------------------------------------------------------------
# PKCE + ID validation helpers
# ---------------------------------------------------------------------------


def _s256_challenge(verifier: str) -> str:
    """Compute the S256 PKCE code_challenge from a verifier."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


# Matches valid Google Drive file/folder IDs (alphanumeric, hyphen, underscore)
_DRIVE_ID_RE = re.compile(r"^[a-zA-Z0-9_\-]{1,200}$")


# ---------------------------------------------------------------------------
# OAuth state storage — Redis with TTL (replaces in-memory dict which lost
# all in-flight sessions on every pod restart / deploy).
# ---------------------------------------------------------------------------
_STATE_TTL_SECONDS = 600  # 10 minutes


def _get_redis() -> "_redis.Redis":
    return _redis.from_url(settings.redis_url, decode_responses=True)


def _save_oauth_state(state: str, user_id: str) -> None:
    """Persist an OAuth state token in Redis with a 10-minute TTL."""
    try:
        r = _get_redis()
        r.setex(f"oauth_state:{state}", _STATE_TTL_SECONDS, user_id)
    except Exception as exc:
        logger.warning("Could not save OAuth state to Redis: %s", exc)


def _pop_oauth_state(state: str) -> str | None:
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
    thumbnail_link: str | None = None


class DriveFileListResponse(BaseModel):
    files: list[DriveFile]
    next_page_token: str | None


class ImportFileRequest(BaseModel):
    drive_file_id: str


class ImportFileResponse(BaseModel):
    success: bool
    document_id: UUID | None
    message: str


# ---------------------------------------------------------------------------
# OAuth + Drive helpers
# ---------------------------------------------------------------------------

SCOPES = [
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/drive.metadata.readonly",
]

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


def get_stored_credentials(user_id: UUID, db: Session) -> Credentials | None:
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
            token.expires_at = datetime.now(timezone.utc) + timedelta(
                seconds=credentials.expiry.timestamp() - datetime.now(timezone.utc).timestamp()
            )
            token.updated_at = datetime.now(timezone.utc)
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
# Attach sub-routers. Imported after the shared state above is defined so the
# submodules can resolve symbols via ``api.google_drive`` without hitting a
# partially-initialised module.
# ---------------------------------------------------------------------------

from api.google_drive import files as _files  # noqa: E402,F401
from api.google_drive import import_routes as _import_routes  # noqa: E402,F401
from api.google_drive import oauth as _oauth  # noqa: E402,F401

__all__ = ["router", "oauth_router", "configure_oauth"]
