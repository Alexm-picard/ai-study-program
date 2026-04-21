"""add_soft_delete_fields_for_data_retention

Revision ID: d957ece0d55f
Revises: a1b2c3d4e5f6
Create Date: 2026-03-11 19:12:33.621742

"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d957ece0d55f"
down_revision: Union[str, None] = "5a0032c15996"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add soft delete fields to users table
    op.add_column("users", sa.Column("deleted_at", sa.DateTime(), nullable=True))
    op.add_column("users", sa.Column("permanent_delete_at", sa.DateTime(), nullable=True))
    op.create_index("ix_users_deleted_at", "users", ["deleted_at"])

    # Add soft delete fields to documents table
    op.add_column("documents", sa.Column("deleted_at", sa.DateTime(), nullable=True))
    op.add_column("documents", sa.Column("permanent_delete_at", sa.DateTime(), nullable=True))
    op.create_index("ix_documents_deleted_at", "documents", ["deleted_at"])


def downgrade() -> None:
    # Remove indexes
    op.drop_index("ix_documents_deleted_at", table_name="documents")
    op.drop_index("ix_users_deleted_at", table_name="users")

    # Remove columns from documents table
    op.drop_column("documents", "permanent_delete_at")
    op.drop_column("documents", "deleted_at")

    # Remove columns from users table
    op.drop_column("users", "permanent_delete_at")
    op.drop_column("users", "deleted_at")
