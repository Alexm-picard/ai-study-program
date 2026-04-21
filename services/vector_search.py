"""
Vector similarity search service using pgvector.

This module provides vector similarity search functionality with cosine similarity,
user-scoped filtering for data isolation, and HNSW indexing for performance.
"""

from typing import Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from services.pgvector_utils import parse_embedding_text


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
        chunk_metadata: Optional[dict] = None,
        embedding: Optional[list[float]] = None,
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
    document_id: Optional[UUID] = None,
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
            "query_embedding": f"[{','.join(map(str, query_embedding))}]",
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
            "query_embedding": f"[{','.join(map(str, query_embedding))}]",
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
