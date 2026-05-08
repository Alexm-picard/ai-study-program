"""Durable processed_messages table for worker and webhook idempotency.

Redis-only dedup (``workers/idempotency.IdempotencyStore.try_claim``) fails
open when Redis is down or keys are evicted — a duplicate message can then
be processed twice. This migration adds an authoritative Postgres table
backed by a unique ``message_id`` constraint so ``INSERT ... ON CONFLICT
DO NOTHING`` serves as the atomic "claim" primitive at the DB layer.

Revision ID: 0006_processed_messages
Revises: 0005_flashcard_dedup
Create Date: 2026-04-23
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0006_processed_messages"
down_revision = "0005_flashcard_dedup"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "processed_messages",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("message_id", sa.String(length=255), nullable=False),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column(
            "status", sa.String(length=16), nullable=False, server_default=sa.text("'IN_PROGRESS'")
        ),
        sa.Column("result_hash", sa.String(length=64), nullable=True),
        sa.Column("payload_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "claimed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("message_id", name="uq_processed_messages_message_id"),
        sa.CheckConstraint(
            "status IN ('IN_PROGRESS', 'COMPLETED', 'FAILED')",
            name="ck_processed_messages_status",
        ),
    )

    # Ops/cleanup indexes. The unique constraint already indexes message_id.
    op.create_index("ix_processed_messages_source", "processed_messages", ["source"], unique=False)
    op.create_index(
        "ix_processed_messages_claimed_at",
        "processed_messages",
        ["claimed_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_processed_messages_claimed_at", table_name="processed_messages")
    op.drop_index("ix_processed_messages_source", table_name="processed_messages")
    op.drop_table("processed_messages")
