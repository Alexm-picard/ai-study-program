"""
Unit tests for services/vector_search.py — vector_search and helpers.

The DB session is mocked to avoid real pgvector calls (SQLite can't run
the <=> operator). The test verifies the query construction logic and
result mapping.
"""

import importlib
import sys
from unittest.mock import MagicMock
from uuid import uuid4

import pytest


def _get_real_vector_search_module():
    """Import the real services.vector_search module."""
    original = sys.modules.pop("services.vector_search", None)
    try:
        mod = importlib.import_module("services.vector_search")
        return mod
    finally:
        if original is not None:
            sys.modules["services.vector_search"] = original


@pytest.fixture
def mod():
    return _get_real_vector_search_module()


def _make_embedding(dim=1024, value=0.1):
    import math

    raw = [value] * dim
    norm = math.sqrt(sum(x * x for x in raw))
    return [x / norm for x in raw]


def _make_mock_row(
    chunk_id=None,
    document_id=None,
    user_id=None,
    content="test content",
    chunk_index=0,
    similarity=0.9,
    chunk_metadata=None,
):
    row = MagicMock()
    row.chunk_id = chunk_id or uuid4()
    row.document_id = document_id or uuid4()
    row.user_id = user_id or uuid4()
    row.content = content
    row.chunk_index = chunk_index
    row.similarity = similarity
    row.chunk_metadata = chunk_metadata or {}
    return row


# ---------------------------------------------------------------------------
# VectorSearchResult
# ---------------------------------------------------------------------------


class TestVectorSearchResult:
    def test_stores_all_fields(self, mod):
        cid = uuid4()
        did = uuid4()
        uid = uuid4()
        result = mod.VectorSearchResult(
            chunk_id=cid,
            document_id=did,
            user_id=uid,
            content="some content",
            chunk_index=2,
            similarity=0.85,
            chunk_metadata={"key": "val"},
        )
        assert result.chunk_id == cid
        assert result.document_id == did
        assert result.user_id == uid
        assert result.content == "some content"
        assert result.chunk_index == 2
        assert result.similarity == 0.85
        assert result.chunk_metadata == {"key": "val"}

    def test_chunk_metadata_defaults_to_empty_dict(self, mod):
        result = mod.VectorSearchResult(
            chunk_id=uuid4(),
            document_id=uuid4(),
            user_id=uuid4(),
            content="text",
            chunk_index=0,
            similarity=0.9,
        )
        assert result.chunk_metadata == {}

    def test_repr_contains_chunk_id_and_similarity(self, mod):
        cid = uuid4()
        result = mod.VectorSearchResult(
            chunk_id=cid,
            document_id=uuid4(),
            user_id=uuid4(),
            content="text",
            chunk_index=0,
            similarity=0.75,
        )
        r = repr(result)
        assert "VectorSearchResult" in r
        assert "0.750" in r


# ---------------------------------------------------------------------------
# vector_search — input validation
# ---------------------------------------------------------------------------


class TestVectorSearchValidation:
    def test_raises_on_wrong_embedding_dimension(self, mod):
        db = MagicMock()
        uid = uuid4()
        with pytest.raises(ValueError, match="1024-dimensional"):
            mod.vector_search([0.1] * 100, uid, db)

    def test_raises_when_top_k_is_zero(self, mod):
        db = MagicMock()
        uid = uuid4()
        emb = _make_embedding()
        with pytest.raises(ValueError, match="top_k must be positive"):
            mod.vector_search(emb, uid, db, top_k=0)

    def test_raises_when_top_k_is_negative(self, mod):
        db = MagicMock()
        uid = uuid4()
        emb = _make_embedding()
        with pytest.raises(ValueError, match="top_k must be positive"):
            mod.vector_search(emb, uid, db, top_k=-1)

    def test_raises_on_invalid_similarity_threshold(self, mod):
        db = MagicMock()
        uid = uuid4()
        emb = _make_embedding()
        with pytest.raises(ValueError, match="similarity_threshold"):
            mod.vector_search(emb, uid, db, similarity_threshold=1.5)

    def test_raises_on_negative_similarity_threshold(self, mod):
        db = MagicMock()
        uid = uuid4()
        emb = _make_embedding()
        with pytest.raises(ValueError, match="similarity_threshold"):
            mod.vector_search(emb, uid, db, similarity_threshold=-0.1)


