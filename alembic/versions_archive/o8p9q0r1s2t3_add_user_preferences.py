"""Add user_preferences table

Revision ID: o8p9q0r1s2t3
Revises: n7o8p9q0r1s2
Create Date: 2026-03-23 00:00:00.000000

Adds a user_preferences table that stores per-user settings (one row per user,
upserted on first access from the Settings page).

Columns:
  - pref_id: UUID primary key
  - user_id: UUID FK → users.user_id (CASCADE delete, unique — one row per user)
  - daily_flashcards_goal: target cards to review per day (default 20)
  - daily_study_minutes_goal: target minutes to study per day (default 30)
  - daily_documents_goal: target documents to upload per day (default 1)
  - notifications_enabled: whether push/email reminders are active (default true)
  - created_at / updated_at: timestamptz audit columns
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from alembic import op

revision: str = "o8p9q0r1s2t3"
down_revision: Union[str, None] = "n7o8p9q0r1s2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "user_preferences",
        sa.Column("pref_id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            UUID(as_uuid=True),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("daily_flashcards_goal", sa.Integer, nullable=False, server_default="20"),
        sa.Column("daily_study_minutes_goal", sa.Integer, nullable=False, server_default="30"),
        sa.Column("daily_documents_goal", sa.Integer, nullable=False, server_default="1"),
        sa.Column(
            "notifications_enabled", sa.Boolean, nullable=False, server_default=sa.text("TRUE")
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
    )
    # Unique index enforces the one-row-per-user constraint and covers FK lookups
    op.create_index(
        "ix_user_preferences_user_id",
        "user_preferences",
        ["user_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_user_preferences_user_id", table_name="user_preferences")
    op.drop_table("user_preferences")
