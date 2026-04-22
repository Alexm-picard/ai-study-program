"""Integration test: vector similarity search against a real Postgres/pgvector DB.

Inserts 5 chunks with hand-crafted embeddings, queries with a known vector, and
asserts the ranking order matches expected cosine similarity. This is the one
code path SQLite cannot test because pgvector's <=> operator is Postgres-only.
"""

import math
import uuid

import pytest
from sqlalchemy import text

pytestmark = pytest.mark.integration


def _cosine_sim(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    mag_a = math.sqrt(sum(x * x for x in a))
    mag_b = math.sqrt(sum(x * x for x in b))
    if mag_a == 0 or mag_b == 0:
        return 0.0
    return dot / (mag_a * mag_b)


def _unit(v: list[float]) -> list[float]:
    mag = math.sqrt(sum(x * x for x in v))
    return [x / mag for x in v]


DIMS = 1024


def _make_embedding(hot_dims: dict[int, float]) -> list[float]:
    v = [0.0] * DIMS
    for dim, val in hot_dims.items():
        v[dim] = val
    return _unit(v)


@pytest.fixture
def seeded_chunks(pg_session):
    """Insert a user and 5 chunks with distinct embeddings, yield (user_id, chunk_ids)."""
    user_id = uuid.uuid4()

    pg_session.execute(
        text(
            "INSERT INTO users (user_id, email, subscription_tier, storage_used, storage_limit)"
            " VALUES (:uid, :email, 'FREE', 0, 104857600)"
        ),
        {"uid": str(user_id), "email": f"vstest-{user_id}@example.com"},
    )

    embeddings = [
        _make_embedding({0: 1.0}),  # strongly in dim 0
        _make_embedding({1: 1.0}),  # strongly in dim 1
        _make_embedding({2: 1.0}),  # strongly in dim 2
        _make_embedding({0: 0.9, 1: 0.1}),  # mostly dim 0
        _make_embedding({3: 1.0}),  # strongly in dim 3
    ]

    chunk_ids = []
    for i, emb in enumerate(embeddings):
        chunk_id = uuid.uuid4()
        doc_id = uuid.uuid4()

        pg_session.execute(
            text(
                "INSERT INTO documents (document_id, user_id, title, file_type,"
                " storage_uri, file_size, processing_status, created_at)"
                " VALUES (:did, :uid, 'test.txt', 'TXT', 's3://test/test.txt',"
                " 100, 'COMPLETED', NOW())"
            ),
            {"did": str(doc_id), "uid": str(user_id)},
        )
        pg_session.execute(
            text(
                "INSERT INTO chunks (chunk_id, document_id, user_id, content,"
                " chunk_index, token_count, embedding, created_at)"
                " VALUES (:cid, :did, :uid, :content, :idx, 0,"
                " CAST(:emb AS vector), NOW())"
            ),
            {
                "cid": str(chunk_id),
                "did": str(doc_id),
                "uid": str(user_id),
                "content": f"chunk content {i}",
                "idx": i,
                "emb": str(emb),
            },
        )
        chunk_ids.append(chunk_id)

    pg_session.commit()
    yield user_id, chunk_ids


def test_vector_search_returns_results_in_cosine_order(pg_session, seeded_chunks):
    """Chunks closest to the query vector rank first."""
    user_id, chunk_ids = seeded_chunks

    # Query vector strongly in dim 0 — chunk 0 and chunk 3 should rank first
    query = _make_embedding({0: 1.0})
    query_str = str(query)

    rows = pg_session.execute(
        text(
            "WITH distances AS ("
            "  SELECT chunk_id, (embedding <=> CAST(:q AS vector)) AS dist"
            "  FROM chunks"
            "  WHERE user_id = :uid"
            ")"
            " SELECT chunk_id, 1 - dist AS similarity"
            " FROM distances"
            " ORDER BY dist"
            " LIMIT 5"
        ),
        {"q": query_str, "uid": str(user_id)},
    ).fetchall()

    assert len(rows) == 5
    similarities = [float(r.similarity) for r in rows]

    # Must be strictly non-increasing
    for i in range(len(similarities) - 1):
        assert (
            similarities[i] >= similarities[i + 1]
        ), f"similarity[{i}]={similarities[i]} < similarity[{i+1}]={similarities[i+1]}"

    # Top result must be the dim-0 chunk (chunk 0)
    top_chunk_id = uuid.UUID(str(rows[0].chunk_id))
    assert top_chunk_id == chunk_ids[0], f"Expected chunk_ids[0] at rank 1, got {top_chunk_id}"

    # Chunk 3 (dim 0 + dim 1) should rank second
    second_chunk_id = uuid.UUID(str(rows[1].chunk_id))
    assert (
        second_chunk_id == chunk_ids[3]
    ), f"Expected chunk_ids[3] at rank 2, got {second_chunk_id}"


def test_vector_search_similarity_threshold_filters_low_results(pg_session, seeded_chunks):
    """Results below the similarity threshold are excluded."""
    user_id, _ = seeded_chunks

    query = _make_embedding({0: 1.0})

    rows = pg_session.execute(
        text(
            "WITH distances AS ("
            "  SELECT chunk_id, (embedding <=> CAST(:q AS vector)) AS dist"
            "  FROM chunks WHERE user_id = :uid"
            ")"
            " SELECT chunk_id, 1 - dist AS similarity"
            " FROM distances"
            " WHERE 1 - dist >= 0.95"
            " ORDER BY dist"
        ),
        {"q": str(query), "uid": str(user_id)},
    ).fetchall()

    # Chunk 0 (pure dim-0, similarity 1.0) and chunk 3 (0.9 dim-0 + 0.1 dim-1,
    # similarity ≈ 0.994) both clear the 0.95 bar. The other three chunks live
    # in different dims and are far below threshold.
    assert len(rows) == 2
    for row in rows:
        assert float(row.similarity) >= 0.95
