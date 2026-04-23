"""
Vector similarity search service using pgvector.

This module provides vector similarity search functionality with cosine similarity,
user-scoped filtering for data isolation, and HNSW indexing for performance.
"""

import math
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from services.pgvector_utils import parse_embedding_text


def _format_pgvector_literal(embedding: list[float]) -> str:
    """Serialize a float vector into pgvector literal form.

    Rejects non-finite components so a NaN/Inf leaking out of an
    embedding call cannot produce invalid SQL or surprising ordering.
    """
    for value in embedding:
        if not math.isfinite(value):
            raise ValueError(
                "Embedding contains a non-finite value (NaN or Inf); "
                "refusing to build pgvector literal"
            )
    return f"[{','.join(map(str, embedding))}]"


class VectorSearchResult:
    """Result from vector similarity search."""

    def __init__(
        self,
        chunk_id: UUID,
        document_id: UUID,
        user_id: UUID,
        content: str,
        chunk_index: int,
        similarity: float,
        chunk_metadata: dict | None = None,
        embedding: list[float] | None = None,
    ):
        self.chunk_id = chunk_id
        self.document_id = document_id
        self.user_id = user_id
        self.content = content
        self.chunk_index = chunk_index
        self.similarity = similarity
        self.chunk_metadata = chunk_metadata or {}
        self.embedding = embedding

    def __repr__(self):
        return f"<VectorSearchResult(chunk_id={self.chunk_id}, similarity={self.similarity:.3f})>"


def vector_search(
    query_embedding: list[float],
    user_id: UUID,
    db: Session,
    top_k: int = 10,
    similarity_threshold: float = 0.7,
    document_id: UUID | None = None,
) -> list[VectorSearchResult]:
    """
    Execute vector similarity search with user-scoped filtering.

    Optimized for partitioned chunks table with efficient query plans.

    Args:
        query_embedding: 1024-dimensional query embedding vector
        user_id: User ID for data isolation
        db: Database session
        top_k: Maximum number of results to return (default: 10)
        similarity_threshold: Minimum cosine similarity threshold (default: 0.7)
        document_id: Optional document ID to scope search to specific document

    Returns:
        List of VectorSearchResult objects sorted by similarity (descending)

    Preconditions:
        - query_embedding is 1024-dimensional vector
        - top_k > 0
        - similarity_threshold is between 0.0 and 1.0
        - User has at least one document with chunks

    Postconditions:
        - Returns at most top_k chunks
        - All returned chunks have similarity >= similarity_threshold
        - Chunks are sorted by similarity descending
        - All chunks belong to user_id (data isolation)
    """
    # Validate inputs
    if len(query_embedding) != 1024:
        raise ValueError(f"Query embedding must be 1024-dimensional, got {len(query_embedding)}")

    if top_k <= 0:
        raise ValueError(f"top_k must be positive, got {top_k}")

    if not 0.0 <= similarity_threshold <= 1.0:
        raise ValueError(
            f"similarity_threshold must be between 0.0 and 1.0, got {similarity_threshold}"
        )

    # Execute pgvector similarity search with user filtering
    # Using cosine distance operator <=> which returns 1 - cosine_similarity
    # So similarity = 1 - distance
    #
    # Optimized query plan:
    # 1. Partition pruning: user_id filter leverages hash partitioning
    # 2. Index scan: HNSW index on embedding for fast ANN search
    # 3. Composite index: user_id + document_id for document-scoped queries
    # CTE computes the distance operator once per row, then the outer query
    # filters and reorders using the pre-computed value — no double evaluation.
    if document_id:
        query = text(
            """
            WITH distances AS (
                SELECT
                    chunk_id, document_id, user_id, content,
                    chunk_index, chunk_metadata, embedding,
                    (embedding <=> :query_embedding) AS dist
                FROM chunks
                WHERE user_id = :user_id
                    AND document_id = :document_id
                    AND embedding IS NOT NULL
            )
            SELECT
                chunk_id, document_id, user_id, content,
                chunk_index, chunk_metadata,
                embedding::text AS embedding_text,
                1 - dist AS similarity
            FROM distances
            WHERE 1 - dist >= :similarity_threshold
            ORDER BY dist
            LIMIT :top_k
        """
        )
        params = {
            "query_embedding": _format_pgvector_literal(query_embedding),
            "user_id": str(user_id),
            "document_id": str(document_id),
            "similarity_threshold": similarity_threshold,
            "top_k": top_k,
        }
    else:
        query = text(
            """
            WITH distances AS (
                SELECT
                    chunk_id, document_id, user_id, content,
                    chunk_index, chunk_metadata, embedding,
                    (embedding <=> :query_embedding) AS dist
                FROM chunks
                WHERE user_id = :user_id
                    AND embedding IS NOT NULL
            )
            SELECT
                chunk_id, document_id, user_id, content,
                chunk_index, chunk_metadata,
                embedding::text AS embedding_text,
                1 - dist AS similarity
            FROM distances
            WHERE 1 - dist >= :similarity_threshold
            ORDER BY dist
            LIMIT :top_k
        """
        )
        params = {
            "query_embedding": _format_pgvector_literal(query_embedding),
            "user_id": str(user_id),
            "similarity_threshold": similarity_threshold,
            "top_k": top_k,
        }

    results = db.execute(query, params).fetchall()

    # Convert results to VectorSearchResult objects
    search_results = []
    for row in results:
        embedding = parse_embedding_text(
            row.embedding_text if hasattr(row, "embedding_text") else None
        )

        search_results.append(
            VectorSearchResult(
                chunk_id=row.chunk_id,
                document_id=row.document_id,
                user_id=row.user_id,
                content=row.content,
                chunk_index=row.chunk_index,
                similarity=float(row.similarity),
                chunk_metadata=row.chunk_metadata,
                embedding=embedding,
            )
        )

    return search_results


