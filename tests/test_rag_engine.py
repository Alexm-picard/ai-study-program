"""
Unit tests for services/rag_engine.py — RAGQueryEngine.

External dependencies (pgvector, embedding generator, LLM service, semantic
cache) are all mocked so the pure Python logic (MMR reranking, prompt
construction, confidence calculation, cache serialization) is exercised
without hitting real services.
"""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

_STUB_USER_ID = str(uuid.UUID("00000000-0000-0000-0000-000000000001"))

from services.rag import (
    ChunkReference,
    RAGQueryEngine,
    RAGResponse,
    TutoringMode,
    get_rag_engine,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


class _CacheMiss:
    """Simple non-MagicMock cache miss sentinel."""

    is_hit = False


@pytest.fixture
def engine():
    """
    Return a RAGQueryEngine with all external dependencies mocked.
    Resets the singleton so tests are isolated.

    Note: CacheHit in services.semantic_cache is stubbed as MagicMock in
    conftest.  To avoid isinstance(obj, MagicMock) always returning True
    for MagicMock() instances, the default cache mock returns _CacheMiss()
    (a plain object that is NOT a MagicMock instance).
    """
    import services.rag as rag_mod

    original = rag_mod._rag_engine_instance
    rag_mod._rag_engine_instance = None

    mock_embedding_gen = MagicMock()
    mock_embedding_gen.generate_single_embedding.return_value = [0.1] * 1024

    mock_cache = MagicMock()
    mock_cache.check_exact_match_cache.return_value = _CacheMiss()
    mock_cache.check_cache.return_value = _CacheMiss()
    mock_cache.store_cache.return_value = "entry-id"

    mock_llm = MagicMock()
    mock_llm.generate_response = AsyncMock(return_value="LLM answer")
    mock_llm.extract_follow_up_questions.return_value = ["Follow-up 1?"]
    mock_llm.generate_flashcards = AsyncMock(return_value=[{"question": "Q?", "answer": "A."}])

    with (
        patch("services.rag.engine.get_embedding_generator", return_value=mock_embedding_gen),
        patch("services.rag.engine.get_semantic_cache_manager", return_value=mock_cache),
        patch("services.rag.engine.get_llm_service", return_value=mock_llm),
    ):
        e = RAGQueryEngine()
        e.embedding_generator = mock_embedding_gen
        e.cache_manager = mock_cache
        e.llm_service = mock_llm

    yield e

    rag_mod._rag_engine_instance = original


def _make_pgvector_result(chunk_id, similarity, content="chunk content", doc_id=None):
    """Build a mock VectorSearchResult-like dict for testing."""
    import uuid

    result = MagicMock()
    result.chunk_id = uuid.uuid4()
    result.document_id = uuid.uuid4()
    result.content = content
    result.chunk_index = 0
    result.similarity = similarity
    result.chunk_metadata = {}
    return result


def _make_search_dict(chunk_id, similarity, content="chunk content", doc_id="doc-1"):
    """Build a search result dict as returned by _pgvector_search."""
    return {
        "chunk_id": chunk_id,
        "document_id": doc_id,
        "content": content,
        "chunk_index": 0,
        "similarity": similarity,
        "metadata": {},
    }


# ---------------------------------------------------------------------------
# query — input validation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_raises_when_question_is_empty(engine):
    mock_db = MagicMock()
    with pytest.raises(ValueError, match="non-empty"):
        await engine.query("", user_id="user-stub", db=mock_db)


@pytest.mark.asyncio
async def test_query_raises_when_question_exceeds_1000_chars(engine):
    mock_db = MagicMock()
    with pytest.raises(ValueError, match="1000"):
        await engine.query("x" * 1001, user_id="user-stub", db=mock_db)


# ---------------------------------------------------------------------------
# query — exact cache hit path
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_returns_cached_response_on_exact_match(engine):
    """
    The CacheHit class in services.semantic_cache is stubbed as MagicMock in
    conftest.  The engine's rag_engine.py imports CacheHit from that stub so
    isinstance(result, CacheHit) == isinstance(result, MagicMock).  We use
    the real CacheHit imported in rag_engine to ensure the isinstance check works.
    """
    from services.semantic_cache import CacheHit

    cached_data = {
        "answer": "Cached answer",
        "source_chunks": [],
        "follow_up_questions": ["Q?"],
        "generated_flashcards": [],
        "confidence": 0.9,
    }
    mock_hit = CacheHit(response=cached_data, similarity=1.0)
    engine.cache_manager.check_exact_match_cache.return_value = mock_hit

    mock_db = MagicMock()
    response = await engine.query("What is Python?", user_id=_STUB_USER_ID, db=mock_db)

    assert response.answer == "Cached answer"
    assert response.cached is True


# ---------------------------------------------------------------------------
# query — semantic cache hit path
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_returns_semantic_cache_response(engine):
    """
    Semantic cache hit path: exact match misses, semantic match succeeds.
    """
    from services.semantic_cache import CacheHit

    cached_data = {
        "answer": "Semantic cached answer",
        "source_chunks": [],
        "follow_up_questions": [],
        "generated_flashcards": [],
        "confidence": 0.85,
    }

    class _CacheMiss:
        is_hit = False

    engine.cache_manager.check_exact_match_cache.return_value = _CacheMiss()
    engine.cache_manager.check_cache.return_value = CacheHit(response=cached_data, similarity=0.97)

    mock_db = MagicMock()
    response = await engine.query("What is Python?", user_id=_STUB_USER_ID, db=mock_db)

    assert response.answer == "Semantic cached answer"
    assert response.cached is True


# ---------------------------------------------------------------------------
# query — no results from pgvector
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_returns_no_info_response_when_pgvector_empty(engine):
    import uuid

    mock_db = MagicMock()
    valid_user_id = str(uuid.uuid4())
    with patch("services.rag.engine.vector_search_multi", return_value=[]):
        response = await engine.query("What is Python?", user_id=valid_user_id, db=mock_db)

    assert "don't have enough information" in response.answer
    assert response.confidence == 0.0
    assert response.source_chunks == []


# ---------------------------------------------------------------------------
# query — full pipeline with pgvector results
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_runs_full_pipeline_when_pgvector_has_results(engine):
    import uuid

    result1 = _make_pgvector_result("chunk-1", 0.9, "Python is a language")
    result2 = _make_pgvector_result("chunk-2", 0.8, "FastAPI is a web framework")

    engine.llm_service.generate_response = AsyncMock(return_value="Full answer")
    mock_db = MagicMock()
    valid_user_id = str(uuid.uuid4())

    with patch("services.rag.engine.vector_search_multi", return_value=[result1, result2]):
        response = await engine.query("What is Python?", user_id=valid_user_id, db=mock_db)

    assert response.answer == "Full answer"
    assert len(response.source_chunks) >= 1
    assert response.cached is False


@pytest.mark.asyncio
async def test_query_caches_response_after_llm_call(engine):
    import uuid

    result1 = _make_pgvector_result("chunk-1", 0.9)
    engine.llm_service.generate_response = AsyncMock(return_value="Answer")
    mock_db = MagicMock()
    valid_user_id = str(uuid.uuid4())

    with patch("services.rag.engine.vector_search_multi", return_value=[result1]):
        await engine.query("What is Python?", user_id=valid_user_id, db=mock_db)

    assert engine.cache_manager.store_cache.called


@pytest.mark.asyncio
async def test_query_skips_cache_when_conversation_history_provided(engine):
    import uuid

    mock_db = MagicMock()
    history = [{"role": "user", "content": "prev"}, {"role": "assistant", "content": "ans"}]
    valid_user_id = str(uuid.uuid4())

    with patch("services.rag.engine.vector_search_multi", return_value=[]):
        await engine.query(
            "Follow-up?", user_id=valid_user_id, db=mock_db, conversation_history=history
        )

    # Cache should NOT have been checked
    engine.cache_manager.check_exact_match_cache.assert_not_called()
    engine.cache_manager.check_cache.assert_not_called()


# ---------------------------------------------------------------------------
# _pgvector_search
# ---------------------------------------------------------------------------


def test_pgvector_search_calls_vector_search_with_user_id(engine):
    import uuid

    user_uuid = uuid.uuid4()
    mock_db = MagicMock()
    with patch("services.rag.engine.vector_search", return_value=[]) as mock_vs:
        engine._pgvector_search([0.1] * 1024, str(user_uuid), mock_db)
    mock_vs.assert_called_once()
    call_kwargs = mock_vs.call_args[1]
    assert call_kwargs["user_id"] == user_uuid


def test_pgvector_search_adds_document_id_filter_when_provided(engine):
    import uuid

    user_uuid = uuid.uuid4()
    doc_uuid = uuid.uuid4()
    mock_db = MagicMock()
    with patch("services.rag.engine.vector_search", return_value=[]) as mock_vs:
        engine._pgvector_search([0.1] * 1024, str(user_uuid), mock_db, document_id=str(doc_uuid))
    call_kwargs = mock_vs.call_args[1]
    assert call_kwargs["document_id"] == doc_uuid


def test_pgvector_search_returns_empty_on_invalid_user_id(engine):
    mock_db = MagicMock()
    results = engine._pgvector_search([0.1] * 1024, "not-a-uuid", mock_db)
    assert results == []


def test_pgvector_search_returns_empty_when_no_matches(engine):
    import uuid

    mock_db = MagicMock()
    with patch("services.rag.engine.vector_search", return_value=[]):
        results = engine._pgvector_search([0.1] * 1024, str(uuid.uuid4()), mock_db)
    assert results == []


# ---------------------------------------------------------------------------
# _rerank_chunks_mmr
# ---------------------------------------------------------------------------


def test_rerank_chunks_mmr_returns_empty_for_empty_input(engine):
    assert engine._rerank_chunks_mmr([]) == []


def test_rerank_chunks_mmr_respects_rerank_top_k(engine):
    engine.rerank_top_k = 3
    chunks = [
        {"chunk_id": f"c{i}", "similarity": 0.9 - i * 0.05, "content": f"chunk {i}"}
        for i in range(10)
    ]
    result = engine._rerank_chunks_mmr(chunks)
    assert len(result) <= 3


def test_rerank_chunks_mmr_first_selection_is_highest_similarity(engine):
    chunks = [
        {"chunk_id": "low", "similarity": 0.7, "content": "low sim content"},
        {"chunk_id": "high", "similarity": 0.95, "content": "high sim content"},
        {"chunk_id": "mid", "similarity": 0.8, "content": "mid sim content"},
    ]
    result = engine._rerank_chunks_mmr(chunks)
    assert result[0]["chunk_id"] == "high"


def test_rerank_chunks_mmr_selects_diverse_chunks(engine):
    engine.rerank_top_k = 2
    # Two nearly identical chunks and one different
    chunks = [
        {"chunk_id": "a", "similarity": 0.9, "content": "python is great python"},
        {"chunk_id": "b", "similarity": 0.85, "content": "python is great python"},  # duplicate
        {
            "chunk_id": "c",
            "similarity": 0.80,
            "content": "fastapi web framework async",
        },  # different
    ]
    result = engine._rerank_chunks_mmr(chunks)
    # MMR should prefer 'a' (highest sim) then 'c' (most different from 'a')
    chunk_ids = [r["chunk_id"] for r in result]
    assert "a" in chunk_ids
    assert len(chunk_ids) == 2


# ---------------------------------------------------------------------------
# _calculate_confidence
# ---------------------------------------------------------------------------


def test_calculate_confidence_returns_zero_for_empty(engine):
    assert engine._calculate_confidence([]) == 0.0


def test_calculate_confidence_averages_top_3(engine):
    chunks = [
        {"similarity": 0.9},
        {"similarity": 0.8},
        {"similarity": 0.7},
        {"similarity": 0.6},  # should be excluded
    ]
    conf = engine._calculate_confidence(chunks)
    expected = (0.9 + 0.8 + 0.7) / 3
    assert conf == pytest.approx(expected)


def test_calculate_confidence_uses_fewer_than_3_if_available(engine):
    chunks = [{"similarity": 0.9}, {"similarity": 0.8}]
    conf = engine._calculate_confidence(chunks)
    assert conf == pytest.approx((0.9 + 0.8) / 2)


# ---------------------------------------------------------------------------
# construct_prompt
# ---------------------------------------------------------------------------


def _make_chunk(content="Chunk content"):
    return ChunkReference(
        chunk_id="c1",
        document_id="d1",
        content=content,
        chunk_index=0,
        similarity=0.9,
        metadata={},
    )


def test_construct_prompt_returns_tuple(engine):
    result = engine.construct_prompt("Q?", [_make_chunk()], TutoringMode.DIRECT_EXPLANATION)
    assert isinstance(result, tuple)
    assert len(result) == 2


def test_construct_prompt_socratic_questioning(engine):
    system, user = engine.construct_prompt(
        "What is Python?", [_make_chunk()], TutoringMode.SOCRATIC_QUESTIONING
    )
    assert "Socratic" in system
    assert "What is Python?" in user


def test_construct_prompt_direct_explanation(engine):
    system, user = engine.construct_prompt(
        "Explain X", [_make_chunk()], TutoringMode.DIRECT_EXPLANATION
    )
    assert "explanation" in system.lower() or "explain" in system.lower()
    assert "Explain X" in user


def test_construct_prompt_active_recall(engine):
    system, user = engine.construct_prompt("Recall?", [_make_chunk()], TutoringMode.ACTIVE_RECALL)
    assert "recall" in system.lower()
    assert "Recall?" in user


def test_construct_prompt_flashcard_generation(engine):
    system, user = engine.construct_prompt(
        "Make cards", [_make_chunk()], TutoringMode.FLASHCARD_GENERATION
    )
    assert "flashcard" in system.lower()
    assert "key concepts" in user.lower()


def test_construct_prompt_includes_all_chunk_content(engine):
    chunks = [_make_chunk("First content"), _make_chunk("Second content")]
    _, user = engine.construct_prompt("Q?", chunks, TutoringMode.DIRECT_EXPLANATION)
    assert "First content" in user
    assert "Second content" in user


def test_construct_prompt_handles_empty_chunks(engine):
    system, user = engine.construct_prompt("Q?", [], TutoringMode.DIRECT_EXPLANATION)
    assert isinstance(system, str)
    assert isinstance(user, str)


def test_construct_prompt_else_branch_for_unknown_mode(engine):
    """The else branch is reached when mode is not a recognised enum member."""

    class _FakeMode(str):
        pass

    fake_mode = _FakeMode("unknown_mode")
    system, user = engine.construct_prompt("Q?", [_make_chunk("ctx")], fake_mode)
    assert "helpful tutor" in system.lower()
    assert "clear explanation" in user.lower()


# ---------------------------------------------------------------------------
# _build_response_from_cache
# ---------------------------------------------------------------------------


def test_build_response_from_cache_returns_rag_response(engine):
    data = {
        "answer": "Cached",
        "source_chunks": [],
        "follow_up_questions": ["Q?"],
        "generated_flashcards": [{"question": "Q", "answer": "A"}],
        "confidence": 0.8,
    }
    response = engine._build_response_from_cache(data)
    assert isinstance(response, RAGResponse)
    assert response.answer == "Cached"
    assert response.cached is True
    assert response.confidence == 0.8


def test_build_response_from_cache_deserializes_source_chunks(engine):
    data = {
        "answer": "ans",
        "source_chunks": [
            {
                "chunk_id": "c1",
                "document_id": "d1",
                "content": "text",
                "chunk_index": 0,
                "similarity": 0.9,
                "metadata": {},
            }
        ],
        "follow_up_questions": [],
        "generated_flashcards": [],
        "confidence": 0.5,
    }
    response = engine._build_response_from_cache(data)
    assert len(response.source_chunks) == 1
    assert response.source_chunks[0].chunk_id == "c1"


# ---------------------------------------------------------------------------
# get_rag_engine singleton
# ---------------------------------------------------------------------------


def test_get_rag_engine_returns_same_instance():
    import services.rag as rag_mod

    original = rag_mod._rag_engine_instance
    rag_mod._rag_engine_instance = None
    try:
        e1 = get_rag_engine()
        e2 = get_rag_engine()
        assert e1 is e2
    finally:
        rag_mod._rag_engine_instance = original