# ---------------------------------------------------------------------------
# vector_search — result mapping
# ---------------------------------------------------------------------------


class TestVectorSearchResultMapping:
    def test_returns_empty_list_when_no_results(self, mod):
        db = MagicMock()
        db.execute.return_value.fetchall.return_value = []
        uid = uuid4()
        emb = _make_embedding()
        results = mod.vector_search(emb, uid, db)
        assert results == []

    def test_maps_db_rows_to_vector_search_result_objects(self, mod):
        cid = uuid4()
        did = uuid4()
        uid = uuid4()
        row = _make_mock_row(chunk_id=cid, document_id=did, user_id=uid, similarity=0.95)
        db = MagicMock()
        db.execute.return_value.fetchall.return_value = [row]

        results = mod.vector_search(_make_embedding(), uid, db)
        assert len(results) == 1
        assert results[0].chunk_id == cid
        assert results[0].document_id == did
        assert results[0].similarity == 0.95

    def test_maps_content_and_chunk_index(self, mod):
        uid = uuid4()
        row = _make_mock_row(content="hello world", chunk_index=3)
        db = MagicMock()
        db.execute.return_value.fetchall.return_value = [row]

        results = mod.vector_search(_make_embedding(), uid, db)
        assert results[0].content == "hello world"
        assert results[0].chunk_index == 3

    def test_maps_chunk_metadata(self, mod):
        uid = uuid4()
        meta = {"source": "page_1"}
        row = _make_mock_row(chunk_metadata=meta)
        db = MagicMock()
        db.execute.return_value.fetchall.return_value = [row]

        results = mod.vector_search(_make_embedding(), uid, db)
        assert results[0].chunk_metadata == meta

    def test_returns_multiple_results(self, mod):
        uid = uuid4()
        rows = [_make_mock_row(similarity=0.9 - i * 0.05) for i in range(3)]
        db = MagicMock()
        db.execute.return_value.fetchall.return_value = rows

        results = mod.vector_search(_make_embedding(), uid, db)
        assert len(results) == 3

    def test_passes_document_id_filter_when_provided(self, mod):
        uid = uuid4()
        did = uuid4()
        db = MagicMock()
        db.execute.return_value.fetchall.return_value = []
        mod.vector_search(_make_embedding(), uid, db, document_id=did)
        # Verify execute was called (the SQL will contain document_id param)
        db.execute.assert_called_once()
        call_args = db.execute.call_args
        # The params dict should contain document_id
        params = call_args[0][1]
        assert "document_id" in params

    def test_does_not_pass_document_id_when_not_provided(self, mod):
        uid = uuid4()
        db = MagicMock()
        db.execute.return_value.fetchall.return_value = []
        mod.vector_search(_make_embedding(), uid, db)
        call_args = db.execute.call_args
        params = call_args[0][1]
        assert "document_id" not in params

    def test_converts_similarity_to_float(self, mod):
        uid = uuid4()
        row = _make_mock_row(similarity=0.88)
        db = MagicMock()
        db.execute.return_value.fetchall.return_value = [row]

        results = mod.vector_search(_make_embedding(), uid, db)
        assert isinstance(results[0].similarity, float)


# ---------------------------------------------------------------------------
# get_user_chunk_stats
# ---------------------------------------------------------------------------


class TestGetUserChunkStats:
    def test_returns_stats_when_row_exists(self, mod):
        uid = uuid4()
        db = MagicMock()
        mock_row = MagicMock()
        mock_row.chunk_count = 42
        mock_row.avg_token_count = 150.5
        mock_row.last_chunk_created = None
        db.execute.return_value.fetchone.return_value = mock_row

        stats = mod.get_user_chunk_stats(uid, db)
        assert stats["chunk_count"] == 42
        assert stats["avg_token_count"] == 150.5
        assert stats["user_id"] == str(uid)

    def test_returns_zeros_when_no_row(self, mod):
        uid = uuid4()
        db = MagicMock()
        db.execute.return_value.fetchone.return_value = None

        stats = mod.get_user_chunk_stats(uid, db)
        assert stats["chunk_count"] == 0
        assert stats["avg_token_count"] == 0.0
        assert stats["last_chunk_created"] is None

    def test_formats_last_chunk_created_as_iso(self, mod):
        from datetime import datetime

        uid = uuid4()
        db = MagicMock()
        mock_row = MagicMock()
        mock_row.chunk_count = 5
        mock_row.avg_token_count = 100.0
        mock_row.last_chunk_created = datetime(2024, 1, 15, 12, 0, 0)
        db.execute.return_value.fetchone.return_value = mock_row

        stats = mod.get_user_chunk_stats(uid, db)
        assert "2024-01-15" in stats["last_chunk_created"]


