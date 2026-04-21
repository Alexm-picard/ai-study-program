"""Add composite indexes for query performance.

Composite indexes added:
- chunks: (document_id, chunk_index) — for ordered chunk retrieval
- flashcards: (user_id, next_review_time) — for due-card queries
- flashcards: (user_id, lower(question)) — for SQL-based dedup
- documents: (user_id, deleted_at, created_at) — for dashboard listing

Revision ID: a1b2c3d4e5f6
Revises: z0a1b2c3d4e5
Create Date: 2026-04-15
"""

from alembic import op

# revision identifiers
revision = "a1b2c3d4e5f6"
down_revision = "z0a1b2c3d4e5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # chunks: ordered retrieval by position within a document
    op.create_index(
        "ix_chunks_document_id_chunk_index",
        "chunks",
        ["document_id", "chunk_index"],
    )

    # flashcards: due-card queries filter by user_id and sort by next_review_time
    op.create_index(
        "ix_flashcards_user_id_next_review_time",
        "flashcards",
        ["user_id", "next_review_time"],
    )

    # documents: dashboard listing filters by user_id and deleted_at, sorts by created_at
    op.create_index(
        "ix_documents_user_id_deleted_at_created_at",
        "documents",
        ["user_id", "deleted_at", "created_at"],
    )

    # flashcards: SQL-based dedup uses lower(question) for case-insensitive comparison
    # This is a functional index — only supported on PostgreSQL
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_flashcards_user_id_question_lower "
        "ON flashcards (user_id, lower(question))"
    )


def downgrade() -> None:
    op.drop_index("ix_chunks_document_id_chunk_index", table_name="chunks")
    op.drop_index("ix_flashcards_user_id_next_review_time", table_name="flashcards")
    op.drop_index("ix_documents_user_id_deleted_at_created_at", table_name="documents")
    op.execute("DROP INDEX IF EXISTS ix_flashcards_user_id_question_lower")
