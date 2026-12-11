"""Add the restricted role that authenticated requests run as.

Background:

Migrations 0004 / 0007 / 0009 put ``user_isolation`` policies on every
user-scoped table, with FORCE ROW LEVEL SECURITY. FORCE makes a table's
*owner* subject to its policies, but a role with BYPASSRLS (or a superuser)
still skips them. Supabase's ``postgres`` role, which the app connects as,
has BYPASSRLS, so the policies never applied to application queries.

This migration creates ``app_user`` (NOLOGIN, NOBYPASSRLS). When the
``RLS_DB_ROLE`` setting names it, ``models.database`` switches each
authenticated transaction to it and the policies take effect.

It also adds the policies that legitimate cross-user access needs. The
original ones only let owners see their own rows, which would hide shared
documents and study-pack members once they are enforced:

* editor_documents: collaborators read; ``editor`` collaborators update
* editor_document_collaborators: the document owner manages all rows;
  anyone with access to the document reads them
* pack_memberships: members read each other; the pack owner deletes

The membership checks live in SECURITY DEFINER functions because a policy
that queries another RLS-protected table, whose policy queries back, fails
with "infinite recursion detected in policy".

Finally, it enables RLS on tables that had none. Supabase grants its public
``anon`` role full access to tables in ``public``, so a table without RLS is
open to anyone holding the project's anon key.

Revision ID: 0011_request_role_for_rls
Revises: 0010_drop_drive_file_id
Create Date: 2026-12-10
"""

# ruff: noqa: S608 - every interpolated value below is a constant in this file.

from alembic import op

revision = "0011_request_role_for_rls"
down_revision = "0010_drop_drive_file_id"
branch_labels = None
depends_on = None

_ROLE = "app_user"
_CURRENT_USER_ID = "nullif(current_setting('app.current_user_id', true), '')::uuid"

# name → (argument, body). Each answers one question about the acting user.
_FUNCTIONS = {
    "app_owns_doc": (
        "target_doc",
        f"""
        SELECT EXISTS (
            SELECT 1 FROM editor_documents
            WHERE doc_id = target_doc AND user_id = {_CURRENT_USER_ID}
        )
        """,
    ),
    "app_collaborates_on_doc": (
        "target_doc",
        f"""
        SELECT EXISTS (
            SELECT 1 FROM editor_document_collaborators
            WHERE doc_id = target_doc AND user_id = {_CURRENT_USER_ID}
        )
        """,
    ),
    "app_can_edit_doc": (
        "target_doc",
        f"""
        SELECT EXISTS (
            SELECT 1 FROM editor_document_collaborators
            WHERE doc_id = target_doc
              AND user_id = {_CURRENT_USER_ID}
              AND permission = 'editor'
        )
        """,
    ),
    "app_in_pack": (
        "target_pack",
        f"""
        SELECT EXISTS (
            SELECT 1 FROM pack_memberships
            WHERE pack_id = target_pack AND user_id = {_CURRENT_USER_ID}
        )
        """,
    ),
    "app_owns_pack": (
        "target_pack",
        f"""
        SELECT EXISTS (
            SELECT 1 FROM study_packs
            WHERE pack_id = target_pack AND owner_user_id = {_CURRENT_USER_ID}
        )
        """,
    ),
}

# (table, policy, command, USING, WITH CHECK)
_POLICIES = [
    ("editor_documents", "collaborator_read", "SELECT", "app_collaborates_on_doc(doc_id)", None),
    (
        "editor_documents",
        "collaborator_edit",
        "UPDATE",
        "app_can_edit_doc(doc_id)",
        "app_can_edit_doc(doc_id)",
    ),
    (
        "editor_document_collaborators",
        "doc_owner_manage",
        "ALL",
        "app_owns_doc(doc_id)",
        "app_owns_doc(doc_id)",
    ),
    (
        "editor_document_collaborators",
        "doc_peer_read",
        "SELECT",
        "app_collaborates_on_doc(doc_id)",
        None,
    ),
    ("pack_memberships", "pack_peer_read", "SELECT", "app_in_pack(pack_id)", None),
    ("pack_memberships", "pack_owner_delete", "DELETE", "app_owns_pack(pack_id)", None),
    # Not user-scoped: handlers check pack access themselves, and joining looks
    # a pack up by invite code before the user is a member.
    ("study_packs", "app_access", "ALL", "true", "true"),
    ("system_config", "app_read", "SELECT", "true", None),
]

# Tables that had no RLS. ``_flashcard_dedup_deletions`` only exists in
# databases that ran the one-off flashcard dedup.
_NEWLY_PROTECTED = [
    "study_packs",
    "system_config",
    "processed_messages",
    "_flashcard_dedup_deletions",
]


def upgrade() -> None:
    op.execute(f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{_ROLE}') THEN
                CREATE ROLE {_ROLE} NOLOGIN NOBYPASSRLS;
            END IF;
        END $$
        """)
    # Membership is what lets the connecting role SET ROLE to it.
    op.execute(f"GRANT {_ROLE} TO CURRENT_USER")
    op.execute(f"GRANT USAGE ON SCHEMA public TO {_ROLE}")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {_ROLE}")
    op.execute(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {_ROLE}")
    op.execute(f"REVOKE ALL ON alembic_version FROM {_ROLE}")
    # Cover tables and sequences that later migrations create.
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {_ROLE}"
    )
    op.execute(
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO {_ROLE}"
    )

    for name, (argument, body) in _FUNCTIONS.items():
        op.execute(f"""
            CREATE OR REPLACE FUNCTION {name}({argument} uuid) RETURNS boolean
            LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp
            AS $$ {body} $$
            """)
        op.execute(f"REVOKE ALL ON FUNCTION {name}(uuid) FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {name}(uuid) TO {_ROLE}")
        # Supabase's default privileges also grant EXECUTE to its API roles.
        op.execute(f"""
            DO $$
            DECLARE api_role text;
            BEGIN
                FOR api_role IN
                    SELECT rolname FROM pg_roles WHERE rolname IN ('anon', 'authenticated')
                LOOP
                    EXECUTE format('REVOKE ALL ON FUNCTION {name}(uuid) FROM %I', api_role);
                END LOOP;
            END $$
            """)

    for table in _NEWLY_PROTECTED:
        op.execute(f"ALTER TABLE IF EXISTS {table} ENABLE ROW LEVEL SECURITY")

    for table, policy, command, using, check in _POLICIES:
        op.execute(f"DROP POLICY IF EXISTS {policy} ON {table}")
        with_check = f"WITH CHECK ({check})" if check else ""
        op.execute(
            f"CREATE POLICY {policy} ON {table} FOR {command} TO {_ROLE} "
            f"USING ({using}) {with_check}"
        )


def downgrade() -> None:
    for table, policy, *_ in _POLICIES:
        op.execute(f"DROP POLICY IF EXISTS {policy} ON {table}")
    # RLS stays enabled on _NEWLY_PROTECTED: the connecting role is unaffected,
    # and disabling it would reopen those tables to Supabase's anon role.
    for name in _FUNCTIONS:
        op.execute(f"DROP FUNCTION IF EXISTS {name}(uuid)")
    # Drops the role's grants and default privileges in this database.
    op.execute(f"DROP OWNED BY {_ROLE}")
    op.execute(f"DROP ROLE IF EXISTS {_ROLE}")
