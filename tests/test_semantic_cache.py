"""
Unit tests for services/semantic_cache.py — SemanticCacheManager.

Redis is mocked using MagicMock. The real module is imported directly,
bypassing the conftest stub.
"""

import importlib
import json
import sys
import time
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest


def _get_real_semantic_cache_module():
    """Import the real services.semantic_cache module, bypassing the conftest stub."""
    original = sys.modules.pop("services.semantic_cache", None)
    # Also remove the monitoring stub so we can provide our own
    monitoring_original = sys.modules.get("services.monitoring")
    try:
        mod = importlib.import_module("services.semantic_cache")
        return mod
    finally:
        if original is not None:
            sys.modules["services.semantic_cache"] = original


def _make_embedding(dim=1024, value=0.1):
    """Create a normalized embedding vector of given dimension."""
    import math

    raw = [value] * dim
    norm = math.sqrt(sum(x * x for x in raw))
    return [x / norm for x in raw]


@pytest.fixture
def mod():
    return _get_real_semantic_cache_module()


@pytest.fixture
def mock_redis():
    """Return a MagicMock redis client."""
    r = MagicMock()
    r.zrange.return_value = []
    r.get.return_value = None
    r.zcard.return_value = 0
    return r


@pytest.fixture
def cache(mod, mock_redis):
    """Return a SemanticCacheManager with a mocked redis client."""
    return mod.SemanticCacheManager(redis_client=mock_redis, ttl=3600)


# ---------------------------------------------------------------------------
# CacheHit / CacheMiss
# ---------------------------------------------------------------------------


class TestCacheHitAndMiss:
    def test_cache_hit_is_hit(self, mod):
        hit = mod.CacheHit(response={"answer": "42"}, similarity=0.99)
        assert hit.is_hit is True

    def test_cache_hit_stores_response(self, mod):
        hit = mod.CacheHit(response={"answer": "test"}, similarity=0.95)
        assert hit.response == {"answer": "test"}

    def test_cache_hit_stores_similarity(self, mod):
        hit = mod.CacheHit(response={}, similarity=0.87)
        assert hit.similarity == 0.87

    def test_cache_hit_repr(self, mod):
        hit = mod.CacheHit(response={}, similarity=0.950)
        assert "CacheHit" in repr(hit)

    def test_cache_miss_is_not_hit(self, mod):
        miss = mod.CacheMiss()
        assert miss.is_hit is False

    def test_cache_miss_repr(self, mod):
        miss = mod.CacheMiss()
        assert "CacheMiss" in repr(miss)


# ---------------------------------------------------------------------------
# Key helpers
# ---------------------------------------------------------------------------


class TestCacheKeyHelpers:
    def test_get_cache_key(self, cache):
        uid = uuid4()
        assert cache._get_cache_key(uid) == f"cache:{uid}"

    def test_get_entry_key(self, cache):
        uid = uuid4()
        eid = "12345"
        assert cache._get_entry_key(uid, eid) == f"cache:{uid}:{eid}"

    def test_get_exact_match_key(self, cache):
        uid = uuid4()
        h = "abc123"
        assert cache._get_exact_match_key(uid, h) == f"cache:exact:{uid}:{h}"

    def test_hash_query_returns_64_char_hex(self, cache):
        h = cache._hash_query("hello world")
        assert len(h) == 64
        assert all(c in "0123456789abcdef" for c in h)

    def test_hash_query_is_deterministic(self, cache):
        h1 = cache._hash_query("same text")
        h2 = cache._hash_query("same text")
        assert h1 == h2

    def test_hash_query_differs_for_different_texts(self, cache):
        h1 = cache._hash_query("text a")
        h2 = cache._hash_query("text b")
        assert h1 != h2


# ---------------------------------------------------------------------------
# _cosine_similarity
# ---------------------------------------------------------------------------


class TestCosineSimilarity:
    def test_identical_vectors_return_1(self, cache):
        v = [1.0, 0.0, 0.0]
        assert abs(cache._cosine_similarity(v, v) - 1.0) < 1e-6

    def test_orthogonal_vectors_return_0(self, cache):
        v1 = [1.0, 0.0]
        v2 = [0.0, 1.0]
        assert abs(cache._cosine_similarity(v1, v2)) < 1e-6

    def test_opposite_vectors_return_minus_1(self, cache):
        v1 = [1.0, 0.0]
        v2 = [-1.0, 0.0]
        assert abs(cache._cosine_similarity(v1, v2) - (-1.0)) < 1e-6

    def test_zero_vector_returns_0(self, cache):
        v1 = [0.0, 0.0]
        v2 = [1.0, 0.0]
        assert cache._cosine_similarity(v1, v2) == 0.0

    def test_similarity_between_similar_vectors(self, cache):
        v1 = [0.6, 0.8]
        v2 = [0.7, 0.7]
        sim = cache._cosine_similarity(v1, v2)
        assert 0.9 < sim < 1.0


