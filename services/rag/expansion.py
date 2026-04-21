"""Query expansion with LRU cache."""

import asyncio
import logging
import re
from typing import Any, Optional

logger = logging.getLogger(__name__)

_MAX_CACHE = 500


class ExpansionCache:
    """LRU cache mapping normalized question → list of expansion embeddings."""

    def __init__(self, max_size: int = _MAX_CACHE) -> None:
        self._cache: dict[str, list[list[float]]] = {}
        self._order: list[str] = []
        self._max = max_size
        self._hits = 0
        self._misses = 0

    @staticmethod
    def normalize(question: str) -> str:
        return re.sub(r"\s+", " ", question.lower().strip())

    def get(self, key: str) -> Optional[list[list[float]]]:
        if key in self._cache:
            self._order.remove(key)
            self._order.append(key)
            self._hits += 1
            return self._cache[key]
        self._misses += 1
        return None

    def put(self, key: str, value: list[list[float]]) -> None:
        if key in self._cache:
            self._order.remove(key)
        elif len(self._cache) >= self._max:
            lru = self._order.pop(0)
            del self._cache[lru]
        self._cache[key] = value
        self._order.append(key)

    @property
    def hit_count(self) -> int:
        return self._hits

    @property
    def miss_count(self) -> int:
        return self._misses


async def expand_query(
    question: str,
    llm_service: Any,
    embedding_generator: Any,
    cache: ExpansionCache,
) -> list[list[float]]:
    """Generate 2 alternative phrasings and return their embeddings.

    Falls back to [] on timeout (>2 s) or any error so the primary retrieval
    path is never blocked.
    """
    cache_key = cache.normalize(question)
    cached = cache.get(cache_key)
    if cached is not None:
        total = cache.hit_count + cache.miss_count
        rate = cache.hit_count / total * 100 if total else 0.0
        logger.debug(
            "Expansion cache HIT for %r (hit rate %.1f%% over %d queries)",
            question[:60],
            rate,
            total,
        )
        return cached

    try:
        prompt = (
            "Rephrase the following question in 2 different ways. "
            "Output ONLY the two rephrased questions, one per line, "
            "with no numbering or extra text.\n\n"
            f"Question: {question}"
        )
        raw = await asyncio.wait_for(
            llm_service.generate_response(
                prompt,
                system_prompt="You are a query rewriter. Output only the rephrased questions.",
            ),
            timeout=2.0,
        )
        lines = [ln.strip() for ln in raw.strip().splitlines() if ln.strip()]
        rephrases = [
            ln for ln in lines[:2] if ln.lower() != question.lower() and len(ln.split()) >= 5
        ]
        if not rephrases:
            cache.put(cache_key, [])
            return []

        embeddings = [embedding_generator.generate_single_embedding(r) for r in rephrases]
        cache.put(cache_key, embeddings)
        logger.debug(
            "Expansion cache MISS for %r — cached %d embeddings", question[:60], len(embeddings)
        )
        return embeddings

    except asyncio.TimeoutError:
        logger.warning("Query expansion timed out after 2s for %r — skipping", question[:60])
        cache.put(cache_key, [])
        return []
    except Exception as exc:
        logger.warning("Query expansion failed (non-fatal): %s", exc)
        return []
