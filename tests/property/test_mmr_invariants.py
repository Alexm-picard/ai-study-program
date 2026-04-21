"""Property-based tests for MMR reranking invariants.

Verified invariants:
  1. Output size <= min(k, len(input))
  2. No duplicate chunk_ids in output
  3. When k=1, the single result is the highest-similarity chunk
  4. All output chunks are drawn from the input set
  5. Empty input returns empty output
"""

from uuid import uuid4

from hypothesis import given
from hypothesis import strategies as st

from services.rag.mmr import rerank_chunks_mmr


def _chunk(similarity: float, content: str = "test"):
    return {
        "chunk_id": str(uuid4()),
        "document_id": str(uuid4()),
        "content": content,
        "chunk_index": 0,
        "similarity": similarity,
        "metadata": {},
    }


chunk_strategy = st.fixed_dictionaries(
    {
        "chunk_id": st.uuids().map(str),
        "document_id": st.uuids().map(str),
        "content": st.text(min_size=1, max_size=200),
        "chunk_index": st.integers(min_value=0, max_value=100),
        "similarity": st.floats(min_value=0.0, max_value=1.0, allow_nan=False),
        "metadata": st.just({}),
    }
)


@given(
    chunks=st.lists(chunk_strategy, min_size=0, max_size=20),
    k=st.integers(min_value=1, max_value=10),
)
def test_output_size_bounded_by_k_and_input(chunks, k):
    result = rerank_chunks_mmr(chunks, rerank_top_k=k)
    assert len(result) <= min(k, len(chunks))


@given(
    chunks=st.lists(chunk_strategy, min_size=0, max_size=20),
    k=st.integers(min_value=1, max_value=10),
)
def test_no_duplicate_chunk_ids(chunks, k):
    result = rerank_chunks_mmr(chunks, rerank_top_k=k)
    ids = [c["chunk_id"] for c in result]
    assert len(ids) == len(set(ids))


@given(
    chunks=st.lists(chunk_strategy, min_size=2, max_size=20),
)
def test_k1_returns_highest_similarity(chunks):
    result = rerank_chunks_mmr(chunks, rerank_top_k=1)
    assert len(result) == 1
    max_sim = max(c["similarity"] for c in chunks)
    assert result[0]["similarity"] == max_sim


@given(
    chunks=st.lists(chunk_strategy, min_size=0, max_size=20),
    k=st.integers(min_value=1, max_value=10),
)
def test_all_outputs_are_from_input(chunks, k):
    input_ids = {c["chunk_id"] for c in chunks}
    result = rerank_chunks_mmr(chunks, rerank_top_k=k)
    for c in result:
        assert c["chunk_id"] in input_ids


def test_empty_input_returns_empty():
    assert rerank_chunks_mmr([]) == []