def vector_search_multi(
    query_embeddings: list[list[float]],
    user_id: UUID,
    db: Session,
    top_k: int = 10,
    similarity_threshold: float = 0.7,
    document_id: UUID | None = None,
) -> list[VectorSearchResult]:
    """Single-round-trip vector search over multiple query embeddings.

    For query-expansion where the original question is rewritten into N
    paraphrases, this returns the top_k chunks ranked by the *minimum*
    (best) cosine distance across all N+1 query vectors in a single SQL
    query. Compared to calling :func:`vector_search` once per variant, this
    trades N+1 round-trips for 1 and lets the planner prune partitions once.

    If ``query_embeddings`` has a single element, this is equivalent to
    :func:`vector_search`.
    """
    if not query_embeddings:
        raise ValueError("query_embeddings must contain at least one vector")
    for emb in query_embeddings:
        if len(emb) != 1024:
            raise ValueError(f"All query embeddings must be 1024-dimensional, got {len(emb)}")
    if top_k <= 0:
        raise ValueError(f"top_k must be positive, got {top_k}")
    if not 0.0 <= similarity_threshold <= 1.0:
        raise ValueError(
            f"similarity_threshold must be between 0.0 and 1.0, got {similarity_threshold}"
        )

    if len(query_embeddings) == 1:
        return vector_search(
            query_embeddings[0],
            user_id,
            db,
            top_k=top_k,
            similarity_threshold=similarity_threshold,
            document_id=document_id,
        )

    # Build ``LEAST(embedding <=> :q0, embedding <=> :q1, ...)`` distance.
    # The *only* interpolated pieces below are:
    #   - distance_terms: built from ``range(len(query_embeddings))`` — the
    #     variable portion is just an integer index producing fixed parameter
    #     names like ``:query_embedding_0``. No user input ever reaches the
    #     string itself.
    #   - document_clause: one of two literal strings chosen by a bool.
    # Every actual *value* (user_id, document_id, embeddings, threshold, top_k)
    # is passed as a bound parameter via ``:name`` placeholders below. The
    # resulting SQL is fully parameterized; the f-string is just a way to
    # generate the right *shape* of query for a variable embedding count.
    distance_terms = ", ".join(
        f"embedding <=> :query_embedding_{i}" for i in range(len(query_embeddings))
    )
    distance_expr = f"LEAST({distance_terms})"

    document_clause = "AND document_id = :document_id" if document_id else ""

    sql = f"""
        WITH distances AS (
            SELECT
                chunk_id, document_id, user_id, content,
                chunk_index, chunk_metadata, embedding,
                {distance_expr} AS dist
            FROM chunks
            WHERE user_id = :user_id
                {document_clause}
                AND embedding IS NOT NULL
        )
        SELECT
            chunk_id, document_id, user_id, content,
            chunk_index, chunk_metadata,
            embedding::text AS embedding_text,
            1 - dist AS similarity
        FROM distances
        WHERE 1 - dist >= :similarity_threshold
        ORDER BY dist
        LIMIT :top_k
    """  # noqa: S608  # nosec B608 - see safety note above: interpolated parts are code-controlled

    params: dict = {
        "user_id": str(user_id),
        "similarity_threshold": similarity_threshold,
        "top_k": top_k,
    }
    if document_id:
        params["document_id"] = str(document_id)
    for i, emb in enumerate(query_embeddings):
        params[f"query_embedding_{i}"] = _format_pgvector_literal(emb)

    # nosemgrep: python.sqlalchemy.security.audit.avoid-sqlalchemy-text.avoid-sqlalchemy-text
    rows = db.execute(text(sql), params).fetchall()

    search_results = []
    for row in rows:
        embedding = parse_embedding_text(
            row.embedding_text if hasattr(row, "embedding_text") else None
        )
        search_results.append(
            VectorSearchResult(
                chunk_id=row.chunk_id,
                document_id=row.document_id,
                user_id=row.user_id,
                content=row.content,
                chunk_index=row.chunk_index,
                similarity=float(row.similarity),
                chunk_metadata=row.chunk_metadata,
                embedding=embedding,
            )
        )
    return search_results


# Re-exports for scripts that import admin helpers from this module.
from services.vector_search_admin import (  # noqa: E402,F401
    create_hnsw_index,
    create_user_index,
    get_partition_info,
    get_query_plan,
    get_user_chunk_stats,
    optimize_table_statistics,
    refresh_query_stats,
)
