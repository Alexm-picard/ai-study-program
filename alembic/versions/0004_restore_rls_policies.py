"""Restore RLS policies on user-scoped tables.

RLS ensures that no matter how the DB is queried, each row is only visible to
the user that owns it.  The application sets ``app.current_user_id`` via
``SET LOCAL app.current_user_id = '<uuid>'`` at the start of each transaction.

Revision ID: 0004_restore_rls
Revises: 0003_chunk_metadata_jsonb
Create Date: 2026-04-18
"""

from alembic import op

revision = "0004_restore_rls"
down_revision = "0003_chunk_metadata_jsonb"
branch_labels = None
depends_on = None

# Tables with a direct user_id column — policy can check it directly.
_DIRECT_TABLES = ["documents", "chunks", "flashcards", "chat_sessions"]

# chat_messages has no user_id; ownership is derived from its chat_sessions row.
_INDIRECT_TABLES = ["chat_messages"]


def upgrade() -> None:
    # Postgres does not support `CREATE POLICY IF NOT EXISTS`, so drop any
    # pre-existing policy with the same name first to make the migration
    # idempotent on re-runs.
    for table in _DIRECT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"DROP POLICY IF EXISTS user_isolation ON {table}")
        op.execute(
            f"""
            CREATE POLICY user_isolation ON {table}
            USING (user_id = current_setting('app.current_user_id', true)::uuid)
            """
        )

    # chat_messages: ownership is indirect via chat_sessions.session_id.
    op.execute("ALTER TABLE chat_messages ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE chat_messages FORCE ROW LEVEL SECURITY")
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


def downgrade() -> None:
    for table in _INDIRECT_TABLES + list(reversed(_DIRECT_TABLES)):
        op.execute(f"DROP POLICY IF EXISTS user_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
