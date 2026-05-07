"""Test that query expansion batches embedding calls instead of issuing N.

Previously ``expand_query`` called ``generate_single_embedding`` once per
rephrase, producing an O(N) outbound call count and duplicated retry /
circuit-breaker overhead. This regression-level test asserts that the
batched ``generate_embeddings`` path is used exactly once per expansion.
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from services.rag.expansion import ExpansionCache, expand_query


class _FakeEmbedded:
    """Mimics workers.embeddings.EmbeddedChunk just enough for the caller."""

    def __init__(self, embedding: list[float]) -> None:
        self.embedding = embedding


@pytest.mark.asyncio
async def test_expand_query_uses_batched_embedding_call():
    # LLM returns two rephrases separated by newlines.
    llm = MagicMock()
    llm.generate_response = AsyncMock(
        # Each rephrase must have >= 5 words to survive the filter.
        return_value=(
            "What does the process of photosynthesis produce?\n"
            "How exactly does photosynthesis release oxygen?"
        )
    )

    # Embedding generator mock: count calls to verify only ONE batch roundtrip.
    embedding_gen = MagicMock()
    embedding_gen.generate_single_embedding = MagicMock(
        side_effect=AssertionError("expand_query must batch — not call generate_single_embedding")
    )
    embedding_gen.generate_embeddings = MagicMock(
        return_value=[_FakeEmbedded([0.1] * 1024), _FakeEmbedded([0.2] * 1024)]
    )

    cache = ExpansionCache()
    result = await expand_query("What is photosynthesis?", llm, embedding_gen, cache)

    assert len(result) == 2
    embedding_gen.generate_embeddings.assert_called_once()
    # Batch argument should contain both rephrases, packaged as chunk dicts.
    batch_arg = embedding_gen.generate_embeddings.call_args[0][0]
    assert len(batch_arg) == 2
    assert all("content" in item and "chunk_index" in item for item in batch_arg)


@pytest.mark.asyncio
async def test_expand_query_returns_empty_when_llm_has_no_rephrases():
    llm = MagicMock()
    # LLM echoes the exact question (filtered out) and a short fragment
    # (filtered by the >= 5 word rule).
    llm.generate_response = AsyncMock(return_value="What is photosynthesis?\nshort")

    embedding_gen = MagicMock()
    cache = ExpansionCache()
    result = await expand_query("What is photosynthesis?", llm, embedding_gen, cache)

    assert result == []
    embedding_gen.generate_embeddings.assert_not_called()


@pytest.mark.asyncio
async def test_expand_query_caches_result():
    llm = MagicMock()
    llm.generate_response = AsyncMock(
        return_value="First longer rephrase here please\nSecond different rephrase right now"
    )
    embedding_gen = MagicMock()
    embedding_gen.generate_embeddings = MagicMock(
        return_value=[_FakeEmbedded([0.1] * 1024), _FakeEmbedded([0.2] * 1024)]
    )
    cache = ExpansionCache()

    # Two calls with the same question → second comes from cache, no new
    # embedding/LLM call.
    await expand_query("What is mitosis in detail?", llm, embedding_gen, cache)
    await expand_query("What is mitosis in detail?", llm, embedding_gen, cache)

    assert llm.generate_response.call_count == 1
    assert embedding_gen.generate_embeddings.call_count == 1
    assert cache.hit_count == 1


@pytest.mark.asyncio
async def test_expand_query_handles_llm_timeout():
    async def _slow(*_a, **_kw):
        await asyncio.sleep(5)
        return "too late"

    llm = MagicMock()
    llm.generate_response = _slow

    embedding_gen = MagicMock()
    cache = ExpansionCache()
    result = await expand_query("What is X?", llm, embedding_gen, cache)

    assert result == []
    embedding_gen.generate_embeddings.assert_not_called()
