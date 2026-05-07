"""Complete RLS backfill on the 11 tracked-gap tables.

Closes the tech debt encoded in ``tests/integration/test_rls_coverage.py``'s
``_KNOWN_RLS_GAPS`` set. Each table below has a ``user_id`` column (direct
ownership) and gets the same ``user_isolation`` policy pattern established
in ``0004_restore_rls_policies``:

    ALTER TABLE <t> ENABLE ROW LEVEL SECURITY
    ALTER TABLE <t> FORCE ROW LEVEL SECURITY
    CREATE POLICY user_isolation ON <t>
        USING (user_id = current_setting('app.current_user_id', true)::uuid)

``current_setting(..., true)`` (the ``missing_ok=true`` form) returns NULL
when the GUC is unset, which fails the uuid cast and hides all rows — the
correct behaviour outside a request context (background jobs, migrations,
psql).

The ``users`` table is a special case: the user_id column *is* the PK, so
the policy shape is the same but we also grant full row visibility to the
authenticated user. Internal service queries that need to read across
users (e.g. the Clerk webhook looking up by clerk_user_id) must set the
GUC or use a role that bypasses RLS — the app uses ``set_rls_user`` at the
start of each request transaction (see ``models/database.py``).

NOTE — the ``users``, ``audit_logs``, and ``budget_limits`` tables have
rows with ``user_id IS NULL`` (system-scope audit events, global default
budget limit). The policy hides these from user queries by design — those
rows are only visible to administrative code paths that bypass RLS.

Revision ID: 0007_rls_backfill
Revises: 0006_processed_messages
Create Date: 2026-04-23
"""

from alembic import op

revision = "0007_rls_backfill"
down_revision = "0006_processed_messages"
branch_labels = None
depends_on = None

# Tables with a direct ``user_id`` column. Same policy shape for all.
_DIRECT_TABLES = [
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
    # Direct-ownership tables: user_id equality against the GUC.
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

    # users.user_id is the PK — same policy shape but note that internal
    # service code (Clerk webhook, admin scripts) must bypass RLS via a
    # role grant or by wrapping in SET LOCAL app.current_user_id.
    op.execute("ALTER TABLE users ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE users FORCE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS user_isolation ON users")
    op.execute(
        """
        CREATE POLICY user_isolation ON users
        USING (user_id = current_setting('app.current_user_id', true)::uuid)
        """
    )


def downgrade() -> None:
    # Reverse order, strip FORCE first then disable RLS.
    op.execute("DROP POLICY IF EXISTS user_isolation ON users")
    op.execute("ALTER TABLE users NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE users DISABLE ROW LEVEL SECURITY")

    for table in reversed(_DIRECT_TABLES):
        op.execute(f"DROP POLICY IF EXISTS user_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
