# ADR 0003: Migration Baseline Squash

**Date:** 2026-04-16
**Status:** Accepted
**Author:** Database team

---

## Context

The `alembic/versions/` directory had accumulated 26 individual migration files spanning the full history of the StudyForesight schema, from the initial `users`/`documents`/`chunks` tables through Clerk auth, pgvector restoration, editor collaboration, study packs, and composite performance indexes.

This migration history created several maintenance problems:

- **Cold-start time on fresh databases.** Running `alembic upgrade head` on a new environment replays all 26 migrations sequentially. Several early migrations perform multi-step operations (add column, backfill, drop old column) that are irrelevant on a database that never had the old column.
- **Cognitive overhead.** Understanding the current schema requires reading 26 files and mentally composing them. New team members spend significant time on archaeology rather than product work.
- **Test environment noise.** Integration tests spin up an in-memory schema; applying 26 migrations in test setup adds latency and fragility when any migration references a column or type that was later removed.
- **Stale migration references.** Two files had duplicate revision IDs (`a1b2c3d4e5f6`), which Alembic would reject on a strict branch check.

## Decision

We squash all 26 migrations into a single root migration: `alembic/versions/0001_baseline_schema.py` with `revision = "0001_baseline"` and `down_revision = None`.

The baseline migration:

1. Creates the `vector` extension.
2. Creates all tables in dependency order (no forward references in FK constraints).
3. Uses `VARCHAR`-backed columns for all enum-like fields — consistent with the schema design rule that avoids PostgreSQL `ENUM` types.
4. Adds all individual-column indexes and the required composite indexes:
   - `(user_id, deleted_at, created_at DESC)` on `documents` — covers the dashboard listing query.
   - `(user_id, next_review_time)` on `flashcards` — covers spaced-repetition due-card queries.
   - `(document_id, chunk_index)` on `chunks` — covers ordered chunk retrieval.
5. Adds the HNSW index on `chunks.embedding` (`m=16, ef_construction=64`, cosine ops).
6. Uses `op.execute("ALTER TABLE chunks ADD COLUMN embedding vector(1024)")` for the pgvector column since Alembic's DDL layer does not natively handle the `vector` type.
7. Consolidates the `s3_uri` column rename to `storage_uri` directly in the baseline rather than as a separate three-step migration.

The 26 old migration files are moved to `alembic/versions_archive/` so the history is preserved for audit purposes but Alembic no longer traverses them.

## Migration path for existing databases

Existing production and staging databases already have a fully-applied schema. Running `scripts/squash_migrations.py` replaces all current entries in the `alembic_version` table with the single revision `0001_baseline`. Alembic then sees the database as up-to-date with no pending migrations.

The script:
- Connects via `DIRECT_DATABASE_URL` (never the pooler URL).
- Is idempotent: a second run detects `0001_baseline` is already the sole revision and exits without changes.
- Handles the edge case of an empty `alembic_version` table (fresh DB with no prior Alembic state).

After running the script, `alembic upgrade head` should report "Already up to date."

## Column rename: s3_uri → storage_uri

The `Document.s3_uri` column name was a legacy artifact from an earlier design that used AWS S3. The storage backend is Supabase Storage and has been since the initial deployment. The baseline uses `storage_uri` as the canonical column name. All application-layer references (`api/documents.py`, `api/google_drive.py`, `services/document_upload_service.py`, `workers/document_processor.py`, `workers/preview_worker.py`, `workers/preview_generator.py`) are updated in the same commit. No separate three-step migration is needed because the rename is captured in the baseline itself; the rename was a zero-downtime operation for any existing database since the squash script is run before the application is redeployed with the new column name.

## Consequences

**Positive:**
- Fresh-database setup runs one migration instead of 26.
- Schema is fully self-documenting in a single file.
- The composite and HNSW indexes are always present on new databases without requiring a separate `alembic upgrade` step.
- The `storage_uri` name is consistent with the actual storage backend.

**Negative / risks:**
- The archive migrations are no longer traversable by Alembic. If a rollback to a pre-baseline state were ever needed it would require manual DDL, not `alembic downgrade`. This is acceptable: the project's migration discipline specifies forward-only migrations for production schema; `downgrade()` exists in the baseline only for development/testing use.
- Any fork of the repository that diverged from `main` before this squash will need to manually reconcile their `alembic_version` state.

## References

- `alembic/versions/0001_baseline_schema.py` — the new root migration
- `alembic/versions_archive/` — archived original migrations
- `scripts/squash_migrations.py` — one-time squash helper
