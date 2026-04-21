"""Enable RLS on all public tables

All data access goes through the FastAPI backend using the Supabase service role key,
which bypasses RLS. Enabling RLS with no permissive policies blocks direct anon/public
access via PostgREST while leaving the backend unaffected.

Revision ID: q0r1s2t3u4v5
Revises: p9q0r1s2t3u4
Create Date: 2026-03-25
"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "q0r1s2t3u4v5"
down_revision = "p9q0r1s2t3u4"
branch_labels = None
depends_on = None

# Tables that need RLS enabled. The service role key bypasses RLS so the
# backend is unaffected. No permissive policies are added — anon/public
# connections via PostgREST will be denied by default.
_TABLES = [
    "alembic_version",
    "oauth_tokens",
    "audit_logs",
    "api_usage",
    "budget_limits",
    "system_config",
    "users",
    "documents",
    "flashcards",
    "study_sessions",
    "chat_sessions",
    "chat_messages",
    "user_preferences",
]


def upgrade() -> None:
    for table in _TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")


def downgrade() -> None:
    for table in _TABLES:
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
