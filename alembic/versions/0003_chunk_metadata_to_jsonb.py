"""Convert chunks.chunk_metadata from JSON to JSONB.

Revision ID: 0003_chunk_metadata_jsonb
Revises: 0002_hnsw_index
Create Date: 2026-04-17

JSONB stores data in a decomposed binary format that supports GIN indexing,
containment operators (@>, <@), and path queries. JSON stores the raw text
verbatim. For metadata filtering in the RAG pipeline, JSONB is the correct
type.

The USING cast is safe: every valid JSON value is a valid JSONB value, so
no data is lost. The ALTER runs with an ACCESS EXCLUSIVE lock but is fast
because it rewrites each row's type tag in-place.
"""

from typing import Union

from alembic import op

revision: str = "0003_chunk_metadata_jsonb"
down_revision: Union[str, None] = "0002_hnsw_index"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE chunks
        ALTER COLUMN chunk_metadata TYPE JSONB
        USING chunk_metadata::JSONB
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE chunks
        ALTER COLUMN chunk_metadata TYPE JSON
        USING chunk_metadata::JSON
        """
    )