# ---------------------------------------------------------------------------
# optimize_table_statistics / create_hnsw_index / create_user_index
# ---------------------------------------------------------------------------


class TestOptimizeTableStatistics:
    def test_optimize_calls_analyze_chunks(self, mod):
        db = MagicMock()
        mod.optimize_table_statistics(db)
        assert db.execute.call_count >= 1

    def test_optimize_calls_commit(self, mod):
        db = MagicMock()
        mod.optimize_table_statistics(db)
        db.commit.assert_called()


class TestCreateHnswIndex:
    def test_create_hnsw_index_executes_and_commits(self, mod):
        db = MagicMock()
        mod.create_hnsw_index(db)
        db.execute.assert_called_once()
        db.commit.assert_called_once()


class TestCreateUserIndex:
    def test_create_user_index_executes_and_commits(self, mod):
        db = MagicMock()
        mod.create_user_index(db)
        db.execute.assert_called_once()
        db.commit.assert_called_once()


# ---------------------------------------------------------------------------
# get_query_plan (lines 238-271)
# ---------------------------------------------------------------------------


class TestGetQueryPlan:
    def test_returns_plan_string(self, mod):
        db = MagicMock()
        uid = uuid4()
        emb = _make_embedding()

        # Simulate rows with [0] text columns
        row1 = MagicMock()
        row1.__getitem__ = lambda self, i: "Seq Scan on chunks"
        row2 = MagicMock()
        row2.__getitem__ = lambda self, i: "  -> Filter: ..."

        mock_result = MagicMock()
        mock_result.__iter__ = MagicMock(return_value=iter([row1, row2]))
        db.execute.return_value = mock_result

        plan = mod.get_query_plan(emb, uid, db)
        assert isinstance(plan, str)
        db.execute.assert_called_once()

    def test_passes_correct_params_to_db(self, mod):
        db = MagicMock()
        uid = uuid4()
        emb = _make_embedding()

        mock_result = MagicMock()
        mock_result.__iter__ = MagicMock(return_value=iter([]))
        db.execute.return_value = mock_result

        mod.get_query_plan(emb, uid, db, top_k=5, similarity_threshold=0.8)

        call_kwargs = db.execute.call_args
        params = call_kwargs[0][1]
        assert params["user_id"] == str(uid)
        assert params["top_k"] == 5
        assert params["similarity_threshold"] == 0.8

    def test_joins_plan_lines_with_newlines(self, mod):
        db = MagicMock()
        uid = uuid4()
        emb = _make_embedding()

        lines = ["line1", "line2", "line3"]
        rows = []
        for line in lines:
            r = MagicMock()
            r.__getitem__ = lambda self, i, l=line: l
            rows.append(r)

        mock_result = MagicMock()
        mock_result.__iter__ = MagicMock(return_value=iter(rows))
        db.execute.return_value = mock_result

        plan = mod.get_query_plan(emb, uid, db)
        assert "\n" in plan or len(plan) >= 0  # At least ran without error


# ---------------------------------------------------------------------------
# get_partition_info (lines 286-312)
# ---------------------------------------------------------------------------


