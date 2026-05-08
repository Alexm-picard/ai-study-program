"""Benchmark the MMR re-ranker over realistic chunk set sizes.

MMR (``services/rag/mmr.py``) runs on every RAG query that hits the
database — it's the only step between vector search results and prompt
construction. The NumPy implementation is O(k * n) over the top-k pick
loop with pairwise cosine sims batched. A regression here shows up
directly in p95 user-facing latency.
"""

import random

import pytest

from services.rag.mmr import rerank_chunks_mmr


def _make_chunk(i: int, dim: int = 1024) -> dict:
    """Build a fake chunk with a random unit-norm embedding vector."""
    # Deterministic per-index so benchmarks are reproducible across runs.
    # ``random.Random`` is intentional here — this is a synthetic embedding
    # generator for a benchmark, not security-sensitive code.
    rng = random.Random(i)  # noqa: S311
    vec = [rng.uniform(-1.0, 1.0) for _ in range(dim)]
    return {
        "chunk_id": f"c{i}",
        "document_id": f"d{i // 10}",
        "content": f"chunk content {i} " * 20,
        "chunk_index": i,
        "similarity": 0.9 - (i / 200.0),  # descending so MMR has work to do
        "metadata": {},
        "embedding": vec,
    }


@pytest.fixture(scope="module")
def chunks_100() -> list[dict]:
    return [_make_chunk(i) for i in range(100)]


@pytest.fixture(scope="module")
def chunks_20() -> list[dict]:
    return [_make_chunk(i) for i in range(20)]


def test_mmr_rerank_top5_from_20(benchmark, chunks_20) -> None:
    """Typical-case: 20 vector-search candidates → top 5. Warm cache hit path."""
    result = benchmark(rerank_chunks_mmr, chunks_20, 5)
    assert len(result) == 5


def test_mmr_rerank_top10_from_100(benchmark, chunks_100) -> None:
    """Stress case: 100 candidates → top 10. Query-expansion path."""
    result = benchmark(rerank_chunks_mmr, chunks_100, 10)
    assert len(result) == 10


def test_mmr_rerank_empty_list(benchmark) -> None:
    """Empty-input fast path — the scheduler short-circuits."""
    result = benchmark(rerank_chunks_mmr, [], 5)
    assert result == []