# ---------------------------------------------------------------------------
# _validate_cache_entry
# ---------------------------------------------------------------------------


class TestValidateCacheEntry:
    def test_valid_entry_returns_true(self, cache):
        entry = {
            "query_embedding": [0.1] * 1024,
            "response": {"answer": "yes"},
            "user_id": "user123",
            "timestamp": time.time(),
        }
        assert cache._validate_cache_entry(entry) is True

    def test_missing_query_embedding_returns_false(self, cache):
        entry = {"response": {}, "user_id": "u", "timestamp": 1.0}
        assert cache._validate_cache_entry(entry) is False

    def test_missing_response_returns_false(self, cache):
        entry = {"query_embedding": [], "user_id": "u", "timestamp": 1.0}
        assert cache._validate_cache_entry(entry) is False

    def test_missing_user_id_returns_false(self, cache):
        entry = {"query_embedding": [], "response": {}, "timestamp": 1.0}
        assert cache._validate_cache_entry(entry) is False

    def test_missing_timestamp_returns_false(self, cache):
        entry = {"query_embedding": [], "response": {}, "user_id": "u"}
        assert cache._validate_cache_entry(entry) is False


# ---------------------------------------------------------------------------
# check_exact_match_cache
# ---------------------------------------------------------------------------


class TestCheckExactMatchCache:
    def test_returns_cache_miss_when_no_entry(self, cache, mock_redis, mod):
        mock_redis.get.return_value = None
        uid = uuid4()
        result = cache.check_exact_match_cache("hello", uid)
        assert isinstance(result, mod.CacheMiss)

    def test_returns_cache_hit_when_valid_entry_exists(self, cache, mock_redis, mod):
        uid = uuid4()
        entry = {
            "query_embedding": [0.1] * 1024,
            "response": {"answer": "42"},
            "user_id": str(uid),
            "timestamp": time.time(),
            "hit_count": 0,
        }
        mock_redis.get.return_value = json.dumps(entry).encode()
        result = cache.check_exact_match_cache("hello", uid)
        assert isinstance(result, mod.CacheHit)
        assert result.response == {"answer": "42"}
        assert result.similarity == 1.0

    def test_returns_cache_miss_and_deletes_corrupted_entry(self, cache, mock_redis, mod):
        mock_redis.get.return_value = b"not valid json{"
        uid = uuid4()
        result = cache.check_exact_match_cache("query", uid)
        assert isinstance(result, mod.CacheMiss)
        mock_redis.delete.assert_called()

    def test_returns_cache_miss_on_redis_error(self, cache, mock_redis, mod):
        import redis

        mock_redis.get.side_effect = redis.RedisError("Connection refused")
        uid = uuid4()
        result = cache.check_exact_match_cache("query", uid)
        assert isinstance(result, mod.CacheMiss)

    def test_updates_hit_count_on_cache_hit(self, cache, mock_redis, mod):
        uid = uuid4()
        entry = {
            "query_embedding": [0.1] * 1024,
            "response": {"text": "answer"},
            "user_id": str(uid),
            "timestamp": time.time(),
            "hit_count": 5,
        }
        mock_redis.get.return_value = json.dumps(entry).encode()
        cache.check_exact_match_cache("query", uid)
        # setex should be called to update the hit count
        mock_redis.setex.assert_called()
        call_args = mock_redis.setex.call_args
        stored = json.loads(call_args[0][2])
        assert stored["hit_count"] == 6

    def test_deletes_entry_with_invalid_structure(self, cache, mock_redis, mod):
        uid = uuid4()
        # Entry missing required fields
        entry = {"query_embedding": [0.1] * 1024}
        mock_redis.get.return_value = json.dumps(entry).encode()
        result = cache.check_exact_match_cache("query", uid)
        assert isinstance(result, mod.CacheMiss)
        mock_redis.delete.assert_called()


