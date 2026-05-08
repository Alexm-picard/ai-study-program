"""Make user_isolation policies safe against empty/unset RLS GUC.

Background:

The previous policies (0004_restore_rls and 0007_rls_backfill) used::

    USING (user_id = current_setting('app.current_user_id', true)::uuid)

The intent was that ``current_setting(name, true)`` returns NULL when
the GUC is unset, NULL::uuid is NULL, and the comparison evaluates to
NULL (filtered as not-true) — hiding every row.

In practice Postgres doesn't return NULL for an *unset* custom GUC: it
returns the empty string ``''``. ``''::uuid`` is not a valid cast and
raises ``InvalidTextRepresentation``, which surfaces as a 500 from any
endpoint that runs without ``set_rls_user`` having been called first
(background jobs, admin scripts, the integration test suite). This is
brittle and easy to trip accidentally.

Fix: wrap the GUC value in ``nullif(..., '')`` so the cast input is
either a real UUID string or NULL. NULL::uuid is NULL, the equality
yields NULL, the row is filtered. Same security semantics, no crash.

The ``users`` table policy uses the same pattern (its ``user_id`` is
the PK rather than a FK, but the comparison shape is identical).

Revision ID: 0009_rls_empty_guc_safe
Revises: 0008_check_constraints
Create Date: 2026-05-08
"""

from alembic import op

revision = "0009_rls_empty_guc_safe"
down_revision = "0008_check_constraints"
branch_labels = None
depends_on = None

# All tables with the ``user_isolation`` policy keyed off
# ``current_setting('app.current_user_id', ...)``. Order doesn't matter —
# each policy is independently dropped + recreated.
_DIRECT_TABLES = [
    # 0004_restore_rls
    "documents",
    "chunks",
    "flashcards",
    "chat_sessions",
    # 0007_rls_backfill
    "users",
    "api_usage",
    "audit_logs",
    "budget_limits",
    "editor_doc_chunks",
    "editor_document_collaborators",
    "editor_documents",
    "oauth_tokens",
    "pack_memberships",
    "study_sessions",
    "user_preferences",
]


def upgrade() -> None:
    for table in _DIRECT_TABLES:
        op.execute(f"DROP POLICY IF EXISTS user_isolation ON {table}")
        op.execute(
            f"""
            CREATE POLICY user_isolation ON {table}
            USING (
                user_id = nullif(current_setting('app.current_user_id', true), '')::uuid
            )
            """
        )

    # chat_messages keeps its indirect-ownership shape but the inner
    # comparison still needs the same nullif treatment.
    op.execute("DROP POLICY IF EXISTS user_isolation ON chat_messages")
    op.execute(
        """
        CREATE POLICY user_isolation ON chat_messages
        USING (
            EXISTS (
                SELECT 1 FROM chat_sessions
                WHERE chat_sessions.session_id = chat_messages.session_id
                  AND chat_sessions.user_id = nullif(current_setting('app.current_user_id', true), '')::uuid
            )
        )
        """
    )


def downgrade() -> None:
    # Restore the previous (brittle) form for cleanliness if someone
    # rolls back. Same security shape minus the empty-string guard.
    for table in _DIRECT_TABLES:
        op.execute(f"DROP POLICY IF EXISTS user_isolation ON {table}")
        op.execute(
            f"""
            CREATE POLICY user_isolation ON {table}
            USING (user_id = current_setting('app.current_user_id', true)::uuid)
            """
        )

    op.execute("DROP POLICY IF EXISTS user_isolation ON chat_messages")
    op.execute(
        """
        CREATE POLICY user_isolation ON chat_messages
        USING (
            EXISTS (
                SELECT 1 FROM chat_sessions
                WHERE chat_sessions.session_id = chat_messages.session_id
                  AND chat_sessions.user_id = current_setting('app.current_user_id', true)::uuid
            )
        )
        """
    )
