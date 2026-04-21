"""SemanticCacheManager — Redis-backed vector similarity cache."""

import hashlib
import json
import logging
import time
from typing import Any, Optional
from uuid import UUID

import redis
from redis.cluster import RedisCluster

from api.secrets import get_secrets_manager
from services.monitoring import get_metrics_collector

from .types import (
    CacheHit,
    CacheMiss,
    cosine_similarity,
    validate_cache_entry,
)

logger = logging.getLogger(__name__)


def _make_redis_client(
    use_cluster: bool,
    redis_config: dict[str, Any],
) -> redis.Redis | RedisCluster:
    if use_cluster:
        cluster_nodes = redis_config.get(
            "cluster_nodes",
            [
                {"host": "localhost", "port": 7001},
                {"host": "localhost", "port": 7002},
                {"host": "localhost", "port": 7003},
            ],
        )
        return RedisCluster(
            startup_nodes=cluster_nodes,
            decode_responses=False,
            skip_full_coverage_check=True,
        )
    return redis.from_url(
        redis_config.get("url", "redis://localhost:6379/0"),
        decode_responses=False,
    )


class SemanticCacheManager:
    """
    Redis sorted-set backed semantic cache.

    Per-user entries are capped at MAX_CACHE_SIZE via LRU eviction on store.
    Similarity scan is O(n) in the number of cached entries, bounded by the cap.
    """

    MAX_CACHE_SIZE = 200

    def __init__(
        self,
        redis_client: Optional[redis.Redis | RedisCluster] = None,
        ttl: int = 3600,
        use_cluster: bool = False,
    ):
        if redis_client is None:
            secrets_manager = get_secrets_manager()
            redis_config = secrets_manager.get_redis_config()
            self.redis_client = _make_redis_client(use_cluster, redis_config)
        else:
            self.redis_client = redis_client
        self.ttl = ttl
        self.use_cluster = use_cluster

    # ------------------------------------------------------------------
    # Key helpers
    # ------------------------------------------------------------------

    def _cache_key(self, user_id: UUID) -> str:
        return f"cache:{user_id}"

    def _entry_key(self, user_id: UUID, entry_id: str) -> str:
        return f"cache:{user_id}:{entry_id}"

    def _exact_key(self, user_id: UUID, query_hash: str) -> str:
        return f"cache:exact:{user_id}:{query_hash}"

    # Aliases kept for test compatibility
    _get_cache_key = _cache_key
    _get_entry_key = _entry_key
    _get_exact_match_key = _exact_key

    @staticmethod
    def _cosine_similarity(vec1: list, vec2: list) -> float:
        return cosine_similarity(vec1, vec2)

    @staticmethod
    def _validate_cache_entry(entry: dict) -> bool:
        return validate_cache_entry(entry)

    def _delete_corrupted_entry(
        self, user_id: UUID, entry_id: str, entry_key: str, cache_key: str
    ) -> None:
        return self._delete_corrupted(user_id, entry_id, entry_key, cache_key)

    def _hash_query(self, query_text: str) -> str:
        return hashlib.sha256(query_text.encode("utf-8")).hexdigest()

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _delete_corrupted(
        self, user_id: UUID, entry_id: str, entry_key: str, cache_key: str
    ) -> None:
        try:
            self.redis_client.delete(entry_key)
            self.redis_client.zrem(cache_key, entry_id)
            logger.info("Deleted corrupted cache entry %s for user %s", entry_id, user_id)
        except redis.RedisError as e:
            logger.error("Error deleting corrupted entry %s for user %s: %s", entry_id, user_id, e)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def check_exact_match_cache(self, query_text: str, user_id: UUID) -> CacheHit | CacheMiss:
        """Return CacheHit (similarity=1.0) for an exact query text match."""
        exact_key = self._exact_key(user_id, self._hash_query(query_text))
        try:
            entry_data = self.redis_client.get(exact_key)
            if not entry_data:
                return CacheMiss()
            try:
                entry = json.loads(entry_data)
            except json.JSONDecodeError as e:
                logger.error("Corrupted exact-match cache entry for user %s: %s", user_id, e)
                self.redis_client.delete(exact_key)
                return CacheMiss()
            if not validate_cache_entry(entry):
                logger.error("Invalid exact-match cache entry for user %s — deleting", user_id)
                self.redis_client.delete(exact_key)
                return CacheMiss()
            entry["hit_count"] = entry.get("hit_count", 0) + 1
            entry["last_accessed"] = time.time()
            self.redis_client.setex(exact_key, self.ttl, json.dumps(entry))
            get_metrics_collector().record_cache_hit()
            return CacheHit(response=entry["response"], similarity=1.0)
        except redis.RedisError as e:
            logger.error("Redis error checking exact-match cache for user %s: %s", user_id, e)
            return CacheMiss()

    def check_cache(
        self,
        query_embedding: list[float],
        user_id: UUID,
        threshold: float = 0.95,
    ) -> CacheHit | CacheMiss:
        """Return CacheHit for the most similar cached query above threshold."""
        if len(query_embedding) != 1024:
            raise ValueError(
                f"Query embedding must be 1024-dimensional, got {len(query_embedding)}"
            )
        if not 0.0 <= threshold <= 1.0:
            raise ValueError(f"Threshold must be between 0.0 and 1.0, got {threshold}")

        cache_key = self._cache_key(user_id)
        try:
            cached_entry_ids = self.redis_client.zrange(cache_key, 0, -1)
        except redis.RedisError as e:
            logger.error("Redis error getting cache entries for user %s: %s", user_id, e)
            return CacheMiss()

        if not cached_entry_ids:
            return CacheMiss()

        max_similarity = 0.0
        best_match_id = None

        for entry_id_bytes in cached_entry_ids:
            try:
                entry_id = entry_id_bytes.decode("utf-8")
                entry_key = self._entry_key(user_id, entry_id)
                entry_data = self.redis_client.get(entry_key)
                if not entry_data:
                    self.redis_client.zrem(cache_key, entry_id)
                    continue
                try:
                    entry = json.loads(entry_data)
                except json.JSONDecodeError as e:
                    logger.error("Corrupted cache entry %s for user %s: %s", entry_id, user_id, e)
                    self._delete_corrupted(user_id, entry_id, entry_key, cache_key)
                    continue
                if not validate_cache_entry(entry):
                    logger.error("Invalid cache entry %s for user %s", entry_id, user_id)
                    self._delete_corrupted(user_id, entry_id, entry_key, cache_key)
                    continue
                cached_embedding = entry["query_embedding"]
                if not isinstance(cached_embedding, list) or len(cached_embedding) != 1024:
                    logger.error("Invalid embedding in entry %s for user %s", entry_id, user_id)
                    self._delete_corrupted(user_id, entry_id, entry_key, cache_key)
                    continue
                try:
                    similarity = self._cosine_similarity(query_embedding, cached_embedding)
                except Exception as e:
                    logger.error("Similarity error for entry %s: %s", entry_id, e)
                    self._delete_corrupted(user_id, entry_id, entry_key, cache_key)
                    continue
                if similarity > max_similarity:
                    max_similarity = similarity
                    best_match_id = entry_id
            except Exception as e:
                logger.error("Unexpected error processing cache entry for user %s: %s", user_id, e)
                continue

        metrics = get_metrics_collector()
        if max_similarity >= threshold and best_match_id:
            try:
                entry_key = self._entry_key(user_id, best_match_id)
                entry_data = self.redis_client.get(entry_key)
                if entry_data:
                    entry = json.loads(entry_data)
                    entry["hit_count"] = entry.get("hit_count", 0) + 1
                    entry["last_accessed"] = time.time()
                    self.redis_client.setex(entry_key, self.ttl, json.dumps(entry))
                    metrics.record_cache_hit()
                    return CacheHit(response=entry["response"], similarity=max_similarity)
            except Exception as e:
                logger.error("Error updating cache hit for entry %s: %s", best_match_id, e)
        metrics.record_cache_miss()
        return CacheMiss()

    def store_cache(
        self,
        query_embedding: list[float],
        response: dict[str, Any],
        user_id: UUID,
        query_text: Optional[str] = None,
    ) -> str:
        """Store a query+response pair; optionally index for exact-match lookup."""
        if len(query_embedding) != 1024:
            raise ValueError(
                f"Query embedding must be 1024-dimensional, got {len(query_embedding)}"
            )

        entry_id = f"{int(time.time() * 1000)}"
        cache_key = self._cache_key(user_id)
        entry_key = self._entry_key(user_id, entry_id)
        entry = {
            "query_embedding": query_embedding,
            "response": response,
            "user_id": str(user_id),
            "timestamp": time.time(),
            "hit_count": 0,
            "last_accessed": time.time(),
        }
        try:
            self.redis_client.setex(entry_key, self.ttl, json.dumps(entry))
            self.redis_client.zadd(cache_key, {entry_id: int(time.time())})
            self.redis_client.expire(cache_key, self.ttl)
            overflow = self.redis_client.zcard(cache_key) - self.MAX_CACHE_SIZE
            if overflow > 0:
                evicted_ids = self.redis_client.zrange(cache_key, 0, overflow - 1)
                self.redis_client.zremrangebyrank(cache_key, 0, overflow - 1)
                for eid in evicted_ids:
                    eid_str = eid.decode("utf-8") if isinstance(eid, bytes) else eid
                    self.redis_client.delete(self._entry_key(user_id, eid_str))
            if query_text:
                self.redis_client.setex(
                    self._exact_key(user_id, self._hash_query(query_text)),
                    self.ttl,
                    json.dumps(entry),
                )
            return entry_id
        except redis.RedisError as e:
            logger.error("Error storing cache entry for user %s: %s", user_id, e)
            return ""
        except Exception as e:
            logger.error("Unexpected error storing cache entry for user %s: %s", user_id, e)
            return ""

    def invalidate_user_cache(self, user_id: UUID) -> int:
        """Delete all cached entries for a user; returns the count removed."""
        cache_key = self._cache_key(user_id)
        cached_entry_ids = self.redis_client.zrange(cache_key, 0, -1)
        count = 0
        for raw in cached_entry_ids:
            entry_id = raw.decode("utf-8") if isinstance(raw, bytes) else raw
            if self.redis_client.delete(self._entry_key(user_id, entry_id)):
                count += 1
        self.redis_client.delete(cache_key)
        exact_pattern = f"cache:exact:{user_id}:*"
        try:
            for key in self.redis_client.scan_iter(match=exact_pattern, count=100):
                if self.redis_client.delete(key):
                    count += 1
        except redis.RedisError as e:
            logger.error("Error deleting exact-match cache for user %s: %s", user_id, e)
        return count

    def get_cache_stats(self, user_id: UUID) -> dict[str, Any]:
        """Return hit-rate stats for the user's cache."""
        try:
            cache_key = self._cache_key(user_id)
            cached_entry_ids = self.redis_client.zrange(cache_key, 0, -1)
            total_entries = len(cached_entry_ids)
            total_hits = 0
            corrupted = 0
            for raw in cached_entry_ids:
                try:
                    entry_id = raw.decode("utf-8")
                    entry_data = self.redis_client.get(self._entry_key(user_id, entry_id))
                    if entry_data:
                        total_hits += json.loads(entry_data).get("hit_count", 0)
                except (json.JSONDecodeError, UnicodeDecodeError):
                    corrupted += 1
            return {
                "total_entries": total_entries,
                "total_hits": total_hits,
                "hit_rate": total_hits / max(total_entries, 1),
                "corrupted_entries": corrupted,
            }
        except redis.RedisError as e:
            logger.error("Error getting cache stats for user %s: %s", user_id, e)
            return {
                "total_entries": 0,
                "total_hits": 0,
                "hit_rate": 0.0,
                "corrupted_entries": 0,
                "error": str(e),
            }
