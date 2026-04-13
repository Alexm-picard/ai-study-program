"""Authentication utilities using Clerk JWT validation."""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Optional

import bcrypt
import httpx
import jwt
from jwt import PyJWKClient, PyJWTError
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api.config import settings
from models.database import get_db
from models.user import User, SubscriptionTier

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Password hashing utilities (kept for test compatibility — Clerk owns auth
# in production; the password_hash column has been removed from the User model)
# ---------------------------------------------------------------------------


def hash_password(password: str) -> str:
    """Hash a password using bcrypt."""
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its hash."""
    return bcrypt.checkpw(plain_password.encode(), hashed_password.encode())


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create a JWT access token (used internally/for testing)."""
    to_encode = data.copy()
    expire = datetime.utcnow() + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    to_encode.update({"exp": expire, "type": "access"})
    return jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)


def create_refresh_token(data: dict) -> str:
    """Create a JWT refresh token (used internally/for testing)."""
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(days=settings.refresh_token_expire_days)
    to_encode.update({"exp": expire, "type": "refresh"})
    return jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)


# HTTP Bearer scheme for token extraction
bearer_scheme = HTTPBearer(auto_error=False)

# Router (kept for /auth/me endpoint compatibility)
router = APIRouter(prefix="/auth", tags=["authentication"])

# ---------------------------------------------------------------------------
# JWKS management via PyJWKClient
# Handles caching, key rotation, and RSA key construction internally.
# Singleton — created once on first authenticated request.
# ---------------------------------------------------------------------------
_jwks_client: Optional[PyJWKClient] = None


def _get_jwks_client() -> PyJWKClient:
    """Return the singleton PyJWKClient, initialised from settings."""
    global _jwks_client
    if _jwks_client is None:
        if not settings.clerk_jwks_url:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="CLERK_JWKS_URL is not configured",
            )
        # lifespan=3600: re-fetches JWKS at most once per hour
        _jwks_client = PyJWKClient(settings.clerk_jwks_url, cache_keys=True, lifespan=3600)
    return _jwks_client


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
    except Exception:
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


async def _fetch_clerk_user_email(clerk_user_id: str) -> Optional[str]:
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
    except Exception:
        pass
    return None


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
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

    clerk_user_id: Optional[str] = payload.get("sub")
    if not clerk_user_id:
        raise credentials_exception

    user = db.query(User).filter(User.clerk_user_id == clerk_user_id).first()

    # Lazy-create the DB user on first authenticated request.
    # This handles cases where the Clerk webhook hasn't fired yet (e.g. local dev).
    if user is None:
        email = await _fetch_clerk_user_email(clerk_user_id)
        if not email:
            raise credentials_exception
        # Check if a row already exists by email (e.g. seeded manually)
        user = db.query(User).filter(User.email == email).first()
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

    return user


# Pydantic response model
class UserResponse(BaseModel):
    """User response."""

    user_id: str
    email: str
    subscription_tier: SubscriptionTier
    storage_used: int
    storage_limit: int

    class Config:
        from_attributes = True


@router.get("/me", response_model=UserResponse)
async def get_current_user_info(
    current_user: User = Depends(get_current_user),
) -> User:
    """Get current authenticated user information."""
    return current_user