# ---------------------------------------------------------------------------
# check_cache
# ---------------------------------------------------------------------------


class TestCheckCache:
    def test_raises_on_wrong_embedding_dimension(self, cache, mod):
        uid = uuid4()
        with pytest.raises(ValueError, match="1024-dimensional"):
            cache.check_cache([0.1] * 100, uid)

    def test_raises_on_invalid_threshold(self, cache, mod):
        uid = uuid4()
        embedding = _make_embedding()
        with pytest.raises(ValueError, match="Threshold must be between"):
            cache.check_cache(embedding, uid, threshold=1.5)

    def test_returns_cache_miss_when_no_entries(self, cache, mock_redis, mod):
        mock_redis.zrange.return_value = []
        uid = uuid4()
        embedding = _make_embedding()
        result = cache.check_cache(embedding, uid)
        assert isinstance(result, mod.CacheMiss)

    def test_returns_cache_miss_on_redis_error(self, cache, mock_redis, mod):
        import redis

        mock_redis.zrange.side_effect = redis.RedisError("Redis down")
        uid = uuid4()
        embedding = _make_embedding()
        result = cache.check_cache(embedding, uid)
        assert isinstance(result, mod.CacheMiss)

    def test_returns_cache_hit_when_similar_entry_exists(self, cache, mock_redis, mod):
        uid = uuid4()
        embedding = _make_embedding()
        entry_id = b"12345"
        entry = {
            "query_embedding": embedding,
            "response": {"answer": "cached"},
            "user_id": str(uid),
            "timestamp": time.time(),
            "hit_count": 0,
        }
        mock_redis.zrange.return_value = [entry_id]
        mock_redis.get.return_value = json.dumps(entry).encode()
        mock_redis.zcard.return_value = 1

        result = cache.check_cache(embedding, uid, threshold=0.9)
        assert isinstance(result, mod.CacheHit)
        assert result.response == {"answer": "cached"}

    def test_returns_cache_miss_when_below_threshold(self, cache, mock_redis, mod):
        uid = uuid4()
        # Query and cached embeddings are orthogonal (similarity = 0)
        query_emb = [1.0] + [0.0] * 1023
        cached_emb = [0.0, 1.0] + [0.0] * 1022
        # Normalize
        query_emb[0] = 1.0
        cached_emb[1] = 1.0

        entry_id = b"99999"
        entry = {
            "query_embedding": cached_emb,
            "response": {"answer": "far away"},
            "user_id": str(uid),
            "timestamp": time.time(),
            "hit_count": 0,
        }
        mock_redis.zrange.return_value = [entry_id]
        mock_redis.get.return_value = json.dumps(entry).encode()

        result = cache.check_cache(query_emb, uid, threshold=0.95)
        assert isinstance(result, mod.CacheMiss)

    def test_skips_entry_with_expired_data(self, cache, mock_redis, mod):
        uid = uuid4()
        embedding = _make_embedding()
        # Entry ID exists in sorted set but the actual data has expired (get returns None)
        mock_redis.zrange.return_value = [b"expired_id"]
        mock_redis.get.return_value = None

        result = cache.check_cache(embedding, uid)
        assert isinstance(result, mod.CacheMiss)
        # Should remove the expired ID from the sorted set
        mock_redis.zrem.assert_called()

    def test_handles_corrupted_json_in_entry(self, cache, mock_redis, mod):
        uid = uuid4()
        embedding = _make_embedding()
        mock_redis.zrange.return_value = [b"bad_entry"]
        mock_redis.get.return_value = b"not json {"

        result = cache.check_cache(embedding, uid)
        assert isinstance(result, mod.CacheMiss)


# ---------------------------------------------------------------------------
# store_cache
# ---------------------------------------------------------------------------


