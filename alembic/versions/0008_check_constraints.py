"""Add CHECK constraints for numeric and enum-like columns.

Pydantic validates inputs at the API boundary, but any code path that
writes directly via the ORM (workers, migrations, admin scripts) bypasses
that gate. DB-level constraints are the cheapest way to enforce the
invariant everywhere.

Specifically:

- ``flashcards.easiness_factor`` — SM-2 keeps this in [1.3, 5.0] but the
  column had no floor. A negative EF would break retention calculations
  silently.
- ``flashcards.interval`` — review interval in days; must be >= 0. A
  negative interval would put the card permanently in the past.
- ``flashcards.repetitions`` — review count; must be >= 0. No upper
  bound — some users genuinely drill hundreds of times.
- ``users.storage_used`` / ``users.storage_limit`` — bytes; must be >= 0.
- ``budget_limits.limit_amount_usd`` — cap in USD; must be >= 0.
- ``chat_sessions.tutoring_mode`` — free-form ``String(50)``; pin to the
  four enum values defined in ``services.rag.prompts.TutoringMode``.

Revision ID: 0008_check_constraints
Revises: 0007_rls_backfill
Create Date: 2026-04-23
"""

from alembic import op

revision = "0008_check_constraints"
down_revision = "0007_rls_backfill"
branch_labels = None
depends_on = None


# Kept in sync with services.rag.prompts.TutoringMode — if a new mode is
# added, land the enum change first and then the matching CHECK update.
_TUTORING_MODES = (
    "socratic_questioning",
    "direct_explanation",
    "active_recall",
    "flashcard_generation",
)


def _quoted_modes() -> str:
    return ", ".join(f"'{m}'" for m in _TUTORING_MODES)


def upgrade() -> None:
    # Flashcards ------------------------------------------------------ #
    op.execute(
        "ALTER TABLE flashcards "
        "ADD CONSTRAINT ck_flashcards_easiness_factor_positive "
        "CHECK (easiness_factor >= 1.3)"
    )
    op.execute(
        "ALTER TABLE flashcards "
        "ADD CONSTRAINT ck_flashcards_interval_non_negative "
        "CHECK (interval >= 0)"
    )
    op.execute(
        "ALTER TABLE flashcards "
        "ADD CONSTRAINT ck_flashcards_repetitions_non_negative "
        "CHECK (repetitions >= 0)"
    )

    # Users ----------------------------------------------------------- #
    op.execute(
        "ALTER TABLE users "
        "ADD CONSTRAINT ck_users_storage_used_non_negative "
        "CHECK (storage_used >= 0)"
    )
    op.execute(
        "ALTER TABLE users "
        "ADD CONSTRAINT ck_users_storage_limit_positive "
        "CHECK (storage_limit >= 0)"
    )

    # Budget limits --------------------------------------------------- #
    op.execute(
        "ALTER TABLE budget_limits "
        "ADD CONSTRAINT ck_budget_limits_amount_non_negative "
        "CHECK (limit_amount_usd >= 0)"
    )

    # Chat sessions — pin tutoring_mode to the documented enum values.
    op.execute(
        "ALTER TABLE chat_sessions "
        "ADD CONSTRAINT ck_chat_sessions_tutoring_mode "
        f"CHECK (tutoring_mode IN ({_quoted_modes()}))"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE chat_sessions DROP CONSTRAINT IF EXISTS ck_chat_sessions_tutoring_mode")
    op.execute(
        "ALTER TABLE budget_limits DROP CONSTRAINT IF EXISTS ck_budget_limits_amount_non_negative"
    )
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_storage_limit_positive")
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_storage_used_non_negative")
    op.execute(
        "ALTER TABLE flashcards DROP CONSTRAINT IF EXISTS ck_flashcards_repetitions_non_negative"
    )
    op.execute(
        "ALTER TABLE flashcards DROP CONSTRAINT IF EXISTS ck_flashcards_interval_non_negative"
    )
    op.execute(
        "ALTER TABLE flashcards DROP CONSTRAINT IF EXISTS ck_flashcards_easiness_factor_positive"
    )
