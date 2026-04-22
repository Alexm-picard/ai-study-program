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

_TABLES = ["documents", "chunks", "flashcards", "chat_sessions", "chat_messages"]


def upgrade() -> None:
    # Postgres does not support `CREATE POLICY IF NOT EXISTS`, so drop any
    # pre-existing policy with the same name first to make the migration
    # idempotent on re-runs.
    for table in _TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"DROP POLICY IF EXISTS user_isolation ON {table}")
        op.execute(
            f"""
            CREATE POLICY user_isolation ON {table}
            USING (user_id = current_setting('app.current_user_id', true)::uuid)
            """
        )


def downgrade() -> None:
    for table in reversed(_TABLES):
        op.execute(f"DROP POLICY IF EXISTS user_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