class TestStoreCache:
    def test_raises_on_wrong_embedding_dimension(self, cache, mod):
        uid = uuid4()
        with pytest.raises(ValueError, match="1024-dimensional"):
            cache.store_cache([0.1] * 10, {}, uid)

    def test_returns_entry_id_string(self, cache, mock_redis, mod):
        uid = uuid4()
        embedding = _make_embedding()
        mock_redis.zcard.return_value = 1
        result = cache.store_cache(embedding, {"answer": "yes"}, uid)
        assert isinstance(result, str)
        assert len(result) > 0

    def test_stores_entry_with_setex(self, cache, mock_redis, mod):
        uid = uuid4()
        embedding = _make_embedding()
        mock_redis.zcard.return_value = 1
        cache.store_cache(embedding, {"answer": "test"}, uid)
        mock_redis.setex.assert_called()

    def test_stores_entry_in_sorted_set(self, cache, mock_redis, mod):
        uid = uuid4()
        embedding = _make_embedding()
        mock_redis.zcard.return_value = 1
        cache.store_cache(embedding, {"answer": "test"}, uid)
        mock_redis.zadd.assert_called()

    def test_stores_exact_match_when_query_text_provided(self, cache, mock_redis, mod):
        uid = uuid4()
        embedding = _make_embedding()
        mock_redis.zcard.return_value = 1
        cache.store_cache(embedding, {"answer": "test"}, uid, query_text="what is X?")
        # setex should be called at least twice: once for entry, once for exact match
        assert mock_redis.setex.call_count >= 2

    def test_returns_empty_string_on_redis_error(self, cache, mock_redis, mod):
        import redis

        uid = uuid4()
        embedding = _make_embedding()
        mock_redis.setex.side_effect = redis.RedisError("Disk full")
        result = cache.store_cache(embedding, {}, uid)
        assert result == ""

    def test_evicts_oldest_entries_when_over_limit(self, cache, mock_redis, mod):
        uid = uuid4()
        embedding = _make_embedding()
        # Simulate overflow (over MAX_CACHE_SIZE)
        mock_redis.zcard.return_value = cache.MAX_CACHE_SIZE + 5
        mock_redis.zrange.return_value = [b"old_1", b"old_2", b"old_3", b"old_4", b"old_5"]
        cache.store_cache(embedding, {}, uid)
        mock_redis.zremrangebyrank.assert_called()

    def test_sets_expiry_on_sorted_set(self, cache, mock_redis, mod):
        uid = uuid4()
        embedding = _make_embedding()
        mock_redis.zcard.return_value = 1
        cache.store_cache(embedding, {}, uid)
        mock_redis.expire.assert_called()


# ---------------------------------------------------------------------------
# invalidate_user_cache
# ---------------------------------------------------------------------------


class TestInvalidateUserCache:
    def test_returns_count_of_deleted_entries(self, cache, mock_redis, mod):
        uid = uuid4()
        mock_redis.zrange.return_value = [b"e1", b"e2", b"e3"]
        mock_redis.delete.return_value = 1
        mock_redis.scan_iter.return_value = iter([])
        count = cache.invalidate_user_cache(uid)
        assert count == 3

    def test_deletes_sorted_set(self, cache, mock_redis, mod):
        uid = uuid4()
        mock_redis.zrange.return_value = []
        mock_redis.scan_iter.return_value = iter([])
        cache.invalidate_user_cache(uid)
        # delete called for the sorted set key
        mock_redis.delete.assert_called()

    def test_scans_and_deletes_exact_match_keys(self, cache, mock_redis, mod):
        uid = uuid4()
        mock_redis.zrange.return_value = []
        exact_keys = [b"cache:exact:abc:hash1", b"cache:exact:abc:hash2"]
        mock_redis.scan_iter.return_value = iter(exact_keys)
        mock_redis.delete.return_value = 1
        count = cache.invalidate_user_cache(uid)
        assert count == 2

    def test_returns_zero_when_no_entries(self, cache, mock_redis, mod):
        uid = uuid4()
        mock_redis.zrange.return_value = []
        mock_redis.delete.return_value = 0
        mock_redis.scan_iter.return_value = iter([])
        count = cache.invalidate_user_cache(uid)
        assert count == 0


# ---------------------------------------------------------------------------
# _delete_corrupted_entry
# ---------------------------------------------------------------------------


class TestDeleteCorruptedEntry:
    def test_calls_delete_on_entry_key(self, cache, mock_redis):
        uid = uuid4()
        entry_id = "corrupt123"
        entry_key = f"cache:{uid}:{entry_id}"
        cache_key = f"cache:{uid}"
        cache._delete_corrupted_entry(uid, entry_id, entry_key, cache_key)
        mock_redis.delete.assert_called_with(entry_key)

    def test_calls_zrem_to_remove_from_sorted_set(self, cache, mock_redis):
        uid = uuid4()
        entry_id = "corrupt123"
        entry_key = f"cache:{uid}:{entry_id}"
        cache_key = f"cache:{uid}"
        cache._delete_corrupted_entry(uid, entry_id, entry_key, cache_key)
        mock_redis.zrem.assert_called_with(cache_key, entry_id)


