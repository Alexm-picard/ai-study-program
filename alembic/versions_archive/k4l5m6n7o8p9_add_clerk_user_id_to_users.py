"""Add clerk_user_id column to users table

Clerk user IDs (format: user_xxxx) are opaque strings and cannot be stored
in the UUID user_id column. A separate indexed VARCHAR column is required so
that get_current_user can look up the Postgres user record from the Clerk sub
claim without a type cast error.

Revision ID: k4l5m6n7o8p9
Revises: j3k4l5m6n7o8
Create Date: 2026-03-20 00:00:00.000000
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa

from alembic import op

revision: str = "k4l5m6n7o8p9"
down_revision: Union[str, None] = "j3k4l5m6n7o8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # FIX: Add clerk_user_id column — the user_id column is a UUID (PK) and
    # cannot hold Clerk's string IDs like "user_2abc123". A separate nullable
    # column is added; existing rows will have NULL until backfilled.
    op.add_column(
        "users",
        sa.Column("clerk_user_id", sa.String(length=255), nullable=True),
    )
    op.create_index("ix_users_clerk_user_id", "users", ["clerk_user_id"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_users_clerk_user_id", table_name="users")
    op.drop_column("users", "clerk_user_id")
