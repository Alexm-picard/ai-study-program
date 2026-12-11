# ADR 0013 — Per-request RLS GUC as the authorization backstop

**Status**: Accepted
**Date**: 2026-04-23
**Author**: Alex Picard
**Affects**: `api/middleware.py`, `models/database.py`, `alembic/versions/0004_restore_rls_policies.py`, every user-scoped table

---

## Context

StudyForesight is a multi-tenant app on a single shared Supabase Postgres
instance. Every user-scoped query — documents, chunks, flashcards, chat
sessions, chat messages — carries some ownership constraint. The naive
approach is "every handler / query filters by `user_id`." In practice:

- Filters get omitted under deadline pressure (a single forgotten
  `WHERE user_id = ?` leaks cross-tenant rows).
- New tables get added without the filter pattern being propagated.
- Worst-case leaks are silent — they surface as a user seeing someone
  else's data, and only the victim notices.

We wanted a backstop so that even if every handler filter were removed,
the database itself would refuse to return another user's rows.

Options considered:

1. **Schema-per-tenant** — one Postgres schema per user. Correct but
   unworkable at B2C scale (Postgres struggles past ~10k schemas, and
   migrations become a fan-out nightmare).
2. **Supabase Auth + built-in RLS** — RLS policies keyed off
   `auth.uid()`. Not usable: Clerk is the IdP, not Supabase Auth, so
   `auth.uid()` is never set.
3. **Per-request session GUC + RLS policies** (chosen). Each request
   opens a connection, sets `app.current_user_id` via `SET LOCAL`, and
   RLS policies filter on `current_setting('app.current_user_id')`.

---

## Decision

**Use per-request `SET LOCAL app.current_user_id = <uuid>` as the RLS
GUC, with policies on every user-scoped table.**

- `api/middleware.py` sets the GUC at the start of each authenticated
  request, scoped to the transaction via `SET LOCAL`.
- `alembic/versions/0004_restore_rls_policies.py` enables RLS and creates
  the `USING (user_id = current_setting('app.current_user_id')::uuid)`
  policy on every direct-owner table.
- `chat_messages` has no `user_id` column — its policy traverses the FK
  to `chat_sessions` and checks the parent's owner.

---

## Consequences

### Positive

- Any forgotten application-layer filter is silently compensated by the
  database: zero rows returned to the wrong user, period.
- Makes the security property explicit at the schema level. A reviewer
  reading the migration can see "yes, this table is owner-gated."
- Survives ad-hoc SQL (e.g. someone running a query in a REPL with the
  same connection pool) as long as the GUC is set.

### Negative

- Every request pays for one extra round-trip (`SET LOCAL`). Mitigated
  by pooling and by the fact that it runs on the same transaction as
  the handler's DB work.
- Connection pooling against Supabase's pgBouncer must be in transaction
  mode (or session mode) — statement-pool mode breaks `SET LOCAL` because
  `SET LOCAL` scope is the current transaction.
- New tables can slip through without RLS unless discipline is enforced
  in code review. This risk is addressed by
  `tests/integration/test_rls_coverage.py`, which introspects
  `information_schema` + `pg_policies` and fails CI when a new
  `user_id`-bearing table lacks RLS or a policy.

### Deferred

- A future ADR will cover **RLS under the worker path** (QStash-delivered
  background jobs). Today the worker opens its own SessionLocal and does
  not set the GUC — it relies on queries that explicitly filter by
  `user_id` / `document_id`. That's acceptable because the worker is
  invoked with a trusted message, but it's a second guarantee path and
  worth documenting separately.

---

## Amendment (2026-12-10): the GUC alone did not enforce anything

The decision above assumed `FORCE ROW LEVEL SECURITY` was enough. It makes a
table's *owner* subject to its policies, but a role with `BYPASSRLS` still
skips them, and Supabase's `postgres` role, which the app connects as, has it.
The policies existed and their tests passed, because the tests switched to a
restricted role; application queries never did. Isolation in production rested
on the handlers' own `user_id` filters.

**Change.** Migration 0011 adds `app_user`, a `NOLOGIN NOBYPASSRLS` role. When
`RLS_DB_ROLE=app_user` is set, `set_rls_user` sets the role along with the GUC,
both transaction-local, and `after_begin` re-applies them after a commit.

**What stays privileged.** Sessions with no signed-in user (the JWT lookup,
webhooks, workers, audit logging) keep the connecting role. This narrows the
guarantee to authenticated request queries, which is where a forgotten filter
would leak.

**Cross-user access.** Shared documents and study packs have their own policies.
Invite-by-email, share links, collaborator emails and pack streaks use
`rls_bypass` after the handler has authorised them.

**Rollout.** Apply the migration, then set the variable. Until it is set,
behaviour is unchanged; clearing it is the rollback.

**Also found.** `study_packs`, `processed_messages` and one leftover table had
no RLS, while Supabase grants its public `anon` role full access to tables in
`public`. Migration 0011 enables RLS on them.

---

## Verification

- Unit: `tests/test_rls_guc.py` and `tests/test_rls_bypass.py` check the
  statements issued; SQLite has no RLS to enforce.
- Integration: `tests/integration/test_rls_request_role.py` sends requests
  through the real routers on Postgres with the role enabled.
- Integration: `tests/integration/test_rls_coverage.py` asserts every
  user-scoped table has RLS on, has at least one policy, and that the
  policy qual references `app.current_user_id`. Also asserts that any
  new public-schema table without `user_id` is on the explicit allowlist.

---

## Related

- ADR 0004 (Query Expansion Strategy) — unrelated but co-located.
- `docs/deployment/SECRET_ROTATION.md` — different security-at-rest
  concern (OAuth tokens), independent of this ADR.
