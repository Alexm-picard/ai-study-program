"""Add editor_doc_chunks table for RAG indexing of StudyDocs content.

Revision ID: a1b2c3d4e5f6
Revises: z0a1b2c3d4e5
Create Date: 2026-04-08 00:00:00.000000

Creates a separate vector chunk store for in-app editor documents so that
StudyDocs content can be surfaced in the AI Study chat alongside uploaded files.

Table mirrors the chunks table but uses doc_id (FK → editor_documents) instead
of document_id.  The embedding column uses pgvector vector(1024) — created via
raw SQL to avoid SQLAlchemy dialect issues.
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, None] = "z0a1b2c3d4e5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "editor_doc_chunks",
        sa.Column(
            "chunk_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("doc_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(["doc_id"], ["editor_documents.doc_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("chunk_id"),
    )
    op.create_index("ix_editor_doc_chunks_doc_id", "editor_doc_chunks", ["doc_id"])
    op.create_index("ix_editor_doc_chunks_user_id", "editor_doc_chunks", ["user_id"])

    # Add pgvector embedding column (raw SQL — pgvector DDL not supported via ORM)
    op.execute("CREATE EXTENSION IF NOT EXISTS vector;")
    op.execute("ALTER TABLE editor_doc_chunks ADD COLUMN IF NOT EXISTS embedding vector(1024);")

    # HNSW index for cosine similarity search
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS editor_doc_chunks_embedding_hnsw_idx
        ON editor_doc_chunks
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64);
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS editor_doc_chunks_embedding_hnsw_idx;")
    op.drop_index("ix_editor_doc_chunks_user_id", table_name="editor_doc_chunks")
    op.drop_index("ix_editor_doc_chunks_doc_id", table_name="editor_doc_chunks")
    op.drop_table("editor_doc_chunks")
