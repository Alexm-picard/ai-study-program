"""Add file_hash column to documents table for duplicate detection

Revision ID: p9q0r1s2t3u4
Revises: o8p9q0r1s2t3
Create Date: 2026-03-25 00:00:00.000000

Adds file_hash (SHA-256 hex digest) to the documents table to prevent
duplicate uploads. A partial unique index enforces uniqueness per user
for non-deleted documents.
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa

from alembic import op

revision: str = "p9q0r1s2t3u4"
down_revision: Union[str, None] = "o8p9q0r1s2t3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column("file_hash", sa.String(64), nullable=True),
    )
    op.create_index("ix_documents_file_hash", "documents", ["file_hash"])
    # Partial unique index: one hash per user among non-deleted documents
    op.execute(
        """
        CREATE UNIQUE INDEX ix_documents_user_file_hash_unique
        ON documents (user_id, file_hash)
        WHERE file_hash IS NOT NULL AND deleted_at IS NULL
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_documents_user_file_hash_unique")
    op.drop_index("ix_documents_file_hash", table_name="documents")
    op.drop_column("documents", "file_hash")
