"""Cache result types and low-level helpers."""

from typing import Any

import numpy as np


class CacheHit:
    """Successful cache lookup."""

    def __init__(self, response: dict[str, Any], similarity: float):
        self.response = response
        self.similarity = similarity
        self.is_hit = True

    def __repr__(self) -> str:
        return f"<CacheHit(similarity={self.similarity:.3f})>"


class CacheMiss:
    """Failed cache lookup."""

    def __init__(self) -> None:
        self.is_hit = False

    def __repr__(self) -> str:
        return "<CacheMiss>"


def cosine_similarity(vec1: list[float], vec2: list[float]) -> float:
    """Return cosine similarity in [-1, 1]; 0.0 when either vector is zero-length."""
    v1, v2 = np.array(vec1), np.array(vec2)
    n1, n2 = np.linalg.norm(v1), np.linalg.norm(v2)
    if n1 == 0 or n2 == 0:
        return 0.0
    return float(np.dot(v1, v2) / (n1 * n2))


def validate_cache_entry(entry: dict[str, Any]) -> bool:
    """Sanity-check a deserialised Redis cache entry has the required fields."""
    return all(f in entry for f in ("query_embedding", "response", "user_id", "timestamp"))
