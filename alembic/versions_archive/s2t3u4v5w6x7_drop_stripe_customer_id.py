"""Drop stripe_customer_id from users table

Revision ID: s2t3u4v5w6x7
Revises: r1s2t3u4v5w6
Create Date: 2026-03-26
"""

import sqlalchemy as sa

from alembic import op

revision = "s2t3u4v5w6x7"
down_revision = "q0r1s2t3u4v5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_users_stripe_customer_id")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS stripe_customer_id")


def downgrade() -> None:
    op.add_column("users", sa.Column("stripe_customer_id", sa.String(255), nullable=True))
    op.create_index("ix_users_stripe_customer_id", "users", ["stripe_customer_id"], unique=True)
