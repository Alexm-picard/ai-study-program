"""Add editor_documents table for StudyDocs in-app writing workspace

Revision ID: y9z0a1b2c3d4
Revises: x8y9z0a1b2c3
Create Date: 2026-04-08 00:00:00.000000

Adds one table:
  - editor_documents: stores Tiptap ProseMirror JSON documents created natively
    inside the app. Distinct from the documents table (which stores uploaded files).
    content_json holds the editor state tree; content_text is a plain-text
    projection used for search and future RAG indexing.

Soft deletes are used (deleted_at column), mirroring the Document model pattern.
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

from alembic import op

revision: str = "y9z0a1b2c3d4"
down_revision: Union[str, None] = "x8y9z0a1b2c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "editor_documents",
        sa.Column("doc_id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            UUID(as_uuid=True),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(200), nullable=False, server_default="Untitled"),
        sa.Column("content_json", JSONB, nullable=False, server_default="{}"),
        sa.Column("content_text", sa.Text, nullable=False, server_default=""),
        sa.Column("word_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime,
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime,
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column("deleted_at", sa.DateTime, nullable=True),
    )
    # Primary lookup: list a user's docs ordered by most recently updated
    op.create_index(
        "ix_editor_documents_user_id_updated_at",
        "editor_documents",
        ["user_id", "updated_at"],
    )
    # Soft-delete filter — excluded from list queries
    op.create_index(
        "ix_editor_documents_deleted_at",
        "editor_documents",
        ["deleted_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_editor_documents_deleted_at", table_name="editor_documents")
    op.drop_index("ix_editor_documents_user_id_updated_at", table_name="editor_documents")
    op.drop_table("editor_documents")
