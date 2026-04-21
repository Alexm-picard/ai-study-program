"""Unify flashcard user_id to UUID FK referencing users.user_id

The original flashcards table was designed with ``user_id VARCHAR(255)`` to
hold Clerk user ID strings (e.g. "user_2abc...").  However, the application
code has always called flashcard operations with ``str(current_user.user_id)``
— the UUID primary key from the ``users`` table — so the stored values are
UUID strings, not Clerk IDs.

This migration:
1. Adds a new ``user_uuid`` UUID column (nullable first).
2. Back-fills it by casting the existing ``user_id`` VARCHAR to UUID.
3. Adds a foreign-key constraint to ``users.user_id`` with CASCADE DELETE so
   that deleting a user automatically removes their flashcards.
4. Drops the old VARCHAR ``user_id`` column.
5. Renames ``user_uuid`` → ``user_id`` to restore the column name.

If any rows cannot be cast to UUID (i.e. they contain Clerk ID strings),
the migration will raise and must be fixed manually before proceeding.

Revision ID: m6n7o8p9q0r1
Revises: l5m6n7o8p9q0
Create Date: 2026-03-21 00:00:00.000000
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from alembic import op

revision: str = "m6n7o8p9q0r1"
down_revision: Union[str, None] = "l5m6n7o8p9q0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Step 1: Add a new nullable UUID column
    op.add_column(
        "flashcards",
        sa.Column("user_uuid", UUID(as_uuid=True), nullable=True),
    )

    # Step 2: Back-fill by casting the VARCHAR user_id to UUID.
    # This will fail with a cast error if any row contains a non-UUID string
    # (e.g. a Clerk ID), which is the intended safety guard.
    op.execute("UPDATE flashcards SET user_uuid = user_id::uuid")

    # Step 3: Make the new column non-nullable now that it's populated
    op.alter_column("flashcards", "user_uuid", nullable=False)

    # Step 3b: Remove orphaned flashcards whose user_uuid has no matching user.
    # These rows were created before Clerk auth was fully wired and have no owner.
    op.execute("DELETE FROM flashcards WHERE user_uuid NOT IN (SELECT user_id FROM users)")

    # Step 4: Add FK constraint with CASCADE DELETE
    op.create_foreign_key(
        "fk_flashcards_user_uuid_users",
        "flashcards",
        "users",
        ["user_uuid"],
        ["user_id"],
        ondelete="CASCADE",
    )

    # Step 5: Drop old indexes on the VARCHAR column before dropping the column
    op.drop_index("ix_flashcards_user_id", table_name="flashcards")
    op.drop_index("ix_flashcards_user_id_next_review", table_name="flashcards")

    # Step 6: Drop the old VARCHAR column
    op.drop_column("flashcards", "user_id")

    # Step 7: Rename user_uuid → user_id
    op.alter_column("flashcards", "user_uuid", new_column_name="user_id")

    # Step 8: Recreate the indexes on the new UUID column
    op.create_index("ix_flashcards_user_id", "flashcards", ["user_id"])
    op.create_index(
        "ix_flashcards_user_id_next_review",
        "flashcards",
        ["user_id", "next_review_time"],
    )


def downgrade() -> None:
    # Reverse: add VARCHAR column back and cast UUID → text
    op.drop_index("ix_flashcards_user_id_next_review", table_name="flashcards")
    op.drop_index("ix_flashcards_user_id", table_name="flashcards")

    op.drop_constraint("fk_flashcards_user_uuid_users", "flashcards", type_="foreignkey")

    op.add_column(
        "flashcards",
        sa.Column("user_id_varchar", sa.String(255), nullable=True),
    )
    op.execute("UPDATE flashcards SET user_id_varchar = user_id::text")
    op.alter_column("flashcards", "user_id_varchar", nullable=False)
    op.drop_column("flashcards", "user_id")
    op.alter_column("flashcards", "user_id_varchar", new_column_name="user_id")

    op.create_index("ix_flashcards_user_id", "flashcards", ["user_id"])
    op.create_index(
        "ix_flashcards_user_id_next_review",
        "flashcards",
        ["user_id", "next_review_time"],
    )
