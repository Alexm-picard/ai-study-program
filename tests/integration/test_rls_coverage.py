"""Integration test: RLS coverage over user-scoped tables.

RLS is the last-line defense against cross-tenant data leaks. If someone
adds a new table with a ``user_id`` column and forgets the corresponding
``ALTER TABLE ... ENABLE ROW LEVEL SECURITY`` + ``CREATE POLICY`` pair, the
mistake is silent: everything works in tests, authenticated queries still
return rows, and the first time it matters is in production.

This test introspects ``information_schema`` + ``pg_class`` against the
freshly-migrated schema and asserts:

  1. Every table owning a ``user_id`` column has RLS enabled.
  2. Every such table has at least one policy attached that references
     ``app.current_user_id`` (the GUC the app sets per request).
  3. ``chat_messages`` — which has no ``user_id`` column but must be
     owner-gated via its ``chat_sessions`` FK — has at least one policy.

Run with: ``pytest tests/integration/test_rls_coverage.py -m integration``.
"""

import pytest
from sqlalchemy import text

pytestmark = pytest.mark.integration


# Explicit allowlist of tables that legitimately lack a ``user_id`` column
# (global config, webhook dedup, rate-limit metadata, etc.). If a new global
# table is added, list it here so future grep/"this should have RLS" audits
# are loud about the decision.
_TABLES_WITHOUT_USER_ID_ARE_OK = frozenset(
    {
        "alembic_version",
        "chat_messages",  # owner derived via chat_sessions FK
        "study_packs",  # owner derived via pack_memberships.user_id
        "system_config",  # global configuration — no per-user partition
    }
)

# Tables that are owner-gated transitively (no ``user_id`` column but still
# need an RLS policy that traverses a FK to a user-scoped parent).
_INDIRECT_OWNER_TABLES = frozenset({"chat_messages"})

# KNOWN GAPS — tables that have a ``user_id`` column but where RLS has not
# yet been enabled in a migration. Tracked here so the test doesn't silently
# skip them: the assertions below compare (actual gap − known) against the
# empty set, so adding a brand-new table without RLS still fails loudly.
#
# Removing an entry from this set is the definition-of-done for the
# corresponding RLS-backfill migration — once RLS is enabled + policy
# attached + policy references app.current_user_id, drop the entry.
#
# Tracked via issue TODO-RLS-BACKFILL. The 3 tables flagged by Supabase
# Advisor as CRITICAL (study_packs, pack_memberships, editor_documents)
# are top priority.
_KNOWN_RLS_GAPS = frozenset(
    {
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
        "users",
    }
)


def _public_tables_with_user_id(conn) -> list[str]:
    rows = conn.execute(
        text(
            """
            SELECT DISTINCT table_name
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND column_name = 'user_id'
            ORDER BY table_name
            """
        )
    ).fetchall()
    return [r.table_name for r in rows]


def _all_public_tables(conn) -> list[str]:
    rows = conn.execute(
        text(
            """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public'
              AND table_type = 'BASE TABLE'
            ORDER BY table_name
            """
        )
    ).fetchall()
    return [r.table_name for r in rows]


def _rls_enabled_tables(conn) -> set[str]:
    rows = conn.execute(
        text(
            """
            SELECT c.relname AS table_name
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public'
              AND c.relkind = 'r'
              AND c.relrowsecurity = true
            """
        )
    ).fetchall()
    return {r.table_name for r in rows}


def _policies_by_table(conn) -> dict[str, list[str]]:
    rows = conn.execute(
        text(
            """
            SELECT schemaname, tablename, policyname, qual
            FROM pg_policies
            WHERE schemaname = 'public'
            """
        )
    ).fetchall()
    out: dict[str, list[str]] = {}
    for r in rows:
        out.setdefault(r.tablename, []).append(r.qual or "")
    return out


