"""Add study_packs and pack_memberships tables for shared group streak feature

Revision ID: x8y9z0a1b2c3
Revises: w7x8y9z0a1b2
Create Date: 2026-04-03 00:00:00.000000

Adds two tables:
  - study_packs: one row per named study group, tracks group streak counters
    and holds a short alphanumeric invite_code used for joining
  - pack_memberships: join table recording each user's membership in a pack,
    with a unique constraint on (pack_id, user_id) to prevent duplicates

Streak logic (enforced at application level, not DB):
  - current_streak increments when last_active_date was yesterday and ALL
    members recorded a study activity today
  - current_streak resets to 0 if any member did not study on a given day
  - longest_streak is updated whenever current_streak exceeds it
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from alembic import op

revision: str = "x8y9z0a1b2c3"
down_revision: Union[str, None] = "w7x8y9z0a1b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "study_packs",
        sa.Column("pack_id", UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("invite_code", sa.String(12), nullable=False),
        sa.Column(
            "owner_user_id",
            UUID(as_uuid=True),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column("current_streak", sa.Integer, nullable=False, server_default="0"),
        sa.Column("longest_streak", sa.Integer, nullable=False, server_default="0"),
        sa.Column("last_active_date", sa.Date, nullable=True),
    )
    # Unique index on invite_code — queried on every join attempt
    op.create_index(
        "ix_study_packs_invite_code",
        "study_packs",
        ["invite_code"],
        unique=True,
    )
    # Index on owner_user_id — used to list packs a user owns
    op.create_index("ix_study_packs_owner_user_id", "study_packs", ["owner_user_id"])

    op.create_table(
        "pack_memberships",
        sa.Column("membership_id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "pack_id",
            UUID(as_uuid=True),
            sa.ForeignKey("study_packs.pack_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            UUID(as_uuid=True),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(20), nullable=False, server_default="member"),
        sa.Column(
            "joined_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.UniqueConstraint("pack_id", "user_id", name="uq_pack_memberships_pack_user"),
    )
    # Index on pack_id — used to list all members of a pack
    op.create_index("ix_pack_memberships_pack_id", "pack_memberships", ["pack_id"])
    # Index on user_id — used to list all packs a user belongs to
    op.create_index("ix_pack_memberships_user_id", "pack_memberships", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_pack_memberships_user_id", table_name="pack_memberships")
    op.drop_index("ix_pack_memberships_pack_id", table_name="pack_memberships")
    op.drop_table("pack_memberships")

    op.drop_index("ix_study_packs_owner_user_id", table_name="study_packs")
    op.drop_index("ix_study_packs_invite_code", table_name="study_packs")
    op.drop_table("study_packs")
