# ADR 0010: pgvector Over Pinecone for Vector Search

**Status:** Accepted
**Date:** 2026-04-21

## Context

StudyForesight requires vector similarity search to find relevant document chunks at query time. Two viable options were evaluated: Pinecone (managed vector database SaaS) and pgvector (Postgres extension).

The application already uses Supabase Postgres for all relational data. Users own their documents — chunk data is user-scoped and must be isolated by `user_id`.

## Decision

Use pgvector (`chunks.embedding` column, `Vector(1024)` type, cosine distance `<=>`) running in the existing Supabase Postgres instance.

## Consequences

**Positive:**
- Zero additional infrastructure: same Postgres connection pool, same migrations, same backup strategy.
- User-scoped filtering (`WHERE user_id = :uid`) is a native SQL predicate — no secondary filter step needed.
- Transactional consistency: chunk inserts and embedding upserts participate in the same transaction as the `Document` row.
- HNSW index on `embedding` provides sub-10ms p99 latency at the scale of per-user document libraries (typically < 10k chunks per user).
- Eliminates one external API dependency, reducing cold-start latency and monthly cost by ~$70/month at current scale.

**Negative:**
- Does not scale horizontally across hundreds of millions of vectors without vertical Postgres scaling or partitioning. Pinecone would be preferable at that scale.
- Requires `DIRECT_DATABASE_URL` (bypasses pgBouncer) for migrations, since pgvector DDL uses `SET` commands that pgBouncer disallows in transaction mode.
- Cosine distance computed twice per candidate row in naive `WHERE 1-dist >= threshold ORDER BY dist` queries — mitigated by CTE rewrite (`WITH distances AS (SELECT ..., embedding <=> :q AS dist ...)`).

**Trade-off accepted:** At StudyForesight's current scale (< 1M total chunks), pgvector is faster to operate, cheaper, and simpler than Pinecone. Revisit if per-user chunk counts exceed 100k or total vectors exceed 50M.
