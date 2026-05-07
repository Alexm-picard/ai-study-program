"""Unit tests for ``services.premium_service``.

Three things to pin:

1. Cache hit path returns the cached value without touching the DB.
2. Cache miss → DB read → cache warm.
3. Both layers failing → fails closed (returns False).
"""

from unittest.mock import MagicMock, patch

from services.premium_service import (
    _CACHE_TTL_SECONDS,
    invalidate_premium_cache,
    is_premium,
)


def _redis_returning(value):
    r = MagicMock()
    r.get.return_value = value
    return r


def _db_factory_returning(tier):
    """Build a db_session_factory whose context manager yields a session
    whose ``query.filter.scalar`` returns ``tier``.
    """
    session = MagicMock()
    session.query.return_value.filter.return_value.scalar.return_value = tier

    factory = MagicMock()
    factory.return_value.__enter__.return_value = session
    factory.return_value.__exit__.return_value = False
    return factory, session


# ---------------------------------------------------------------------------
# Cache hits
# ---------------------------------------------------------------------------


def test_redis_hit_returns_true_without_db_lookup() -> None:
    redis = _redis_returning(b"1")
    factory, session = _db_factory_returning(None)

    assert is_premium("clerk_abc", redis_client=redis, db_session_factory=factory) is True
    # DB factory must NOT be called on a cache hit
    factory.assert_not_called()


def test_redis_hit_with_zero_returns_false() -> None:
    redis = _redis_returning(b"0")
    factory, _ = _db_factory_returning(None)

    assert is_premium("clerk_abc", redis_client=redis, db_session_factory=factory) is False
    factory.assert_not_called()


def test_redis_hit_with_decoded_string_works() -> None:
    """``decode_responses=True`` Redis clients return str, not bytes."""
    redis = _redis_returning("1")
    factory, _ = _db_factory_returning(None)
    assert is_premium("clerk_abc", redis_client=redis, db_session_factory=factory) is True


# ---------------------------------------------------------------------------
# Cache miss → Postgres
# ---------------------------------------------------------------------------


def test_cache_miss_reads_postgres_and_warms_cache_for_premium() -> None:
    redis = _redis_returning(None)
    from models.user import SubscriptionTier

    factory, _ = _db_factory_returning(SubscriptionTier.PREMIUM)

    assert is_premium("clerk_abc", redis_client=redis, db_session_factory=factory) is True
    # Cache should be warmed with "1"
    redis.setex.assert_called_once_with("premium:clerk_abc", _CACHE_TTL_SECONDS, "1")


def test_cache_miss_reads_postgres_and_caches_negative_for_free_tier() -> None:
    redis = _redis_returning(None)
    from models.user import SubscriptionTier

    factory, _ = _db_factory_returning(SubscriptionTier.FREE)

    assert is_premium("clerk_abc", redis_client=redis, db_session_factory=factory) is False
    # Negative cache prevents repeated DB hits for free-tier users
    redis.setex.assert_called_once_with("premium:clerk_abc", _CACHE_TTL_SECONDS, "0")


def test_no_redis_client_falls_through_to_postgres() -> None:
    from models.user import SubscriptionTier

    factory, _ = _db_factory_returning(SubscriptionTier.ENTERPRISE)
    assert is_premium("clerk_abc", redis_client=None, db_session_factory=factory) is True


# ---------------------------------------------------------------------------
# Failure modes
# ---------------------------------------------------------------------------


def test_postgres_failure_fails_closed_to_free() -> None:
    redis = _redis_returning(None)
    factory = MagicMock(side_effect=RuntimeError("DB down"))

    # Premium upgrade denied; user still gets free-tier access.
    assert is_premium("clerk_abc", redis_client=redis, db_session_factory=factory) is False


def test_redis_failure_falls_through_to_postgres() -> None:
    redis = MagicMock()
    redis.get.side_effect = RuntimeError("Redis down")
    from models.user import SubscriptionTier

    factory, _ = _db_factory_returning(SubscriptionTier.PREMIUM)

    # Even with Redis broken, Postgres should answer authoritatively.
    assert is_premium("clerk_abc", redis_client=redis, db_session_factory=factory) is True


def test_empty_user_id_returns_false_without_lookup() -> None:
    redis = _redis_returning(b"1")
    factory = MagicMock()
    assert is_premium("", redis_client=redis, db_session_factory=factory) is False
    redis.get.assert_not_called()
    factory.assert_not_called()


# ---------------------------------------------------------------------------
# Invalidation
# ---------------------------------------------------------------------------


def test_invalidate_deletes_cache_entry() -> None:
    redis = MagicMock()
    invalidate_premium_cache("clerk_abc", redis_client=redis)
    redis.delete.assert_called_once_with("premium:clerk_abc")


def test_invalidate_with_no_redis_is_noop() -> None:
    # Should not raise.
    invalidate_premium_cache("clerk_abc", redis_client=None)


def test_invalidate_silently_swallows_redis_error() -> None:
    redis = MagicMock()
    redis.delete.side_effect = RuntimeError("Redis down")
    # Must not raise — invalidation is best-effort
    invalidate_premium_cache("clerk_abc", redis_client=redis)