# ---------------------------------------------------------------------------
# get_cache_stats
# ---------------------------------------------------------------------------


class TestGetCacheStats:
    def test_returns_dict_with_expected_keys(self, cache, mock_redis, mod):
        uid = uuid4()
        mock_redis.zrange.return_value = []
        stats = cache.get_cache_stats(uid)
        assert "total_entries" in stats
        assert "total_hits" in stats
        assert "hit_rate" in stats
        assert "corrupted_entries" in stats

    def test_returns_zero_total_entries_when_empty(self, cache, mock_redis, mod):
        uid = uuid4()
        mock_redis.zrange.return_value = []
        stats = cache.get_cache_stats(uid)
        assert stats["total_entries"] == 0

    def test_accumulates_hit_counts(self, cache, mock_redis, mod):
        uid = uuid4()
        entry = {
            "query_embedding": [0.1] * 1024,
            "response": {},
            "user_id": str(uid),
            "timestamp": time.time(),
            "hit_count": 7,
        }
        mock_redis.zrange.return_value = [b"e1"]
        mock_redis.get.return_value = json.dumps(entry).encode()
        stats = cache.get_cache_stats(uid)
        assert stats["total_hits"] == 7

    def test_returns_error_key_on_redis_failure(self, cache, mock_redis, mod):
        import redis

        uid = uuid4()
        mock_redis.zrange.side_effect = redis.RedisError("down")
        stats = cache.get_cache_stats(uid)
        assert "error" in stats

    def test_counts_corrupted_entries(self, cache, mock_redis, mod):
        uid = uuid4()
        mock_redis.zrange.return_value = [b"bad_entry"]
        mock_redis.get.return_value = b"not json {"
        stats = cache.get_cache_stats(uid)
        assert stats["corrupted_entries"] == 1


# ---------------------------------------------------------------------------
# get_semantic_cache_manager singleton
# ---------------------------------------------------------------------------


class TestGetSemanticCacheManager:
    def test_returns_semantic_cache_manager_instance(self, mod, mock_redis):
        # Reset the singleton
        mod._semantic_cache_manager = None
        with patch.object(mod, "SemanticCacheManager") as mock_cls:
            instance = MagicMock()
            mock_cls.return_value = instance
            result = mod.get_semantic_cache_manager()
        assert result is instance
        mod._semantic_cache_manager = None

    def test_returns_same_instance_on_repeated_calls(self, mod, mock_redis):
        mod._semantic_cache_manager = None
        with patch.object(mod, "SemanticCacheManager") as mock_cls:
            instance = MagicMock()
            mock_cls.return_value = instance
            r1 = mod.get_semantic_cache_manager()
            r2 = mod.get_semantic_cache_manager()
        assert r1 is r2
        assert mock_cls.call_count == 1
        mod._semantic_cache_manager = None


# ---------------------------------------------------------------------------
# SemanticCacheManager __init__ — auto-create Redis paths (lines 79-100)
# ---------------------------------------------------------------------------


