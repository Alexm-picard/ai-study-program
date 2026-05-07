"""Google Drive file listing and status endpoints."""

import asyncio
import logging

from fastapi import Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

import api.google_drive as _gd
from api.auth import get_current_user
from models.database import get_db
from models.oauth_token import OAuthToken
from models.user import User
from services.encryption import encryption_service

logger = logging.getLogger(__name__)


@_gd.router.get("/status")
async def drive_connection_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    credentials = _gd.get_stored_credentials(current_user.user_id, db)
    return {"connected": credentials is not None}


@_gd.router.delete("/disconnect")
async def disconnect_drive(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    import httpx

    token = (
        db.query(OAuthToken)
        .filter(OAuthToken.user_id == current_user.user_id, OAuthToken.provider == "google_drive")
        .first()
    )
    if not token:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Google Drive is not connected."
        )

    try:
        access_token = encryption_service.decrypt(token.encrypted_access_token)
        await asyncio.to_thread(
            lambda: httpx.post(
                "https://oauth2.googleapis.com/revoke", params={"token": access_token}, timeout=5
            )
        )
    except httpx.HTTPError as exc:
        # Network / status failures from the Google revocation endpoint are
        # the only expected failure mode here. Narrower than Exception so a
        # decrypt error or programmer bug still propagates.
        # Logs only the httpx error message — never the token itself.
        # nosemgrep: python.lang.security.audit.logging.logger-credential-leak.python-logger-credential-disclosure
        logger.warning("Google token revocation failed (proceeding with local delete): %s", exc)

    db.delete(token)
    db.commit()
    logger.info("Google Drive disconnected for user_id=%s", current_user.user_id)
    return {"disconnected": True}


@_gd.router.get("/files", response_model=_gd.DriveFileListResponse)
async def list_drive_files(
    folder_id: str = Query("root"),
    page_token: str = Query(None),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> _gd.DriveFileListResponse:
    credentials = _gd.get_stored_credentials(current_user.user_id, db)
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google Drive not connected. Please authorize first.",
        )
    credentials = await _gd.refresh_credentials_if_needed(credentials, current_user.user_id, db)

    if folder_id != "root" and not _gd._DRIVE_ID_RE.match(folder_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid folder ID format"
        )

    try:
        service = _gd.build("drive", "v3", credentials=credentials)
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
        return _gd.DriveFileListResponse(
            files=[
                _gd.DriveFile(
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


@_gd.router.get("/files/{drive_file_id}/thumbnail")
async def get_drive_thumbnail(
    drive_file_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if not _gd._DRIVE_ID_RE.match(drive_file_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid Drive file ID format"
        )

    credentials = _gd.get_stored_credentials(current_user.user_id, db)
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Google Drive not connected."
        )
    credentials = await _gd.refresh_credentials_if_needed(credentials, current_user.user_id, db)

    try:
        service = _gd.build("drive", "v3", credentials=credentials)
        file_meta = await asyncio.to_thread(
            lambda: service.files().get(fileId=drive_file_id, fields="thumbnailLink").execute()
        )
        thumbnail_link = file_meta.get("thumbnailLink")
        if thumbnail_link:
            thumbnail_link = thumbnail_link.replace("=s220", "=s400")
            if "=s" not in thumbnail_link:
                thumbnail_link += "=s400"
        return {"thumbnail_link": thumbnail_link}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to fetch Drive thumbnail for file_id=%s: %s", drive_file_id, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to fetch thumbnail"
        )
