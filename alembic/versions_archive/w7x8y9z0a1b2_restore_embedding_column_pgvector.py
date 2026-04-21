"""Restore embedding column to chunks table (migrate back from Pinecone to pgvector)

Revision ID: w7x8y9z0a1b2
Revises: v5w6x7y8z9a0
Create Date: 2026-03-29 00:00:00.000000

Vector storage is migrated from Pinecone back to pgvector (Supabase Postgres).
This migration:
  1. Adds the embedding vector(1024) column to the chunks table
  2. Creates an HNSW index for fast approximate nearest neighbor search

After this migration all vector upserts and queries go through pgvector.
Existing rows will have NULL embeddings until documents are reprocessed.
Run scripts/migrate_pinecone_to_pgvector.py to backfill existing embeddings.
"""

from collections.abc import Sequence
from typing import Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "w7x8y9z0a1b2"
down_revision: Union[str, None] = "v5w6x7y8z9a0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Ensure pgvector extension is enabled (idempotent)
    op.execute("CREATE EXTENSION IF NOT EXISTS vector;")

    # Re-add the embedding column (nullable — existing rows will have NULL until backfilled)
    op.execute("ALTER TABLE chunks ADD COLUMN IF NOT EXISTS embedding vector(1024);")

    # Create HNSW index for fast cosine similarity search
    # m=16 (connections per layer), ef_construction=64 (build-time candidate list)
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw_idx
        ON chunks
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64);
        """
    )


def downgrade() -> None:
    # Drop HNSW index first (required before dropping the column)
    op.execute("DROP INDEX IF EXISTS chunks_embedding_hnsw_idx;")

    # Drop the embedding column
    op.execute("ALTER TABLE chunks DROP COLUMN IF EXISTS embedding;")
