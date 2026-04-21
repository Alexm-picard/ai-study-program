"""Remove users.password_hash column (Clerk owns auth state)

Revision ID: g9h0i1j2k3l4
Revises: f8a9b2c3d4e5
Create Date: 2026-03-13 00:00:00.000000

"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "g9h0i1j2k3l4"
down_revision: Union[str, None] = "f8a9b2c3d4e5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Clerk now owns authentication state; password_hash is no longer needed.
    op.drop_column("users", "password_hash")


def downgrade() -> None:
    # Restore the column (nullable so existing rows are not broken on rollback).
    op.add_column(
        "users",
        sa.Column("password_hash", sa.String(length=255), nullable=True),
    )