class TestSemanticCacheManagerInit:
    def test_creates_single_redis_instance_when_no_client_provided(self, mod):
        """When redis_client is None and use_cluster=False, creates redis.from_url client."""
        import importlib

        manager_mod = importlib.import_module("services.semantic_cache.manager")

        mock_secrets = MagicMock()
        mock_secrets.get_redis_config.return_value = {"url": "redis://localhost:6379/0"}

        mock_redis_from_url = MagicMock()

        with patch.object(manager_mod, "get_secrets_manager", return_value=mock_secrets):
            with patch.object(manager_mod.redis, "from_url", return_value=mock_redis_from_url):
                cache = mod.SemanticCacheManager(redis_client=None, use_cluster=False)

        assert cache.redis_client is mock_redis_from_url
        assert cache.use_cluster is False

    def test_creates_cluster_instance_when_use_cluster_is_true(self, mod):
        """When redis_client is None and use_cluster=True, creates RedisCluster."""
        import importlib

        manager_mod = importlib.import_module("services.semantic_cache.manager")

        mock_secrets = MagicMock()
        cluster_nodes = [
            {"host": "localhost", "port": 7001},
            {"host": "localhost", "port": 7002},
        ]
        mock_secrets.get_redis_config.return_value = {"cluster_nodes": cluster_nodes}

        mock_cluster_instance = MagicMock()

        with patch.object(manager_mod, "get_secrets_manager", return_value=mock_secrets):
            with patch.object(
                manager_mod, "RedisCluster", return_value=mock_cluster_instance
            ) as mock_cls:
                cache = mod.SemanticCacheManager(redis_client=None, use_cluster=True)

        assert cache.redis_client is mock_cluster_instance
        assert cache.use_cluster is True
        mock_cls.assert_called_once()

    def test_creates_cluster_with_default_nodes_when_config_has_none(self, mod):
        """Cluster mode uses default localhost:7001-7003 when config has no cluster_nodes."""
        import importlib

        manager_mod = importlib.import_module("services.semantic_cache.manager")

        mock_secrets = MagicMock()
        mock_secrets.get_redis_config.return_value = {}  # no cluster_nodes key

        mock_cluster_instance = MagicMock()

        with patch.object(manager_mod, "get_secrets_manager", return_value=mock_secrets):
            with patch.object(
                manager_mod, "RedisCluster", return_value=mock_cluster_instance
            ) as mock_cls:
                cache = mod.SemanticCacheManager(redis_client=None, use_cluster=True)

        call_kwargs = mock_cls.call_args[1]
        startup_nodes = call_kwargs["startup_nodes"]
        assert len(startup_nodes) == 3
        assert startup_nodes[0]["port"] == 7001

    def test_uses_provided_redis_client_directly(self, mod):
        """Passing a client directly skips the init logic."""
        provided = MagicMock()
        cache = mod.SemanticCacheManager(redis_client=provided)
        assert cache.redis_client is provided


# ---------------------------------------------------------------------------
# check_cache — additional error paths (lines 307-312, 318-323, 328-334, 340-344, 373-381)
# ---------------------------------------------------------------------------


class TestCheckCacheErrorPaths:
    def test_skips_entry_with_invalid_structure(self, cache, mock_redis, mod):
        """Entry missing required fields is deleted and skipped."""
        uid = uuid4()
        embedding = _make_embedding()
        # Entry missing 'timestamp' field — fails _validate_cache_entry
        bad_entry = {
            "query_embedding": embedding,
            "response": {"answer": "x"},
            "user_id": str(uid),
            # no timestamp
        }
        mock_redis.zrange.return_value = [b"entry1"]
        mock_redis.get.return_value = json.dumps(bad_entry).encode()

        result = cache.check_cache(embedding, uid)
        assert isinstance(result, mod.CacheMiss)
        # _delete_corrupted_entry should be called
        mock_redis.delete.assert_called()

    def test_skips_entry_with_wrong_embedding_dimension(self, cache, mock_redis, mod):
        """Entry with embedding != 1024 dims is deleted and skipped."""
        uid = uuid4()
        query_emb = _make_embedding()
        # Entry has wrong dim embedding
        bad_entry = {
            "query_embedding": [0.1] * 512,  # wrong dim
            "response": {"answer": "x"},
            "user_id": str(uid),
            "timestamp": time.time(),
        }
        mock_redis.zrange.return_value = [b"entry1"]
        mock_redis.get.return_value = json.dumps(bad_entry).encode()

        result = cache.check_cache(query_emb, uid)
        assert isinstance(result, mod.CacheMiss)

    def test_skips_entry_when_similarity_calculation_raises(self, cache, mock_redis, mod):
        """If _cosine_similarity raises, entry is deleted and iteration continues."""
        uid = uuid4()
        embedding = _make_embedding()
        valid_entry = {
            "query_embedding": embedding,
            "response": {"answer": "cached"},
            "user_id": str(uid),
            "timestamp": time.time(),
            "hit_count": 0,
        }
        mock_redis.zrange.return_value = [b"entry1"]
        mock_redis.get.return_value = json.dumps(valid_entry).encode()

        with patch.object(cache, "_cosine_similarity", side_effect=ValueError("bad math")):
            result = cache.check_cache(embedding, uid)

        assert isinstance(result, mod.CacheMiss)

    def test_handles_unexpected_exception_per_entry(self, cache, mock_redis, mod):
        """Catch-all except on entry processing: logs and continues."""
        uid = uuid4()
        embedding = _make_embedding()
        # First entry raises unexpectedly (e.g. decode error on entry_id)
        # We simulate it by making get() raise on first call then return None
        mock_redis.zrange.return_value = [b"entry1", b"entry2"]
        mock_redis.get.side_effect = [Exception("unexpected"), None]

        result = cache.check_cache(embedding, uid)
        assert isinstance(result, mod.CacheMiss)

    def test_returns_cache_miss_when_best_entry_disappears_before_update(
        self, cache, mock_redis, mod
    ):
        """Best entry evicted between similarity scan and the hit-update read."""
        uid = uuid4()
        embedding = _make_embedding()
        valid_entry = {
            "query_embedding": embedding,
            "response": {"answer": "cached"},
            "user_id": str(uid),
            "timestamp": time.time(),
            "hit_count": 0,
        }
        # First get (scan loop) succeeds; second get (hit update) returns None
        mock_redis.zrange.return_value = [b"entry1"]
        mock_redis.get.side_effect = [json.dumps(valid_entry).encode(), None]
        mock_redis.zcard.return_value = 1

        result = cache.check_cache(embedding, uid, threshold=0.0)
        # Entry vanished before we could update → treat as miss
        assert isinstance(result, mod.CacheMiss)

    def test_returns_cache_miss_when_hit_update_raises_redis_error(self, cache, mock_redis, mod):
        """RedisError during hit-count update → return CacheMiss gracefully."""
        import redis as redis_lib

        uid = uuid4()
        embedding = _make_embedding()
        valid_entry = {
            "query_embedding": embedding,
            "response": {"answer": "cached"},
            "user_id": str(uid),
            "timestamp": time.time(),
            "hit_count": 0,
        }
        mock_redis.zrange.return_value = [b"entry1"]
        # First get succeeds (scan), second get also succeeds but setex raises
        mock_redis.get.return_value = json.dumps(valid_entry).encode()
        mock_redis.setex.side_effect = redis_lib.RedisError("write failed")
        mock_redis.zcard.return_value = 1

        result = cache.check_cache(embedding, uid, threshold=0.0)
        assert isinstance(result, mod.CacheMiss)


