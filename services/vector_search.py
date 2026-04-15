"""
Vector similarity search service using pgvector.

This module provides vector similarity search functionality with cosine similarity,
user-scoped filtering for data isolation, and HNSW indexing for performance.
"""

from typing import List, Optional
from uuid import UUID
from sqlalchemy import text
from sqlalchemy.orm import Session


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
        embedding: Optional[List[float]] = None,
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
    query_embedding: List[float],
    user_id: UUID,
    db: Session,
    top_k: int = 10,
    similarity_threshold: float = 0.7,
    document_id: Optional[UUID] = None,
) -> List[VectorSearchResult]:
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
    if document_id:
        query = text(
            """
            SELECT
                chunk_id,
                document_id,
                user_id,
                content,
                chunk_index,
                chunk_metadata,
                embedding::text AS embedding_text,
                1 - (embedding <=> :query_embedding) AS similarity
            FROM chunks
            WHERE user_id = :user_id
                AND document_id = :document_id
                AND embedding IS NOT NULL
                AND 1 - (embedding <=> :query_embedding) >= :similarity_threshold
            ORDER BY embedding <=> :query_embedding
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
            SELECT
                chunk_id,
                document_id,
                user_id,
                content,
                chunk_index,
                chunk_metadata,
                embedding::text AS embedding_text,
                1 - (embedding <=> :query_embedding) AS similarity
            FROM chunks
            WHERE user_id = :user_id
                AND embedding IS NOT NULL
                AND 1 - (embedding <=> :query_embedding) >= :similarity_threshold
            ORDER BY embedding <=> :query_embedding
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
        # Parse pgvector text representation: "[0.1,0.2,...]" → list[float]
        embedding = None
        if hasattr(row, "embedding_text") and row.embedding_text:
            try:
                embedding = [float(x) for x in row.embedding_text.strip("[]").split(",")]
            except (ValueError, AttributeError):
                embedding = None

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


def create_hnsw_index(db: Session) -> None:
    """
    Create HNSW index on chunks.embedding for fast approximate nearest neighbor search.

    HNSW (Hierarchical Navigable Small World) provides fast approximate search
    with good recall. This should be run during database initialization.

    Args:
        db: Database session
    """
    # Create HNSW index with cosine distance
    # m=16 is the number of connections per layer (default)
    # ef_construction=64 is the size of the dynamic candidate list (default)
    index_query = text(
        """
        CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw_idx
        ON chunks
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64);
    """
    )

    db.execute(index_query)
    db.commit()


def create_user_index(db: Session) -> None:
    """
    Create B-tree index on user_id for efficient filtering.

    This index is crucial for data isolation performance.

    Args:
        db: Database session
    """
    index_query = text(
        """
        CREATE INDEX IF NOT EXISTS chunks_user_id_idx
        ON chunks (user_id);
    """
    )

    db.execute(index_query)
    db.commit()


def get_query_plan(
    query_embedding: List[float],
    user_id: UUID,
    db: Session,
    top_k: int = 10,
    similarity_threshold: float = 0.7,
) -> str:
    """
    Get the query execution plan for vector search.

    Useful for debugging and optimizing query performance.

    Args:
        query_embedding: 1024-dimensional query embedding vector
        user_id: User ID for data isolation
        db: Database session
        top_k: Maximum number of results to return
        similarity_threshold: Minimum cosine similarity threshold

    Returns:
        Query execution plan as string
    """
    embedding_str = f"[{','.join(map(str, query_embedding))}]"

    explain_query = text(
        """
        EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
        SELECT
            chunk_id,
            document_id,
            user_id,
            content,
            chunk_index,
            chunk_metadata,
            1 - (embedding <=> :query_embedding) AS similarity
        FROM chunks
        WHERE user_id = :user_id
            AND embedding IS NOT NULL
            AND 1 - (embedding <=> :query_embedding) >= :similarity_threshold
        ORDER BY embedding <=> :query_embedding
        LIMIT :top_k
    """
    )

    result = db.execute(
        explain_query,
        {
            "query_embedding": embedding_str,
            "user_id": str(user_id),
            "similarity_threshold": similarity_threshold,
            "top_k": top_k,
        },
    )

    plan_lines = [row[0] for row in result]
    return "\n".join(plan_lines)


def get_partition_info(db: Session) -> dict:
    """
    Get information about chunks table partitions.

    Returns partition statistics including row counts and sizes.

    Args:
        db: Database session

    Returns:
        Dictionary with partition information
    """
    query = text(
        """
        SELECT
            schemaname,
            tablename,
            pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) AS size,
            n_live_tup AS row_count
        FROM pg_stat_user_tables
        WHERE tablename LIKE 'chunks_partition_%' OR tablename = 'chunks'
        ORDER BY tablename;
    """
    )

    results = db.execute(query).fetchall()

    partitions = []
    for row in results:
        partitions.append(
            {
                "schema": row.schemaname,
                "table": row.tablename,
                "size": row.size,
                "row_count": row.row_count,
            }
        )

    return {"partitions": partitions}


def refresh_query_stats(db: Session) -> None:
    """
    Refresh the materialized view for query statistics.

    This should be called periodically (e.g., daily) to update
    query performance monitoring data.

    Args:
        db: Database session
    """
    db.execute(text("REFRESH MATERIALIZED VIEW CONCURRENTLY chunks_query_stats;"))
    db.commit()


def get_user_chunk_stats(user_id: UUID, db: Session) -> dict:
    """
    Get chunk statistics for a specific user.

    Useful for understanding user data distribution and query performance.

    Args:
        user_id: User ID
        db: Database session

    Returns:
        Dictionary with user chunk statistics
    """
    query = text(
        """
        SELECT
            chunk_count,
            avg_token_count,
            last_chunk_created
        FROM chunks_query_stats
        WHERE user_id = :user_id;
    """
    )

    result = db.execute(query, {"user_id": str(user_id)}).fetchone()

    if result:
        return {
            "user_id": str(user_id),
            "chunk_count": result.chunk_count,
            "avg_token_count": float(result.avg_token_count),
            "last_chunk_created": (
                result.last_chunk_created.isoformat() if result.last_chunk_created else None
            ),
        }
    else:
        return {
            "user_id": str(user_id),
            "chunk_count": 0,
            "avg_token_count": 0.0,
            "last_chunk_created": None,
        }


def optimize_table_statistics(db: Session) -> None:
    """
    Update table statistics for query planner optimization.

    This should be run after bulk inserts or significant data changes
    to ensure the query planner has accurate statistics.

    Args:
        db: Database session
    """
    # Analyze chunks table and all partitions
    db.execute(text("ANALYZE chunks;"))
    db.commit()

    # Update statistics for related tables
    db.execute(text("ANALYZE documents;"))
    db.execute(text("ANALYZE users;"))
    db.commit()
