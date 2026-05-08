"""Authentication utilities using Clerk JWT validation."""

import asyncio
import logging

import httpx
import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient, PyJWTError
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from api.config import settings
from models.database import get_db, rls_bypass, set_rls_user
from models.user import SubscriptionTier, User
from services.repositories import UserRepository

logger = logging.getLogger(__name__)

# HTTP Bearer scheme for token extraction
bearer_scheme = HTTPBearer(auto_error=False)

# Router (kept for /auth/me endpoint compatibility)
router = APIRouter(prefix="/auth", tags=["authentication"])

# ---------------------------------------------------------------------------
# JWKS management via PyJWKClient
# Handles caching, key rotation, and RSA key construction internally.
# Initialized during application lifespan startup so misconfiguration is
# caught at boot time rather than on the first authenticated request.
# ---------------------------------------------------------------------------


class _JWKSHolder:
    """Container for the PyJWKClient singleton; avoids module-level `global` mutation."""

    client: PyJWKClient | None = None


_jwks_holder = _JWKSHolder()


def init_jwks_client() -> None:
    """Create and cache the PyJWKClient. Called once from the lifespan handler."""
    if not settings.clerk_jwks_url:
        logger.warning("CLERK_JWKS_URL not configured — authenticated endpoints will return 503")
        return
    _jwks_holder.client = PyJWKClient(settings.clerk_jwks_url, cache_keys=True, lifespan=3600)
    logger.info("JWKS client initialised for %s", settings.clerk_jwks_url)


def _get_jwks_client() -> PyJWKClient:
    """Return the initialized PyJWKClient."""
    if _jwks_holder.client is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service not initialized",
        )
    return _jwks_holder.client


def get_storage_limit(tier: SubscriptionTier) -> int:
    """Get storage limit based on subscription tier."""
    if tier == SubscriptionTier.FREE:
        return settings.free_tier_storage_limit
    elif tier == SubscriptionTier.PREMIUM:
        return settings.premium_tier_storage_limit
    else:  # ENTERPRISE
        return 999999999999  # Effectively unlimited


def _validate_clerk_token_sync(token: str) -> dict:
    """
    Validate a Clerk-issued JWT token (synchronous).

    This function may perform a network call to Clerk's JWKS endpoint when the
    cache is stale.  Always invoke it via ``asyncio.to_thread`` from async
    context to avoid blocking the event loop.

    - PyJWKClient fetches JWKS and caches signing keys for ``lifespan`` seconds
    - Signature is verified with the RSA public key matching the token's ``kid``
    - Returns the decoded payload on success
    """
    try:
        client = _get_jwks_client()
        signing_key = client.get_signing_key_from_jwt(token)
    except HTTPException:
        raise
    except PyJWTError as exc:
        # Malformed JWT or missing ``kid`` — the token is unauthenticated,
        # not an auth-service failure. ``exc`` is the PyJWTError instance;
        # its ``str()`` is the error class name plus a literal message and
        # never includes the bearer value (verified against the pyjwt
        # source). Logged at DEBUG so it stays out of prod logs by default.
        logger.debug(  # nosemgrep: python-logger-credential-disclosure
            "JWKS signature verification failed: %s", exc
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate token",
        )
    except Exception as exc:
        # Transient infra failure (JWKS endpoint down, DNS, etc.). Log the
        # root cause so Sentry and Render logs capture it; previously this
        # was silent which made outages opaque in triage.
        logger.exception("JWKS fetch failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service unavailable",
        )

    # Build decode options.  Clerk JWTs do not always include an `aud` claim
    # (it depends on the Clerk JWT template), so audience verification is only
    # enabled when CLERK_JWT_AUDIENCE is explicitly configured.  Issuer
    # verification is preferred and is enforced below when CLERK_ISSUER is set.
    decode_options: dict = {"verify_aud": bool(settings.clerk_jwt_audience)}
    decode_kwargs: dict = {
        "algorithms": ["RS256"],
        "options": decode_options,
    }
    if settings.clerk_jwt_audience:
        decode_kwargs["audience"] = settings.clerk_jwt_audience

    try:
        payload = jwt.decode(token, signing_key.key, **decode_kwargs)
    except PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate token",
        )

    # Validate the issuer if configured.
    if settings.clerk_issuer:
        if payload.get("iss", "") != settings.clerk_issuer:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token issuer does not match expected Clerk issuer",
            )

    return payload


