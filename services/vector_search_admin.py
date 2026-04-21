"""Administrative/diagnostic functions for the vector search layer.

These are called from migrations, scripts, and the /ready endpoint only —
not from the hot request path.
"""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session


def create_hnsw_index(db: Session) -> None:
    """Create HNSW index (m=16, ef_construction=64) on chunks.embedding."""
    db.execute(
        text(
            """
        CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw_idx
        ON chunks
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64);
        """
        )
    )
    db.commit()


def create_user_index(db: Session) -> None:
    """Create B-tree index on chunks.user_id for efficient per-user filtering."""
    db.execute(text("CREATE INDEX IF NOT EXISTS chunks_user_id_idx ON chunks (user_id);"))
    db.commit()


def get_query_plan(
    query_embedding: list[float],
    user_id: UUID,
    db: Session,
    top_k: int = 10,
    similarity_threshold: float = 0.7,
) -> str:
    """Return EXPLAIN ANALYZE output for a vector search query."""
    embedding_str = f"[{','.join(map(str, query_embedding))}]"
    result = db.execute(
        text(
            """
            EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
            SELECT chunk_id, document_id, user_id, content, chunk_index, chunk_metadata,
                   1 - (embedding <=> :query_embedding) AS similarity
            FROM chunks
            WHERE user_id = :user_id
              AND embedding IS NOT NULL
              AND 1 - (embedding <=> :query_embedding) >= :similarity_threshold
            ORDER BY embedding <=> :query_embedding
            LIMIT :top_k
        """
        ),
        {
            "query_embedding": embedding_str,
            "user_id": str(user_id),
            "similarity_threshold": similarity_threshold,
            "top_k": top_k,
        },
    )
    return "\n".join(row[0] for row in result)


def get_partition_info(db: Session) -> dict:
    """Return size and row-count for chunks table partitions."""
    rows = db.execute(
        text(
            """
        SELECT schemaname, tablename,
               pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) AS size,
               n_live_tup AS row_count
        FROM pg_stat_user_tables
        WHERE tablename LIKE 'chunks_partition_%' OR tablename = 'chunks'
        ORDER BY tablename;
    """
        )
    ).fetchall()
    return {
        "partitions": [
            {"schema": r.schemaname, "table": r.tablename, "size": r.size, "row_count": r.row_count}
            for r in rows
        ]
    }


def refresh_query_stats(db: Session) -> None:
    """Refresh the materialized view for query statistics."""
    db.execute(text("REFRESH MATERIALIZED VIEW CONCURRENTLY chunks_query_stats;"))
    db.commit()


def get_user_chunk_stats(user_id: UUID, db: Session) -> dict:
    """Return chunk statistics for a user."""
    result = db.execute(
        text(
            "SELECT chunk_count, avg_token_count, last_chunk_created FROM chunks_query_stats WHERE user_id = :uid;"
        ),
        {"uid": str(user_id)},
    ).fetchone()
    if result:
        return {
            "user_id": str(user_id),
            "chunk_count": result.chunk_count,
            "avg_token_count": float(result.avg_token_count),
            "last_chunk_created": (
                result.last_chunk_created.isoformat() if result.last_chunk_created else None
            ),
        }
    return {
        "user_id": str(user_id),
        "chunk_count": 0,
        "avg_token_count": 0.0,
        "last_chunk_created": None,
    }


def optimize_table_statistics(db: Session) -> None:
    """Run ANALYZE on key tables after bulk changes."""
    db.execute(text("ANALYZE chunks;"))
    db.commit()
    db.execute(text("ANALYZE documents;"))
    db.execute(text("ANALYZE users;"))
    db.commit()