def test_every_user_scoped_table_has_rls_enabled(integration_db):
    """Any table with a ``user_id`` column must have RLS turned on —
    unless it's on the _KNOWN_RLS_GAPS list (tracked tech debt).
    """
    conn = integration_db.connection()

    user_scoped = set(_public_tables_with_user_id(conn))
    assert user_scoped, "expected at least one user-scoped table; schema empty?"

    rls_on = _rls_enabled_tables(conn)
    missing = user_scoped - rls_on - _KNOWN_RLS_GAPS
    assert not missing, (
        f"Tables with a user_id column but RLS disabled (and not on the "
        f"known-gaps list): {sorted(missing)}. Either add an ALTER TABLE "
        "... ENABLE ROW LEVEL SECURITY + CREATE POLICY in a new alembic "
        "migration mirroring 0004_restore_rls_policies, or add the table "
        "name to _KNOWN_RLS_GAPS with a justification."
    )

    # Inverse check: ensure _KNOWN_RLS_GAPS doesn't contain tables that
    # already have RLS. When a backfill migration lands and flips one of
    # the gap entries to RLS-on, the fix-up is to remove the stale entry.
    stale = _KNOWN_RLS_GAPS & rls_on
    assert not stale, (
        f"_KNOWN_RLS_GAPS contains tables that now have RLS enabled "
        f"({sorted(stale)}). Remove them from the set — the gap is closed."
    )


def test_every_user_scoped_table_has_at_least_one_policy(integration_db):
    """RLS-on with zero policies means *every* row is hidden. Catch that
    too — except for tracked gaps where RLS is known-off.
    """
    conn = integration_db.connection()
    user_scoped = set(_public_tables_with_user_id(conn))
    policies = _policies_by_table(conn)

    without_policy = {t for t in user_scoped if not policies.get(t)} - _KNOWN_RLS_GAPS
    assert not without_policy, (
        "Tables with RLS enabled but no policy attached (queries would return "
        f"zero rows for everyone): {sorted(without_policy)}"
    )


def test_user_scoped_policies_reference_the_current_user_guc(integration_db):
    """Each direct policy's qual expression must reference
    ``app.current_user_id`` — the session GUC the application SETs per
    request. A policy that doesn't reference it is either a bug or a
    ``USING (true)`` no-op.
    """
    conn = integration_db.connection()
    user_scoped = _public_tables_with_user_id(conn)
    policies = _policies_by_table(conn)

    bad: list[tuple[str, str]] = []
    for table in user_scoped:
        # Skip tables with no RLS yet — they're tracked in _KNOWN_RLS_GAPS
        # above and their policies (or lack thereof) aren't the subject of
        # this test.
        if table in _KNOWN_RLS_GAPS:
            continue
        quals = policies.get(table, [])
        if not any("app.current_user_id" in q for q in quals):
            # Indirect ownership tables may reference the GUC via a subquery
            # through a joined parent; skip them here. Direct tables must
            # reference it at the top level.
            if table in _INDIRECT_OWNER_TABLES:
                continue
            bad.append((table, ", ".join(quals) or "<no quals>"))

    assert not bad, "Policies on user-scoped tables must reference app.current_user_id: " f"{bad}"


def test_indirect_owner_tables_have_a_policy(integration_db):
    """Tables that are owner-gated via FK (e.g. chat_messages) must still
    have at least one policy, even though they lack a ``user_id`` column.
    """
    conn = integration_db.connection()
    policies = _policies_by_table(conn)
    for table in _INDIRECT_OWNER_TABLES:
        if table not in _all_public_tables(conn):
            continue  # table not in this schema
        assert policies.get(table), (
            f"{table} is an indirect-owner table but has no RLS policy. "
            "Add one that traverses its FK to a user-scoped parent."
        )


def test_unknown_tables_without_user_id_are_acknowledged(integration_db):
    """Guardrail: if a new table lands in public/ without a ``user_id`` and
    without being on the allowlist, fail loudly so the author has to choose
    between adding ``user_id`` + RLS or explicitly opting out here.
    """
    conn = integration_db.connection()
    all_tables = set(_all_public_tables(conn))
    user_scoped = set(_public_tables_with_user_id(conn))
    unaccounted = all_tables - user_scoped - _TABLES_WITHOUT_USER_ID_ARE_OK
    assert not unaccounted, (
        f"New tables without user_id must be explicitly acknowledged in "
        f"_TABLES_WITHOUT_USER_ID_ARE_OK or gain a user_id column + RLS: "
        f"{sorted(unaccounted)}"
    )