# ---------------------------------------------------------------------------
# store_cache — unexpected exception path (lines 477-479)
# ---------------------------------------------------------------------------


class TestStoreCacheUnexpectedError:
    def test_returns_empty_string_on_unexpected_exception(self, cache, mock_redis, mod):
        """Non-Redis exceptions are caught and '' returned."""
        uid = uuid4()
        embedding = _make_embedding()
        mock_redis.setex.side_effect = RuntimeError("disk on fire")

        result = cache.store_cache(embedding, {}, uid)
        assert result == ""


# ---------------------------------------------------------------------------
# invalidate_user_cache — cluster path (lines 517-519) and RedisError (525-526)
# ---------------------------------------------------------------------------


class TestInvalidateUserCacheCluster:
    def test_cluster_mode_also_scans_exact_match_keys(self, mod, mock_redis):
        """use_cluster=True should still call scan_iter and delete matches."""
        cluster_cache = mod.SemanticCacheManager(redis_client=mock_redis, use_cluster=True)
        uid = uuid4()
        mock_redis.zrange.return_value = []
        exact_keys = [b"cache:exact:abc:hash1"]
        mock_redis.scan_iter.return_value = iter(exact_keys)
        mock_redis.delete.return_value = 1

        count = cluster_cache.invalidate_user_cache(uid)
        assert count == 1

    def test_handles_redis_error_during_exact_match_scan(self, cache, mock_redis, mod):
        """RedisError in scan_iter → logs error, returns partial count."""
        import redis as redis_lib

        uid = uuid4()
        mock_redis.zrange.return_value = []
        mock_redis.scan_iter.side_effect = redis_lib.RedisError("scan failed")

        # Should not raise; may return 0
        count = cache.invalidate_user_cache(uid)
        assert isinstance(count, int)


# ---------------------------------------------------------------------------
# _delete_corrupted_entry — RedisError path (lines 573-574)
# ---------------------------------------------------------------------------


class TestDeleteCorruptedEntryRedisError:
    def test_handles_redis_error_during_delete(self, cache, mock_redis):
        """RedisError in delete/zrem is caught and logged without re-raise."""
        import redis as redis_lib

        uid = uuid4()
        entry_id = "bad_entry"
        entry_key = f"cache:{uid}:{entry_id}"
        cache_key = f"cache:{uid}"

        mock_redis.delete.side_effect = redis_lib.RedisError("delete failed")

        # Should not raise
        cache._delete_corrupted_entry(uid, entry_id, entry_key, cache_key)
