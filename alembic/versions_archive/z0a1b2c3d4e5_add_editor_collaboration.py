"""Add collaboration columns to editor_documents and create editor_document_collaborators table

Revision ID: z0a1b2c3d4e5
Revises: y9z0a1b2c3d4
Create Date: 2026-04-08 00:00:00.000000

Adds two columns to editor_documents:
  - yjs_state BYTEA: binary Yjs document state for re-hydrating collaboration rooms
  - share_token VARCHAR(64) UNIQUE: "anyone with link" shareable access token

Adds one table:
  - editor_document_collaborators: records per-user permission grants on editor
    documents. Supports 'viewer' and 'editor' permission levels. Unique constraint
    on (doc_id, user_id) prevents duplicate grants. invited_by_user_id is nullable
    and SET NULL on user deletion so audit history is preserved.
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from alembic import op

revision: str = "z0a1b2c3d4e5"
down_revision: Union[str, None] = "y9z0a1b2c3d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # -- editor_documents: new columns --
    op.add_column(
        "editor_documents",
        sa.Column("yjs_state", sa.LargeBinary, nullable=True),
    )
    op.add_column(
        "editor_documents",
        sa.Column("share_token", sa.String(64), unique=True, nullable=True),
    )
    op.create_index(
        "ix_editor_documents_share_token",
        "editor_documents",
        ["share_token"],
        unique=True,
    )

    # -- editor_document_collaborators --
    op.create_table(
        "editor_document_collaborators",
        sa.Column("collaborator_id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "doc_id",
            UUID(as_uuid=True),
            sa.ForeignKey("editor_documents.doc_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            UUID(as_uuid=True),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        # permission values: 'viewer' | 'editor' — validated at application level
        sa.Column("permission", sa.String(20), nullable=False, server_default="editor"),
        sa.Column(
            "invited_by_user_id",
            UUID(as_uuid=True),
            sa.ForeignKey("users.user_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime,
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.UniqueConstraint(
            "doc_id",
            "user_id",
            name="uq_editor_doc_collaborators_doc_user",
        ),
    )
    # Foreign-key indexes — always indexed per schema design rules
    op.create_index(
        "ix_editor_document_collaborators_doc_id",
        "editor_document_collaborators",
        ["doc_id"],
    )
    op.create_index(
        "ix_editor_document_collaborators_user_id",
        "editor_document_collaborators",
        ["user_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_editor_document_collaborators_user_id",
        table_name="editor_document_collaborators",
    )
    op.drop_index(
        "ix_editor_document_collaborators_doc_id",
        table_name="editor_document_collaborators",
    )
    op.drop_table("editor_document_collaborators")
    op.drop_index("ix_editor_documents_share_token", table_name="editor_documents")
    op.drop_column("editor_documents", "share_token")
    op.drop_column("editor_documents", "yjs_state")