# Public alias for backward compatibility with middleware.py
# Wraps the private sync function; callers in async context should use asyncio.to_thread.
validate_clerk_token = _validate_clerk_token_sync


async def _fetch_clerk_user_email(clerk_user_id: str) -> str | None:
    """
    Fetch the primary email for a Clerk user via the Backend API.
    Used for lazy user creation when the webhook hasn't fired yet.
    Returns None if the secret key is not configured or the call fails.
    """
    if not settings.clerk_secret_key:
        return None
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"https://api.clerk.com/v1/users/{clerk_user_id}",
                headers={"Authorization": f"Bearer {settings.clerk_secret_key}"},
            )
            response.raise_for_status()
            data = response.json()
        email_addresses = data.get("email_addresses", [])
        primary_id = data.get("primary_email_address_id")
        for addr in email_addresses:
            if addr.get("id") == primary_id:
                return addr.get("email_address")
        if email_addresses:
            return email_addresses[0].get("email_address")
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        # HTTPError covers network + non-2xx; ValueError catches JSON decode
        # errors; KeyError is defensive for unexpected response shape. Any
        # other exception (e.g. TypeError from a programming bug) should
        # still propagate so it can be caught by the global handler.
        logger.debug("Could not fetch Clerk user email for %s: %s", clerk_user_id, exc)
    return None


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """
    Dependency: validate Clerk JWT and return the corresponding DB user.

    Token validation (including JWKS fetch if cache expired) runs in a thread
    pool via asyncio.to_thread to avoid blocking the asyncio event loop.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if not credentials:
        raise credentials_exception

    # Run synchronous JWKS fetch + JWT decode off the event loop
    payload = await asyncio.to_thread(_validate_clerk_token_sync, credentials.credentials)

    clerk_user_id: str | None = payload.get("sub")
    if not clerk_user_id:
        raise credentials_exception

    # Pre-auth bootstrap: ``users`` has FORCE ROW LEVEL SECURITY (migration
    # 0007), so queries without ``app.current_user_id`` return zero rows —
    # but we don't have the user's UUID yet. ``rls_bypass`` toggles
    # ``row_security`` off for this transaction only; the ``set_rls_user``
    # call below re-scopes every subsequent transaction on this session.
    # Reads go through UserRepository; the write path stays inline because
    # the service owns its own commit boundary here.
    repo = UserRepository(db)
    with rls_bypass(db):
        user = repo.get_by_clerk_id(clerk_user_id)

        # Lazy-create on first authenticated request. Handles the case
        # where the Clerk webhook hasn't fired yet (e.g. local dev).
        if user is None:
            email = await _fetch_clerk_user_email(clerk_user_id)
            if not email:
                raise credentials_exception
            user = repo.get_by_email(email)
            if user is None:
                user = User(
                    clerk_user_id=clerk_user_id,
                    email=email,
                    subscription_tier=SubscriptionTier.FREE,
                    storage_used=0,
                    storage_limit=settings.free_tier_storage_limit,
                )
                db.add(user)
            else:
                user.clerk_user_id = clerk_user_id
            db.commit()
            db.refresh(user)

    # Reject soft-deleted accounts
    if getattr(user, "deleted_at", None) is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account has been deleted. Please contact support to recover your account.",
        )

    # Set the RLS GUC so policies on user-scoped tables see the right user.
    # Migration 0004 enforces ``current_setting('app.current_user_id')::uuid``
    # on documents / chunks / flashcards / chat_sessions / chat_messages.
    set_rls_user(db, user.user_id)

    return user


# Pydantic response model
class UserResponse(BaseModel):
    """User response."""

    user_id: str
    email: str
    subscription_tier: SubscriptionTier
    storage_used: int
    storage_limit: int

    model_config = ConfigDict(from_attributes=True)


@router.get("/me", response_model=UserResponse)
async def get_current_user_info(
    current_user: User = Depends(get_current_user),
) -> User:
    """Get current authenticated user information."""
    return current_user
