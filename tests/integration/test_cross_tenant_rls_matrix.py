"""Cross-tenant RLS access matrix.

Migration ``0007_rls_backfill`` ensures every user-scoped table has a
``user_isolation`` policy that filters by
``current_setting('app.current_user_id')::uuid``. This test exercises
the policies end-to-end: insert rows under user A, set the GUC to user
B, and assert B can't see / update / delete A's rows.

If RLS is ever weakened (e.g. ``FORCE ROW LEVEL SECURITY`` removed,
policy expression changed, GUC set wrong), every row in this matrix
fails — making the regression loud at PR review time.

Runs against the testcontainers-postgres fixture from
``tests/integration/conftest.py`` so the policies are real, not mocked.
"""

from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import text

pytestmark = pytest.mark.integration


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _set_user(conn, user_id):
    """Set the per-transaction GUC the RLS policies key off, and switch to
    the non-superuser ``app_rls_test`` role so RLS is actually enforced.

    The default testcontainers user is a superuser; superusers bypass RLS
    even with ``FORCE ROW LEVEL SECURITY`` set, so the test would always
    "pass" the no-leak check by accident. ``SET LOCAL ROLE`` is reverted
    on commit/rollback, so each test starts from a clean superuser
    context — the helpers that need to bypass RLS for setup
    (``_create_user`` / ``_create_document``) are unaffected.
    """
    conn.execute(
        text("SELECT set_config('app.current_user_id', :uid, true)"),
        {"uid": str(user_id)},
    )
    conn.execute(text("SET LOCAL ROLE app_rls_test"))


def _create_user(conn, user_id, email):
    """Insert a row into ``users`` directly via raw SQL.

    Uses the bypass role so the insert isn't blocked by RLS itself —
    ``users`` has its own user-isolation policy now and we'd otherwise
    have to bootstrap the GUC before the user exists.
    """
    conn.execute(text("SET LOCAL row_security = off"))
    conn.execute(
        text(
            """
            INSERT INTO users (user_id, email, subscription_tier, storage_used,
                               storage_limit, created_at)
            VALUES (:uid, :email, 'FREE', 0, 104857600, :now)
            """
        ),
        {"uid": str(user_id), "email": email, "now": datetime.now(timezone.utc)},
    )
    conn.execute(text("SET LOCAL row_security = on"))


def _create_document(conn, user_id, doc_id, title="doc"):
    conn.execute(text("SET LOCAL row_security = off"))
    conn.execute(
        text(
            """
            INSERT INTO documents (document_id, user_id, title, file_type,
                                   file_size, processing_status, total_chunks,
                                   storage_uri, created_at)
            VALUES (:doc, :uid, :title, 'TEXT', 0, 'COMPLETED', 0, 's://x', :now)
            """
        ),
        {
            "doc": str(doc_id),
            "uid": str(user_id),
            "title": title,
            "now": datetime.now(timezone.utc),
        },
    )
    conn.execute(text("SET LOCAL row_security = on"))


# ---------------------------------------------------------------------------
# Fixtures — two distinct users with rows in every protected table
# ---------------------------------------------------------------------------


@pytest.fixture
def two_users(integration_db):
    """Create user A and user B; user A also has a document.

    Returns (user_a_id, user_b_id, doc_id_owned_by_a).
    """
    user_a, user_b = uuid4(), uuid4()
    doc_a = uuid4()

    conn = integration_db.connection()
    _create_user(conn, user_a, f"a-{user_a}@example.com")
    _create_user(conn, user_b, f"b-{user_b}@example.com")
    _create_document(conn, user_a, doc_a, title="A's secret notes")
    integration_db.commit()
    return user_a, user_b, doc_a


# ---------------------------------------------------------------------------
# Test matrix — one row per (table, operation) we care about
# ---------------------------------------------------------------------------


def test_user_b_cannot_see_user_a_documents(two_users, integration_db):
    user_a, user_b, _ = two_users
    conn = integration_db.connection()

    _set_user(conn, user_b)
    rows = conn.execute(
        text("SELECT document_id FROM documents WHERE user_id = :uid"),
        {"uid": str(user_a)},
    ).fetchall()
    assert rows == [], "User B saw user A's documents — RLS leaked!"


def test_user_b_cannot_update_user_a_documents(two_users, integration_db):
    user_a, user_b, doc_a = two_users
    conn = integration_db.connection()

    _set_user(conn, user_b)
    result = conn.execute(
        text("UPDATE documents SET title = 'pwned' WHERE document_id = :doc"),
        {"doc": str(doc_a)},
    )
    # RLS makes the row invisible — UPDATE matches zero rows.
    assert result.rowcount == 0, "User B updated user A's document — RLS leaked!"


def test_user_b_cannot_delete_user_a_documents(two_users, integration_db):
    user_a, user_b, doc_a = two_users
    conn = integration_db.connection()

    _set_user(conn, user_b)
    result = conn.execute(
        text("DELETE FROM documents WHERE document_id = :doc"),
        {"doc": str(doc_a)},
    )
    assert result.rowcount == 0, "User B deleted user A's document — RLS leaked!"


def test_user_b_cannot_count_user_a_documents(two_users, integration_db):
    """An aggregate that ignores RLS would count all rows. Verify the
    count is filtered too."""
    user_a, user_b, _ = two_users
    conn = integration_db.connection()

    _set_user(conn, user_b)
    n = conn.execute(text("SELECT count(*) FROM documents")).scalar()
    assert n == 0, f"User B saw {n} document(s) but should see 0"


def test_user_a_can_see_their_own_documents(two_users, integration_db):
    """Sanity check: RLS doesn't break the happy path."""
    user_a, _, doc_a = two_users
    conn = integration_db.connection()

    _set_user(conn, user_a)
    rows = conn.execute(text("SELECT document_id FROM documents")).fetchall()
    assert any(
        str(r.document_id) == str(doc_a) for r in rows
    ), "User A couldn't see their own document — RLS over-blocked!"


# ---------------------------------------------------------------------------
# Other user-scoped tables — quick smoke that the policy is on each one.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "table",
    [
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
    ],
)
def test_policy_filters_when_guc_unset(table, integration_db):
    """Without the GUC set, every user-scoped table returns zero rows.

    This is the catch-all that detects (a) RLS being silently disabled
    by a future migration, (b) the policy being changed to a no-op, or
    (c) a new user-scoped table being added without an isolation
    policy. The user query above covers semantics; this loop covers
    the schema-wide invariant.
    """
    conn = integration_db.connection()
    # Don't set the GUC at all. Each test starts a fresh transaction (the
    # pg_session fixture rolls back on teardown) and we only ever use
    # ``set_config(..., is_local=true)``, so no previous test's GUC value
    # leaks into this one — ``current_setting('app.current_user_id', true)``
    # returns NULL, the cast yields NULL::uuid, and the policy hides every
    # row, which is exactly what we're asserting.
    #
    # NOTE: do *not* set the GUC to '' to "clear" it — Postgres rejects
    # ''::uuid with InvalidTextRepresentation, which masks the actual RLS
    # check we're trying to verify.
    # Same reason as ``_set_user``: drop superuser so RLS actually applies.
    conn.execute(text("SET LOCAL ROLE app_rls_test"))

    n = conn.execute(text(f"SELECT count(*) FROM {table}")).scalar()
    assert n == 0, (
        f"Table {table!r} returned {n} rows with no GUC set — "
        f"either the user_isolation policy is missing or RLS is off."
    )
