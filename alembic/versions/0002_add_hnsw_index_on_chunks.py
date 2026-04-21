"""Add HNSW index on chunks.embedding for fast cosine similarity search.

Revision ID: 0002_hnsw_index
Revises: 0001_baseline
Create Date: 2026-04-17

Without an index, pgvector performs a sequential scan (O(N·dim)) which is
prohibitively slow beyond ~10k rows. HNSW gives sub-linear query time at
the cost of a one-time build and slightly more memory.

Parameters chosen:
  m=16          — connections per layer; 16 is the pgvector default and a
                  good balance between recall and index size.
  ef_construction=64 — candidates examined during build; higher = better
                  recall but slower build. 64 is the pgvector default.
"""

from typing import Union

from alembic import op

revision: str = "0002_hnsw_index"
down_revision: Union[str, None] = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw_idx
        ON chunks
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS chunks_embedding_hnsw_idx")