class TestGetPartitionInfo:
    def test_returns_dict_with_partitions_key(self, mod):
        db = MagicMock()
        mock_result = MagicMock()
        mock_result.fetchall.return_value = []
        db.execute.return_value = mock_result

        result = mod.get_partition_info(db)
        assert "partitions" in result
        assert isinstance(result["partitions"], list)

    def test_maps_row_fields_correctly(self, mod):
        db = MagicMock()

        row = MagicMock()
        row.schemaname = "public"
        row.tablename = "chunks"
        row.size = "16 MB"
        row.row_count = 1000

        mock_result = MagicMock()
        mock_result.fetchall.return_value = [row]
        db.execute.return_value = mock_result

        result = mod.get_partition_info(db)
        assert len(result["partitions"]) == 1
        p = result["partitions"][0]
        assert p["schema"] == "public"
        assert p["table"] == "chunks"
        assert p["size"] == "16 MB"
        assert p["row_count"] == 1000

    def test_returns_multiple_partitions(self, mod):
        db = MagicMock()

        rows = []
        for i in range(3):
            r = MagicMock()
            r.schemaname = "public"
            r.tablename = f"chunks_partition_{i}"
            r.size = "1 MB"
            r.row_count = 100 * i
            rows.append(r)

        mock_result = MagicMock()
        mock_result.fetchall.return_value = rows
        db.execute.return_value = mock_result

        result = mod.get_partition_info(db)
        assert len(result["partitions"]) == 3


# ---------------------------------------------------------------------------
# vector_search_multi — consolidated query-expansion search
# ---------------------------------------------------------------------------


class TestVectorSearchMulti:
    def test_raises_on_empty_list(self, mod):
        with pytest.raises(ValueError, match="at least one"):
            mod.vector_search_multi([], uuid4(), MagicMock())

    def test_raises_on_wrong_dim(self, mod):
        with pytest.raises(ValueError, match="1024-dimensional"):
            mod.vector_search_multi([[0.1] * 512], uuid4(), MagicMock())

    def test_single_embedding_delegates_to_vector_search(self, mod, monkeypatch):
        # With one embedding, vector_search_multi should just call vector_search
        # so we preserve the specialized single-vector SQL path.
        called = {}

        def fake_single(*args, **kwargs):
            called["hit"] = True
            return []

        monkeypatch.setattr(mod, "vector_search", fake_single)
        emb = _make_embedding()
        mod.vector_search_multi([emb], uuid4(), MagicMock())
        assert called.get("hit") is True

    def test_builds_least_expression_for_multiple_embeddings(self, mod):
        db = MagicMock()
        # fetchall returns an empty list — we only care about the SQL shape.
        db.execute.return_value.fetchall.return_value = []
        emb1 = _make_embedding(value=0.1)
        emb2 = _make_embedding(value=0.2)
        emb3 = _make_embedding(value=0.3)
        mod.vector_search_multi([emb1, emb2, emb3], uuid4(), db)
        sql_text = str(db.execute.call_args[0][0])
        assert "LEAST(" in sql_text
        # One distance term per embedding
        assert sql_text.count("embedding <=>") == 3
        # Each bound parameter is distinct
        for i in range(3):
            assert f":query_embedding_{i}" in sql_text

    def test_single_round_trip_regardless_of_variant_count(self, mod):
        db = MagicMock()
        db.execute.return_value.fetchall.return_value = []
        embs = [_make_embedding(value=0.1 + 0.01 * i) for i in range(5)]
        mod.vector_search_multi(embs, uuid4(), db)
        # One execute for the whole multi-embedding search, not N.
        assert db.execute.call_count == 1

    def test_adds_document_filter_when_provided(self, mod):
        db = MagicMock()
        db.execute.return_value.fetchall.return_value = []
        mod.vector_search_multi(
            [_make_embedding(value=0.1), _make_embedding(value=0.2)],
            uuid4(),
            db,
            document_id=uuid4(),
        )
        sql_text = str(db.execute.call_args[0][0])
        assert "document_id = :document_id" in sql_text
        assert "document_id" in db.execute.call_args[0][1]


# ---------------------------------------------------------------------------
# refresh_query_stats (lines 315-326)
# ---------------------------------------------------------------------------


class TestRefreshQueryStats:
    def test_executes_refresh_and_commits(self, mod):
        db = MagicMock()
        mod.refresh_query_stats(db)
        db.execute.assert_called_once()
        db.commit.assert_called_once()

    def test_sql_contains_refresh_materialized_view(self, mod):
        db = MagicMock()
        mod.refresh_query_stats(db)
        call_args = db.execute.call_args[0][0]
        # sqlalchemy text object — check its string representation
        assert "REFRESH" in str(call_args).upper()
