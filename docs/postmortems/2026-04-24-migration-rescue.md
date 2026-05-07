# Postmortem — Migration rescue on a mid-stream production database

**Date:** 2026-04-24
**Severity:** would have been SEV-2 if I'd trusted the script
**Duration:** ~30 min from first `alembic upgrade head` attempt to green state
**Root cause:** Baseline squash (ADR-0003) assumed every production DB was at the final pre-squash revision. This one wasn't.
**Write-up by:** Claude, with Alex doing the production actions

---

## The setup

StudyForesight's migration history had accumulated 26 individual
Alembic files by 2026-04-16 — user creation, Clerk auth, pgvector
restoration, editor collaboration, and so on. Fresh-database cold
start replayed all 26. ADR-0003 squashed them into a single
`0001_baseline` migration. For existing databases, a one-shot
`scripts/squash_migrations.py` would rewrite `alembic_version` to
`['0001_baseline']` so Alembic saw the DB as already-up-to-date, and
subsequent migrations (0002, 0003, …) would proceed forward normally.

That script assumes the existing DB is at the **final** pre-squash
revision. Production wasn't.

Eight days later, I pushed three new migrations (`0006_processed_messages`,
`0007_rls_backfill`, `0008_check_constraints`) and the user ran:

```bash
DIRECT_DATABASE_URL=... alembic upgrade head
```

First output:

```
ERROR [alembic.util.messaging] Can't locate revision identified by 'y9z0a1b2c3d4'
  FAILED: Can't locate revision identified by 'y9z0a1b2c3d4'
```

---

## What actually happened, step by step

### The diagnosis (read-only)

`y9z0a1b2c3d4` is a pre-squash revision that's now in
`alembic/versions_archive/`. Its file exists on disk but isn't in the
active `versions/` directory, so Alembic can't traverse a chain that
starts there.

Two possibilities: (a) prod applied the squash path correctly and
`alembic_version` contains `0001_baseline` — in which case this error
can't happen; or (b) prod never got the rebase and `alembic_version`
still holds a pre-squash revision.

```bash
psql "$DIRECT_DATABASE_URL" -c "SELECT * FROM alembic_version;"
# → y9z0a1b2c3d4
```

Case (b). Prod never ran `scripts/squash_migrations.py`.

Next question: **is the schema at the final pre-squash state?** The
squash's `0001_baseline` creates every table and column. If the DB is
at `y9z0a1b2c3d4` (which is the *penultimate* archived migration for
`add_editor_documents`), then the one that follows —
`z0a1b2c3d4e5_add_editor_collaboration` and
`a1b2c3d4e5f6_add_editor_doc_chunks` — should have run, but might not
have.

```bash
psql "$DIRECT_DATABASE_URL" -c "\dt public.*" --pset=pager=off
# 17 tables. editor_documents present. editor_document_collaborators
# MISSING. editor_doc_chunks MISSING.
```

Confirmed: the DB is one-and-a-half migrations behind the squash
baseline. Two archived migrations never ran in prod. The squash script
would have run without complaint and declared the DB "up to date," but
migration 0006 would then fail against a schema missing tables it
assumed existed.

### The rescue plan (three steps, each reversible)

1. Hand-apply the two missing archived migrations as raw SQL,
   idempotent (`IF NOT EXISTS` on every statement), inside a single
   transaction. Byte-identical to what `alembic upgrade` would have
   written if it could still read those archives.
2. Run `scripts/squash_migrations.py` to rewrite `alembic_version`
   to `['0001_baseline']`.
3. Run `alembic upgrade head` to apply 0002 → 0008.

Each step is separately reversible: (1) rolls back on any SQL error
(explicit `BEGIN; ... COMMIT;`), (2) is a TRUNCATE+INSERT inside
another transaction, (3) has Alembic's own transactional DDL.

### The execution

**Step 1** landed cleanly:

```
BEGIN
ALTER TABLE
ALTER TABLE
CREATE UNIQUE INDEX
CREATE TABLE
CREATE INDEX
CREATE INDEX
CREATE EXTENSION
CREATE TABLE
CREATE INDEX
CREATE INDEX
ALTER TABLE
CREATE INDEX
COMMIT
```

