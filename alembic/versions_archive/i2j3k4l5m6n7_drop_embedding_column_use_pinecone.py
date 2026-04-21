"""Drop embedding column from chunks table (vectors moved to Pinecone)

Revision ID: i2j3k4l5m6n7
Revises: h1i2j3k4l5m6
Create Date: 2026-03-15 00:00:00.000000

Vector storage has been migrated from pgvector (Postgres) to Pinecone.
This migration:
  1. Drops the HNSW index on chunks.embedding (if it still exists)
  2. Drops the embedding column from the chunks table
  3. Does NOT drop the pgvector extension itself — other tooling may still
     reference it and it is harmless to leave in place.

After this migration all vector upserts and queries go through Pinecone.
"""

from collections.abc import Sequence
from typing import Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "i2j3k4l5m6n7"
down_revision: Union[str, None] = "h1i2j3k4l5m6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Drop HNSW index first (required before dropping the column)
    op.execute("DROP INDEX IF EXISTS chunks_embedding_hnsw_idx;")

    # Drop the embedding column — vectors are now stored in Pinecone
    op.drop_column("chunks", "embedding")


def downgrade() -> None:
    # Restore the embedding column (nullable; existing rows will have NULL)
    # We use raw SQL so we can specify the vector type without importing pgvector.
    op.execute("ALTER TABLE chunks ADD COLUMN embedding vector(1024);")

    # Recreate the HNSW index
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw_idx
        ON chunks
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64);
        """
    )
