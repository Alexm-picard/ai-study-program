"""
Semantic cache manager using Redis with vector similarity.

This module provides semantic caching to reduce LLM costs by returning cached
responses for similar queries based on embedding similarity.
"""

import json
import time
import hashlib
from typing import List, Optional, Dict, Any
from uuid import UUID
import redis
from redis.cluster import RedisCluster
import numpy as np
import logging

from api.secrets import get_secrets_manager
from services.monitoring import get_metrics_collector

logger = logging.getLogger(__name__)


class CacheHit:
    """Represents a cache hit with cached response and similarity score."""

    def __init__(self, response: Dict[str, Any], similarity: float):
        self.response = response
        self.similarity = similarity
        self.is_hit = True

    def __repr__(self):
        return f"<CacheHit(similarity={self.similarity:.3f})>"


class CacheMiss:
    """Represents a cache miss."""

    def __init__(self):
        self.is_hit = False

    def __repr__(self):
        return "<CacheMiss>"


class SemanticCacheManager:
    """
    Manages semantic caching with vector similarity matching.

    Architecture notes:
    - Entry IDs are stored in a Redis **Sorted Set** (score = insertion timestamp)
      instead of a plain Set.  This enables O(log n) LRU eviction via
      ZREMRANGEBYRANK rather than loading all N entries into Python.
    - The per-user cache is capped at MAX_CACHE_SIZE (200) entries.  Beyond
      that, the oldest entries are evicted to keep the O(n) similarity scan
      bounded.  At 200 entries with 1024-float embeddings (~8 KB each) the
      worst-case Redis payload per check is ~1.6 MB — acceptable and predictable.
    - Both the Sorted Set key and the individual entry keys share the same TTL
      so they expire together.
    """

    MAX_CACHE_SIZE = 200  # entries per user

    def __init__(
        self,
        redis_client: Optional[redis.Redis | RedisCluster] = None,
        ttl: int = 3600,
        use_cluster: bool = False,
    ):
        """
        Initialize semantic cache manager.

        Args:
            redis_client: Redis client instance (creates new if None)
            ttl: Time-to-live for cache entries in seconds (default: 3600 = 1 hour)
            use_cluster: Whether to use Redis cluster mode (default: False)
        """
        if redis_client is None:
            secrets_manager = get_secrets_manager()
            redis_config = secrets_manager.get_redis_config()

            if use_cluster:
                # Use Redis cluster with 3 shards for horizontal scaling
                cluster_nodes = redis_config.get(
                    "cluster_nodes",
                    [
                        {"host": "localhost", "port": 7001},
                        {"host": "localhost", "port": 7002},
                        {"host": "localhost", "port": 7003},
                    ],
                )
                self.redis_client = RedisCluster(
                    startup_nodes=cluster_nodes,
                    decode_responses=False,
                    skip_full_coverage_check=True,
                )
            else:
                # Use single Redis instance for development
                redis_url = redis_config.get("url", "redis://localhost:6379/0")
                self.redis_client = redis.from_url(
                    redis_url,
                    decode_responses=False,
                )
        else:
            self.redis_client = redis_client

        self.ttl = ttl
        self.use_cluster = use_cluster

    def _get_cache_key(self, user_id: UUID) -> str:
        """Get Redis key for user's cache entries."""
        return f"cache:{user_id}"

    def _get_entry_key(self, user_id: UUID, entry_id: str) -> str:
        """Get Redis key for specific cache entry."""
        return f"cache:{user_id}:{entry_id}"

    def _get_exact_match_key(self, user_id: UUID, query_hash: str) -> str:
        """Get Redis key for exact match cache entry."""
        return f"cache:exact:{user_id}:{query_hash}"

    def _hash_query(self, query_text: str) -> str:
        """
        Generate hash for exact match caching.

        Args:
            query_text: Query text to hash

        Returns:
            SHA256 hash of the query text
        """
        return hashlib.sha256(query_text.encode("utf-8")).hexdigest()

    def _cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        """
        Calculate cosine similarity between two vectors.

        Args:
            vec1: First vector
            vec2: Second vector

        Returns:
            Cosine similarity between 0.0 and 1.0
        """
        v1 = np.array(vec1)
        v2 = np.array(vec2)

        # Compute cosine similarity
        dot_product = np.dot(v1, v2)
        norm1 = np.linalg.norm(v1)
        norm2 = np.linalg.norm(v2)

        if norm1 == 0 or norm2 == 0:
            return 0.0

        return float(dot_product / (norm1 * norm2))

    def check_exact_match_cache(
        self,
        query_text: str,
        user_id: UUID,
    ) -> CacheHit | CacheMiss:
        """
        Check cache for exact query match.

        This provides faster lookups for identical queries without computing
        cosine similarity. Falls back to semantic cache if no exact match found.

        Args:
            query_text: Original query text
            user_id: User ID for scoping

        Returns:
            CacheHit with cached response if exact match found, else CacheMiss
        """
        query_hash = self._hash_query(query_text)
        exact_key = self._get_exact_match_key(user_id, query_hash)

        try:
            # Check for exact match
            entry_data = self.redis_client.get(exact_key)

            if entry_data:
                try:
                    entry = json.loads(entry_data)

                    # Validate entry
                    if not self._validate_cache_entry(entry):
                        logger.error(
                            f"Invalid exact match cache entry for user {user_id}. "
                            "Deleting corrupted entry."
                        )
                        self.redis_client.delete(exact_key)
                        return CacheMiss()

                    # Update hit count and last accessed time
                    entry["hit_count"] = entry.get("hit_count", 0) + 1
                    entry["last_accessed"] = time.time()

                    # Update entry with new hit count
                    self.redis_client.setex(
                        exact_key,
                        self.ttl,
                        json.dumps(entry),
                    )

                    # Record cache hit metric
                    metrics = get_metrics_collector()
                    metrics.record_cache_hit()

                    return CacheHit(
                        response=entry["response"],
                        similarity=1.0,  # Exact match
                    )

                except json.JSONDecodeError as e:
                    logger.error(
                        f"Corrupted exact match cache entry for user {user_id}: {str(e)}. "
                        "Deleting corrupted entry."
                    )
                    self.redis_client.delete(exact_key)
                    return CacheMiss()

            return CacheMiss()

        except redis.RedisError as e:
            logger.error(f"Redis error checking exact match cache for user {user_id}: {str(e)}")
            return CacheMiss()

    def check_cache(
        self,
        query_embedding: List[float],
        user_id: UUID,
        threshold: float = 0.95,
    ) -> CacheHit | CacheMiss:
        """
        Check cache for similar queries.

        Args:
            query_embedding: 1024-dimensional query embedding
            user_id: User ID for scoping
            threshold: Similarity threshold for cache hit (default: 0.95)

        Returns:
            CacheHit with cached response if similarity >= threshold, else CacheMiss

        Preconditions:
            - query_embedding is 1024-dimensional vector
            - threshold is between 0.0 and 1.0
            - user_id exists in database

        Postconditions:
            - Returns CacheHit with cached response if similarity >= threshold
            - Returns CacheMiss if no similar query found
            - Cache hit increments hit counter
            - Corrupted cache entries are deleted and logged
        """
        if len(query_embedding) != 1024:
            raise ValueError(
                f"Query embedding must be 1024-dimensional, got {len(query_embedding)}"
            )

        if not 0.0 <= threshold <= 1.0:
            raise ValueError(f"Threshold must be between 0.0 and 1.0, got {threshold}")

        cache_key = self._get_cache_key(user_id)

        try:
            # Sorted Set — zrange returns member names; older entries have lower scores
            cached_entry_ids = self.redis_client.zrange(cache_key, 0, -1)
        except redis.RedisError as e:
            logger.error(f"Redis error getting cache entries for user {user_id}: {str(e)}")
            return CacheMiss()

        if not cached_entry_ids:
            return CacheMiss()

        # Find most similar cached query
        max_similarity = 0.0
        best_match_id = None

        for entry_id_bytes in cached_entry_ids:
            try:
                entry_id = entry_id_bytes.decode("utf-8")
                entry_key = self._get_entry_key(user_id, entry_id)

                # Get cached entry
                entry_data = self.redis_client.get(entry_key)
                if not entry_data:
                    # Entry expired — remove its ID from the sorted set
                    self.redis_client.zrem(cache_key, entry_id)
                    continue

                # Parse entry - handle corrupted data
                try:
                    entry = json.loads(entry_data)
                except json.JSONDecodeError as e:
                    logger.error(
                        f"Corrupted cache entry {entry_id} for user {user_id}: {str(e)}. "
                        "Deleting corrupted entry."
                    )
                    self._delete_corrupted_entry(user_id, entry_id, entry_key, cache_key)
                    continue

                # Validate entry structure
                if not self._validate_cache_entry(entry):
                    logger.error(
                        f"Invalid cache entry structure {entry_id} for user {user_id}. "
                        "Deleting corrupted entry."
                    )
                    self._delete_corrupted_entry(user_id, entry_id, entry_key, cache_key)
                    continue

                cached_embedding = entry["query_embedding"]

                # Validate embedding
                if not isinstance(cached_embedding, list) or len(cached_embedding) != 1024:
                    logger.error(
                        f"Invalid embedding in cache entry {entry_id} for user {user_id}. "
                        "Deleting corrupted entry."
                    )
                    self._delete_corrupted_entry(user_id, entry_id, entry_key, cache_key)
                    continue

                # Calculate similarity
                try:
                    similarity = self._cosine_similarity(query_embedding, cached_embedding)
                except Exception as e:
                    logger.error(
                        f"Error calculating similarity for entry {entry_id}: {str(e)}. "
                        "Deleting corrupted entry."
                    )
                    self._delete_corrupted_entry(user_id, entry_id, entry_key, cache_key)
                    continue

                if similarity > max_similarity:
                    max_similarity = similarity
                    best_match_id = entry_id

            except Exception as e:
                logger.error(
                    f"Unexpected error processing cache entry for user {user_id}: {str(e)}"
                )
                continue

        # Check if best match exceeds threshold
        if max_similarity >= threshold and best_match_id:
            try:
                # Cache hit - increment counter and return cached response
                entry_key = self._get_entry_key(user_id, best_match_id)
                entry_data = self.redis_client.get(entry_key)

                if entry_data:
                    entry = json.loads(entry_data)
                    entry["hit_count"] = entry.get("hit_count", 0) + 1
                    entry["last_accessed"] = time.time()

                    # Update entry with new hit count
                    self.redis_client.setex(
                        entry_key,
                        self.ttl,
                        json.dumps(entry),
                    )

                    # Record cache hit metric
                    metrics = get_metrics_collector()
                    metrics.record_cache_hit()

                    return CacheHit(
                        response=entry["response"],
                        similarity=max_similarity,
                    )
            except Exception as e:
                logger.error(
                    f"Error updating cache hit for entry {best_match_id}: {str(e)}. "
                    "Treating as cache miss."
                )
                # Record cache miss metric
                metrics = get_metrics_collector()
                metrics.record_cache_miss()
                return CacheMiss()

        # Record cache miss metric
        metrics = get_metrics_collector()
        metrics.record_cache_miss()
        return CacheMiss()

    def store_cache(
        self,
        query_embedding: List[float],
        response: Dict[str, Any],
        user_id: UUID,
        query_text: Optional[str] = None,
    ) -> str:
        """
        Store query and response in cache.

        Args:
            query_embedding: 1024-dimensional query embedding
            response: Response to cache
            user_id: User ID for scoping
            query_text: Original query text for exact match caching (optional)

        Returns:
            Entry ID of stored cache entry

        Preconditions:
            - query_embedding is 1024-dimensional vector
            - response is serializable to JSON

        Postconditions:
            - Entry stored in Redis with TTL
            - Entry ID added to user's cache set
            - If query_text provided, exact match entry also stored
        """
        if len(query_embedding) != 1024:
            raise ValueError(
                f"Query embedding must be 1024-dimensional, got {len(query_embedding)}"
            )

        # Generate unique entry ID
        entry_id = f"{int(time.time() * 1000)}"

        cache_key = self._get_cache_key(user_id)
        entry_key = self._get_entry_key(user_id, entry_id)

        # Create cache entry
        entry = {
            "query_embedding": query_embedding,
            "response": response,
            "user_id": str(user_id),
            "timestamp": time.time(),
            "hit_count": 0,
            "last_accessed": time.time(),
        }

        try:
            # Store the entry blob with TTL
            self.redis_client.setex(entry_key, self.ttl, json.dumps(entry))

            # Add to Sorted Set with score = insertion timestamp (enables LRU trim)
            self.redis_client.zadd(cache_key, {entry_id: int(time.time())})
            self.redis_client.expire(cache_key, self.ttl)

            # LRU eviction: trim to the most-recent MAX_CACHE_SIZE entries.
            # ZREMRANGEBYRANK removes by rank (0 = oldest); negative index counts
            # from the newest end, so rank 0 .. -(MAX+1) covers everything older
            # than the last MAX entries.
            overflow = self.redis_client.zcard(cache_key) - self.MAX_CACHE_SIZE
            if overflow > 0:
                # Identify the evicted IDs so we can delete their blobs too
                evicted_ids = self.redis_client.zrange(cache_key, 0, overflow - 1)
                self.redis_client.zremrangebyrank(cache_key, 0, overflow - 1)
                for eid in evicted_ids:
                    eid_str = eid.decode("utf-8") if isinstance(eid, bytes) else eid
                    self.redis_client.delete(self._get_entry_key(user_id, eid_str))

            # Store exact match entry if query text provided
            if query_text:
                query_hash = self._hash_query(query_text)
                exact_key = self._get_exact_match_key(user_id, query_hash)

                # Store exact match entry
                self.redis_client.setex(
                    exact_key,
                    self.ttl,
                    json.dumps(entry),
                )

            return entry_id

        except redis.RedisError as e:
            logger.error(f"Error storing cache entry for user {user_id}: {str(e)}")
            # Don't raise - cache failures shouldn't break the application
            return ""

        except Exception as e:
            logger.error(f"Unexpected error storing cache entry for user {user_id}: {str(e)}")
            return ""

    def invalidate_user_cache(self, user_id: UUID) -> int:
        """
        Invalidate all cache entries for a user.

        This should be called when a user uploads a new document.

        Args:
            user_id: User ID to invalidate cache for

        Returns:
            Number of cache entries invalidated
        """
        cache_key = self._get_cache_key(user_id)

        # Sorted Set — zrange returns all member names
        cached_entry_ids = self.redis_client.zrange(cache_key, 0, -1)

        count = 0
        for entry_id_raw in cached_entry_ids:
            entry_id = (
                entry_id_raw.decode("utf-8") if isinstance(entry_id_raw, bytes) else entry_id_raw
            )
            entry_key = self._get_entry_key(user_id, entry_id)
            if self.redis_client.delete(entry_key):
                count += 1

        # Delete the sorted set itself
        self.redis_client.delete(cache_key)

        # Delete all exact match entries for this user
        # Use SCAN to find all exact match keys for this user
        exact_match_pattern = f"cache:exact:{user_id}:*"

        try:
            # For cluster mode, we need to scan all nodes
            if self.use_cluster:
                for key in self.redis_client.scan_iter(match=exact_match_pattern, count=100):
                    if self.redis_client.delete(key):
                        count += 1
            else:
                # For single instance, use regular scan
                for key in self.redis_client.scan_iter(match=exact_match_pattern, count=100):
                    if self.redis_client.delete(key):
                        count += 1
        except redis.RedisError as e:
            logger.error(f"Error deleting exact match cache entries for user {user_id}: {str(e)}")

        return count

    def _validate_cache_entry(self, entry: Dict[str, Any]) -> bool:
        """
        Validate cache entry structure.

        Args:
            entry: Cache entry dictionary

        Returns:
            True if entry is valid, False otherwise
        """
        required_fields = ["query_embedding", "response", "user_id", "timestamp"]

        for field in required_fields:
            if field not in entry:
                return False

        return True

    def _delete_corrupted_entry(
        self,
        user_id: UUID,
        entry_id: str,
        entry_key: str,
        cache_key: str,
    ) -> None:
        """
        Delete a corrupted cache entry.

        Args:
            user_id: User ID
            entry_id: Entry ID
            entry_key: Redis key for the entry
            cache_key: Redis key for the user's cache set
        """
        try:
            # Delete the corrupted entry
            self.redis_client.delete(entry_key)

            # Remove from the sorted set
            self.redis_client.zrem(cache_key, entry_id)

            logger.info(f"Deleted corrupted cache entry {entry_id} for user {user_id}")

        except redis.RedisError as e:
            logger.error(
                f"Error deleting corrupted cache entry {entry_id} for user {user_id}: {str(e)}"
            )

    def get_cache_stats(self, user_id: UUID) -> Dict[str, Any]:
        """
        Get cache statistics for a user.

        Args:
            user_id: User ID to get stats for

        Returns:
            Dictionary with cache statistics
        """
        try:
            cache_key = self._get_cache_key(user_id)
            cached_entry_ids = self.redis_client.zrange(cache_key, 0, -1)

            total_entries = len(cached_entry_ids)
            total_hits = 0
            corrupted_entries = 0

            for entry_id_bytes in cached_entry_ids:
                try:
                    entry_id = entry_id_bytes.decode("utf-8")
                    entry_key = self._get_entry_key(user_id, entry_id)

                    entry_data = self.redis_client.get(entry_key)
                    if entry_data:
                        entry = json.loads(entry_data)
                        total_hits += entry.get("hit_count", 0)
                except (json.JSONDecodeError, UnicodeDecodeError):
                    corrupted_entries += 1
                    continue

            return {
                "total_entries": total_entries,
                "total_hits": total_hits,
                "hit_rate": total_hits / max(total_entries, 1),
                "corrupted_entries": corrupted_entries,
            }

        except redis.RedisError as e:
            logger.error(f"Error getting cache stats for user {user_id}: {str(e)}")
            return {
                "total_entries": 0,
                "total_hits": 0,
                "hit_rate": 0.0,
                "corrupted_entries": 0,
                "error": str(e),
            }


_semantic_cache_manager: "SemanticCacheManager | None" = None


def get_semantic_cache_manager(ttl: int = 3600, use_cluster: bool = False) -> SemanticCacheManager:
    """
    Get the singleton SemanticCacheManager instance.

    Args:
        ttl: Time-to-live for cache entries in seconds (default: 3600)
        use_cluster: Whether to use Redis cluster mode (default: False)

    Returns:
        SemanticCacheManager instance
    """
    global _semantic_cache_manager
    if _semantic_cache_manager is None:
        _semantic_cache_manager = SemanticCacheManager(ttl=ttl, use_cluster=use_cluster)
    return _semantic_cache_manager
