"""drop drive_file_id from documents — Google Drive integration removed.

The Google Drive integration was removed on 2026-05-08 to avoid Google
OAuth verification requirements. The ``documents.drive_file_id`` column
was Drive-specific (it stored the Drive file ID a document was imported
from) and has no remaining consumer.

The ``oauth_tokens`` table is intentionally retained as generic OAuth
scaffolding for future integrations (Notion / Dropbox / etc.) and is
not touched by this migration.

Revision ID: 0010_drop_drive_file_id
Revises: 0009_rls_empty_guc_safe
Create Date: 2026-05-08
"""

import sqlalchemy as sa

from alembic import op

revision = "0010_drop_drive_file_id"
down_revision = "0009_rls_empty_guc_safe"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Drop the index first; dropping the column would also drop it but
    # being explicit is cheaper to read in a postmortem.
    op.drop_index("ix_documents_drive_file_id", table_name="documents")
    op.drop_column("documents", "drive_file_id")


def downgrade() -> None:
    # Re-creates the column + index empty. Historical Drive file IDs are
    # gone; this only restores the schema shape so a code revert lands
    # on a runnable database.
    op.add_column(
        "documents",
        sa.Column("drive_file_id", sa.String(length=256), nullable=True),
    )
    op.create_index(
        "ix_documents_drive_file_id",
        "documents",
        ["drive_file_id"],
    )
