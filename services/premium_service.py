"""Premium-tier flag — Postgres source of truth + Redis L2 cache.

Background:

The rate-limiter middleware needs to know whether a user has the premium
tier (3× rate limit). The previous implementation read *only* a Redis
``premium:{user_id}`` key, which had two failure modes:

1. **Cache miss → false negative**: if the Redis key was never set (or
   was evicted), a premium user got the free-tier limit. Bad UX, hard
   to debug.
2. **Stale flag**: if a downgrade happened in Postgres but the Redis
   key wasn't cleared, the user kept premium privileges past expiry.

This service implements the canonical pattern: **Postgres is source
of truth, Redis is L2 cache.** Lookup order:

  1. Redis L2 (sub-ms, hot path)
  2. Postgres ``users.subscription_tier`` (authoritative)
  3. If both fail → fail closed (treat as free tier)

The cache TTL is short (60 s) so a tier change in Postgres propagates
quickly without requiring an explicit invalidation call. Stripe webhook
handlers + admin tooling can also call :func:`invalidate_premium_cache`
to push the change instantly.
"""

import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from redis import Redis

from models.user import SubscriptionTier

logger = logging.getLogger(__name__)

_PREMIUM_TIERS = {SubscriptionTier.PREMIUM, SubscriptionTier.ENTERPRISE}
_CACHE_TTL_SECONDS = 60
_CACHE_KEY_PREFIX = "premium:"


def _cache_key(user_id: str) -> str:
    return f"{_CACHE_KEY_PREFIX}{user_id}"


def is_premium(
    user_id: str,
    *,
    redis_client: "Redis | None",
    db_session_factory,  # callable returning a Session
) -> bool:
    """Return True iff ``user_id`` is on a premium subscription tier.

    ``redis_client`` may be None (e.g. local dev without Redis) — the
    lookup falls through to Postgres.

    ``db_session_factory`` is a callable (typically ``SessionLocal``)
    rather than a live session because the rate-limit middleware doesn't
    have a request-scoped session yet at the point this runs. We open a
    short-lived session, do the read, and close it.

    Fails closed: if both the cache and DB fail, returns False so a
    Postgres outage doesn't accidentally upgrade every user to premium
    rate limits.
    """
    if not user_id:
        return False

    # 1. Redis L2 — sub-ms hot path. Stored as the literal byte "1"
    # for premium / "0" for free so a missing key (None) is unambiguous.
    if redis_client is not None:
        try:
            cached = redis_client.get(_cache_key(user_id))
            if cached is not None:
                # The bytes/str distinction depends on the redis client
                # configuration (decode_responses); accept both.
                return cached in {b"1", "1", 1}
        except Exception as exc:
            logger.debug("Premium L2 cache read failed (non-fatal): %s", exc)

    # 2. Postgres — authoritative read. ``user_id`` here is the Clerk
    # string sub claim; we look up by ``clerk_user_id`` rather than the
    # internal UUID PK because the middleware only has the Clerk id.
    try:
        with db_session_factory() as db:
            from models.user import User  # local import — avoids circular

            tier = db.query(User.subscription_tier).filter(User.clerk_user_id == user_id).scalar()
        is_prem = tier in _PREMIUM_TIERS if tier is not None else False
    except Exception as exc:
        # Postgres unreachable. Fail CLOSED — premium upgrade is denied,
        # but free-tier rate limits still apply (i.e. the user is not
        # locked out, they just don't get the bonus).
        logger.warning("Premium DB lookup failed for %s, falling back to free: %s", user_id, exc)
        return False

    # 3. Best-effort: warm the L2 cache so subsequent requests skip the
    # DB hop. Caching the negative answer is intentional — it prevents
    # repeated DB hits for free-tier users on every request.
    if redis_client is not None:
        try:
            redis_client.setex(_cache_key(user_id), _CACHE_TTL_SECONDS, "1" if is_prem else "0")
        except Exception as exc:
            logger.debug("Premium L2 cache write failed (non-fatal): %s", exc)

    return is_prem


def invalidate_premium_cache(user_id: str, *, redis_client: "Redis | None") -> None:
    """Drop the L2 cache entry so the next read goes to Postgres.

    Called by Stripe webhook handlers on tier change events and by
    admin tooling when changing a user's subscription manually.
    """
    if redis_client is None or not user_id:
        return
    try:
        redis_client.delete(_cache_key(user_id))
    except Exception as exc:
        logger.debug("Premium L2 cache invalidate failed (non-fatal): %s", exc)
