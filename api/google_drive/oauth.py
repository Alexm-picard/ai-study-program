"""Google Drive OAuth endpoints."""

import asyncio
import logging
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi import Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

import api.google_drive as _gd
from api.auth import get_current_user
from api.config import settings
from models.database import get_db
from models.oauth_token import OAuthToken
from models.user import User
from services.encryption import encryption_service

logger = logging.getLogger(__name__)


@_gd.router.get("/authorize", response_model=_gd.OAuthUrlResponse)
async def initiate_oauth(
    current_user: User = Depends(get_current_user),
) -> _gd.OAuthUrlResponse:
    flow = _gd.get_oauth_flow()
    state = secrets.token_urlsafe(32)
    code_verifier = secrets.token_urlsafe(43)

    _gd._save_oauth_state(state, str(current_user.user_id))
    try:
        r = _gd._get_redis()
        r.setex(f"oauth_verifier:{state}", _gd._STATE_TTL_SECONDS, code_verifier)
        logger.info(
            "OAuth flow started: state=%s user_id=%s verifier_stored=True",
            state[:8] + "...",
            current_user.user_id,
        )
    except Exception as exc:
        logger.warning("Could not save code verifier to Redis: %s", exc)

    authorization_url, _ = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        state=state,
        prompt="consent",
        code_challenge=_gd._s256_challenge(code_verifier),
        code_challenge_method="S256",
    )
    return _gd.OAuthUrlResponse(authorization_url=authorization_url, state=state)


@_gd.router.post("/callback", response_model=_gd.OAuthCallbackResponse)
async def handle_oauth_callback(
    request: _gd.OAuthCallbackRequest,
    db: Session = Depends(get_db),
) -> _gd.OAuthCallbackResponse:
    user_id_str = _gd._pop_oauth_state(request.state)
    if not user_id_str:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OAuth state. Please restart the authorization flow.",
        )
    user_id = UUID(user_id_str)
    try:
        flow = _gd.get_oauth_flow()
        await asyncio.to_thread(lambda: flow.fetch_token(code=request.code))
        credentials = flow.credentials
    except Exception as exc:
        logger.warning("Failed to exchange authorization code: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Failed to exchange authorization code"
        )

    _upsert_token(db, user_id, credentials)
    return _gd.OAuthCallbackResponse(success=True, message="Google Drive connected successfully")


@_gd.oauth_router.get("/oauth/google/callback")
async def google_oauth_redirect(
    code: str = Query(...),
    state: str = Query(...),
    db: Session = Depends(get_db),
):
    frontend_url = (
        settings.allowed_origins[0] if settings.allowed_origins else "http://localhost:5173"
    )
    logger.info(
        "OAuth callback received: state=%s code_present=%s",
        state[:8] + "..." if state else None,
        bool(code),
    )

    user_id_str = _gd._pop_oauth_state(state)
    if not user_id_str:
        logger.error(
            "OAuth state not found in Redis — state may have expired or already been consumed"
        )
        return RedirectResponse(url=f"{frontend_url}/drive?error=invalid_state", status_code=302)

    user_id = UUID(user_id_str)
    code_verifier = None
    try:
        r = _gd._get_redis()
        code_verifier = r.getdel(f"oauth_verifier:{state}")
    except Exception as exc:
        logger.warning("Could not retrieve code verifier from Redis: %s", exc)

    try:
        flow = _gd.get_oauth_flow()
        await asyncio.to_thread(lambda: flow.fetch_token(code=code, code_verifier=code_verifier))
        credentials = flow.credentials
    except Exception as exc:
        # Logs only the google-auth library's exception text — never the code or token.
        # nosemgrep: python.lang.security.audit.logging.logger-credential-leak.python-logger-credential-disclosure
        logger.error("OAuth code exchange failed: %s", exc, exc_info=True)
        return RedirectResponse(
            url=f"{frontend_url}/drive?error=token_exchange_failed", status_code=302
        )

    _upsert_token(db, user_id, credentials)
    logger.info("Google Drive connected for user_id=%s", user_id)
    return RedirectResponse(url=f"{frontend_url}/drive?connected=1", status_code=302)


def _upsert_token(db: Session, user_id: UUID, credentials) -> None:
    encrypted_access = encryption_service.encrypt(credentials.token)
    encrypted_refresh = (
        encryption_service.encrypt(credentials.refresh_token) if credentials.refresh_token else None
    )
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=3600)
    if credentials.expiry:
        expires_at = credentials.expiry.replace(tzinfo=None)

    existing = (
        db.query(OAuthToken)
        .filter(OAuthToken.user_id == user_id, OAuthToken.provider == "google_drive")
        .first()
    )
    if existing:
        existing.encrypted_access_token = encrypted_access
        existing.encrypted_refresh_token = encrypted_refresh
        existing.expires_at = expires_at
        existing.updated_at = datetime.now(timezone.utc)
    else:
        db.add(
            OAuthToken(
                token_id=uuid4(),
                user_id=user_id,
                provider="google_drive",
                encrypted_access_token=encrypted_access,
                encrypted_refresh_token=encrypted_refresh,
                expires_at=expires_at,
            )
        )
    db.commit()
