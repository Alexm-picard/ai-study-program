"""Semantic cache sub-package."""

from .manager import SemanticCacheManager  # noqa: F401
from .types import CacheHit, CacheMiss  # noqa: F401

_instance: "SemanticCacheManager | None" = None


def get_semantic_cache_manager(ttl: int = 3600, use_cluster: bool = False) -> SemanticCacheManager:
    global _instance
    if _instance is None:
        _instance = SemanticCacheManager(ttl=ttl, use_cluster=use_cluster)
    return _instance


__all__ = ["CacheHit", "CacheMiss", "SemanticCacheManager", "get_semantic_cache_manager"]
