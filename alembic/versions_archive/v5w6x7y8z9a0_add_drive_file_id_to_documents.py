"""add drive_file_id to documents

Revision ID: v5w6x7y8z9a0
Revises: u4v5w6x7y8z9
Create Date: 2026-03-29 00:00:00.000000

"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision = "v5w6x7y8z9a0"
down_revision = "u4v5w6x7y8z9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column("drive_file_id", sa.String(length=256), nullable=True),
    )
    op.create_index(
        op.f("ix_documents_drive_file_id"),
        "documents",
        ["drive_file_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_documents_drive_file_id"), table_name="documents")
    op.drop_column("documents", "drive_file_id")
