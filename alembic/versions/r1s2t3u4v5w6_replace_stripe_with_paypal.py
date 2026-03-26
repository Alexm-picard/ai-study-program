"""Replace stripe_customer_id with paypal_subscription_id on users table

Revision ID: r1s2t3u4v5w6
Revises: q0r1s2t3u4v5
Create Date: 2026-03-25
"""

from alembic import op
import sqlalchemy as sa

revision = "r1s2t3u4v5w6"
down_revision = "q0r1s2t3u4v5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("paypal_subscription_id", sa.String(255), nullable=True),
    )
    op.create_index(
        "ix_users_paypal_subscription_id",
        "users",
        ["paypal_subscription_id"],
        unique=True,
    )
    op.drop_index("ix_users_stripe_customer_id", table_name="users")
    op.drop_column("users", "stripe_customer_id")


def downgrade() -> None:
    op.add_column(
        "users",
        sa.Column("stripe_customer_id", sa.String(255), nullable=True),
    )
    op.create_index(
        "ix_users_stripe_customer_id",
        "users",
        ["stripe_customer_id"],
        unique=True,
    )
    op.drop_index("ix_users_paypal_subscription_id", table_name="users")
    op.drop_column("users", "paypal_subscription_id")