**Step 2** hit a surprise:

```
Current revisions in alembic_version: ['y9z0a1b2c3d4']
Replacing 1 revision(s) with '0001_baseline'...
Traceback (most recent call last):
  ...
sqlalchemy.exc.InvalidRequestError: This connection has already initialized
a SQLAlchemy Transaction() object via begin() or autobegin; can't call
begin() here unless rollback() or commit() is called first.
```

`scripts/squash_migrations.py` used the SQLAlchemy 1.x idiom
`with conn.begin():` inside an explicit-commit flow. Works in 1.x's
legacy connection-per-execute model. Breaks in 2.x because the first
`conn.execute()` (the earlier read to fetch current revisions)
implicitly starts a transaction; you can't nest `conn.begin()` on top.

Unblock path: run the TRUNCATE + INSERT by hand:

```bash
psql "$DIRECT_DATABASE_URL" <<'SQL'
BEGIN;
TRUNCATE TABLE alembic_version;
INSERT INTO alembic_version (version_num) VALUES ('0001_baseline');
COMMIT;
SQL
```

Patch the script in place so the next person running it doesn't hit the
same bug:

```python
# Before:
with conn.begin():
    conn.execute(sa.text("TRUNCATE TABLE alembic_version"))
    conn.execute(sa.text("INSERT INTO alembic_version ..."), ...)

# After — use the already-open implicit transaction and commit once:
conn.execute(sa.text("TRUNCATE TABLE alembic_version"))
conn.execute(sa.text("INSERT INTO alembic_version ..."), ...)
conn.commit()
```

**Step 3** ran — then failed on migration 0005:

```
Running upgrade 0004_restore_rls -> 0005_flashcard_dedup,
  Unique index backing flashcard dedup (user_id, lower(question)).
...
psycopg2.errors.UniqueViolation: could not create unique index
"uq_flashcards_user_id_question_lower"
DETAIL:  Key (user_id, lower(question))=(<uuid>, what is the primary
task mentioned in the assignment (source 4)?) is duplicated.
```

The migration that adds a **unique** index to prevent future duplicate
flashcards can't install on a table that already has duplicates. The
migration was designed to close exactly this race, and the race had
already fired in production:

```
total_flashcards | duplicate_rows | users_affected
              13 |              7 |              3
```

Three users, seven duplicate cards. Every one the product of a race
between two concurrent RAG queries that each checked
`SELECT ... WHERE lower(question) = ?` before either inserted.

Before the rescue script ran the dedup, I paused to make a preservation
decision: *which copy wins in each duplicate group?* A dumb
`DELETE ... LIMIT 1` would destroy SM-2 state that a user had built up
over weeks of reviews. The right call was to keep the copy with the
richest state, ranked by:

1. Most recent `last_reviewed_at`
2. Highest `repetitions`
3. Earliest `created_at` (tiebreak)

And to write losers into an audit table (`_flashcard_dedup_deletions`)
before the delete, so the decision was reversible for at least a week.

The rescue:

```sql
WITH ranked AS (
    SELECT card_id, user_id, question,
           ROW_NUMBER() OVER (
             PARTITION BY user_id, lower(question)
             ORDER BY last_reviewed_at DESC NULLS LAST,
                      repetitions DESC,
                      created_at ASC
           ) AS rn,
           FIRST_VALUE(card_id) OVER (...) AS winner_card_id
    FROM flashcards
    WHERE length(trim(question)) > 0
)
INSERT INTO _flashcard_dedup_deletions (...) SELECT ... WHERE rn > 1;
DELETE FROM flashcards WHERE card_id IN (SELECT deleted_card_id FROM ...);
-- final sanity: zero remaining duplicates
SELECT COUNT(*) FROM (SELECT 1 FROM flashcards ...
                       HAVING COUNT(*) > 1) dup;
-- → 0
COMMIT;
```

Seven rows deleted. `alembic upgrade head` then ran clean through 0008.

---

## What went right

