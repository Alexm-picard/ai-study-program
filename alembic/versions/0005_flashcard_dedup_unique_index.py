"""Unique index backing flashcard dedup (user_id, lower(question)).

The application has a read-then-write dedup check in
``services/flashcard_service.FlashcardService.create_flashcard`` which
looks up by ``(user_id, lower(question))`` and returns the existing row on
match. Under concurrent generation — two RAG queries completing around the
same time — that check races and two duplicate cards can slip through.

This migration adds a unique functional index matching the same key that
the application normalises against, so the race closes at the database
level. The application layer catches ``IntegrityError`` and re-fetches the
existing row, preserving the caller contract.

Revision ID: 0005_flashcard_dedup
Revises: 0004_restore_rls
Create Date: 2026-04-23
"""

from alembic import op

revision = "0005_flashcard_dedup"
down_revision = "0004_restore_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Drop the non-unique composite index added in the archived migration
    # a1b2c3d4e5f6 — the unique one replaces its use as a lookup aid too.
    op.execute("DROP INDEX IF EXISTS ix_flashcards_user_id_question_lower")

    # Unique functional index. Backs dedup and speeds up the lookup. Partial
    # filter excludes blank questions so the constraint can't block malformed
    # inserts that the application would have rejected anyway.
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_flashcards_user_id_question_lower "
        "ON flashcards (user_id, lower(question)) "
        "WHERE length(trim(question)) > 0"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_flashcards_user_id_question_lower")
    # Restore the non-unique lookup index so the archived migration's
    # downgrade contract remains meaningful.
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_flashcards_user_id_question_lower "
        "ON flashcards (user_id, lower(question))"
    )
