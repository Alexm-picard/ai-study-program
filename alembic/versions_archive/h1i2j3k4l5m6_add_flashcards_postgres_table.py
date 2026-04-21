"""Add flashcards table to Postgres (replaces DynamoDB)

Revision ID: h1i2j3k4l5m6
Revises: g9h0i1j2k3l4
Create Date: 2026-03-14 00:00:00.000000

Migrates flashcard storage from DynamoDB to Supabase Postgres.

The `flashcards` table stores all SM-2 spaced-repetition scheduling data.
The `user_id` column holds the Clerk user ID (TEXT) so that Supabase RLS
policies can match it against the `sub` claim in the Clerk JWT.

Required columns (per design.md Flashcard model):
  card_id, user_id, question, answer, source_chunk_id,
  easiness_factor, interval, repetitions, next_review_time, created_at
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "h1i2j3k4l5m6"
down_revision: Union[str, None] = "g9h0i1j2k3l4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "flashcards",
        sa.Column("card_id", UUID(as_uuid=True), primary_key=True),
        # user_id is a Clerk user ID string (e.g. "user_2abc..."), not a UUID FK,
        # because Clerk manages auth state outside of Postgres.
        sa.Column("user_id", sa.String(255), nullable=False),
        sa.Column("question", sa.Text, nullable=False),
        sa.Column("answer", sa.Text, nullable=False),
        # Optional reference to the chunk this card was generated from.
        sa.Column("source_chunk_id", UUID(as_uuid=True), nullable=True),
        # SM-2 scheduling fields
        sa.Column("easiness_factor", sa.Float, nullable=False, server_default="2.5"),
        sa.Column("interval", sa.Integer, nullable=False, server_default="1"),
        sa.Column("repetitions", sa.Integer, nullable=False, server_default="0"),
        sa.Column(
            "next_review_time",
            sa.DateTime,
            nullable=False,
            server_default=sa.text("NOW() + INTERVAL '1 day'"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime,
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column("last_reviewed_at", sa.DateTime, nullable=True),
    )

    # Index for the primary access pattern: get due cards for a user
    # (equivalent to the DynamoDB GSI on userId + nextReviewTime)
    op.create_index(
        "ix_flashcards_user_id_next_review",
        "flashcards",
        ["user_id", "next_review_time"],
    )

    # Index for single-user lookups
    op.create_index("ix_flashcards_user_id", "flashcards", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_flashcards_user_id", table_name="flashcards")
    op.drop_index("ix_flashcards_user_id_next_review", table_name="flashcards")
    op.drop_table("flashcards")