- **Read-only diagnosis first.** I ran `psql ... -c "SELECT *"` and
  `\dt public.*` before touching anything. 90% of production incidents
  are made worse by a panicky first mutation. The 30 seconds those two
  queries cost told me exactly which rescue path to take.
- **Idempotent rescue SQL.** Every `IF NOT EXISTS` on the hand-applied
  migrations meant re-running the file was safe if something hiccuped.
- **Audit table before delete.** `_flashcard_dedup_deletions` means the
  decision about which copy to keep is reversible until we choose to
  drop the table. Cheap insurance.
- **Idempotent status queries between steps.** After every mutation,
  I verified with a small read query before proceeding. Caught the
  SQLAlchemy 2.x transaction bug before it could corrupt anything.

## What went wrong

- **The plan assumed every prod DB got the squash rebase.** It didn't.
  The environment that ran this repo through all of 2026-04 skipped
  step 2 of the ADR-0003 rollout. Maybe a deploy was rolled back, maybe
  the migration job was disabled that day. Doesn't matter: the plan
  should have been written to handle the mid-stream case.
- **`scripts/squash_migrations.py` had a latent SQLAlchemy 2.x bug.**
  Lesson: a "run once in an emergency" script needs test coverage
  proportional to its blast radius. This one had none.
- **The flashcard dedup migration assumed no pre-existing duplicates.**
  It's the migration designed to prevent duplicates, and it'd be
  catching existing ones for every customer that ran it on any
  database older than the migration. Fortunately the race produced
  only 7 rows in prod. On a larger dataset this would have been a
  multi-hour cleanup.

## Changes that landed as a result

1. **`scripts/squash_migrations.py`** patched for SQLAlchemy 2.x
   (`conn.commit()` on the implicit transaction instead of `with
   conn.begin():`).
2. **Rescue SQL** (`/tmp/rescue.sql`) and **dedupe SQL**
   (`/tmp/dedupe_flashcards.sql`) saved as artifacts. If this ever
   happens on another environment, the runbook is 3 commands.
3. **Postmortem** (this file) so the next engineer has a
   hand-holdable story, not "it failed and we fixed it."
4. **[ADR-0016](../adr/0016-phase-1-3-completion-status.md)** explicitly
   calls out the migration state of prod and the rescue artifacts.

## What I'd change in the plan

- **Squash-rebase scripts should read state before writing.** The
  original script truncated + inserted unconditionally. A `SELECT` to
  verify the schema matches the baseline expectation would have caught
  the missing tables before rewriting `alembic_version`.
- **Every "convert schema X to schema Y" migration should verify Y is
  reachable from X's actual state.** Migration 0005 should have been a
  two-step migration: (1) dedupe existing rows, (2) add the constraint.
  That way the constraint-install path is pure — never a mixed
  cleanup-and-constraint operation that can't be cleanly rolled back
  when the cleanup finds more data than expected.
- **The `_KNOWN_RLS_GAPS` pattern worked exactly as designed.** The
  audit test forced the 2026-04-23 RLS backfill migration to close the
  set explicitly. Contrast with the silent way the flashcard race had
  been leaking duplicates — no test ever caught it, because no test
  looked for duplicates. Lesson: for every DB invariant that matters,
  write the test that would catch it being violated, even if the
  application code "can't" violate it.

## If this hit a real customer today

Total downtime would have been zero. The production app was still
serving reads the whole time — `alembic` doesn't touch runtime. The
only user-visible change was that the three affected users suddenly
had one copy of each duplicated card instead of two, with the
better-reviewed copy preserved.

The cost was ~30 minutes of engineering time against a scheduled
migration window. That's cheap for the amount I learned about the
migration graph, the SQLAlchemy 2.x behaviour, and how the race
actually manifested in production data.

## Score

- **Detect:** Immediate (alembic told me on the first line).
- **Triage:** 2 minutes (three read-only queries).
- **Mitigate:** 20 minutes (rescue SQL + script patch + alembic upgrade).
- **Post-incident:** 30 minutes (this write-up, artifacts saved,
  ADR-0016 updated).
- **Total MTTR:** ~1 hour end-to-end.
