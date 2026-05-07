# Top query performance — EXPLAIN ANALYZE captures

Authoritative `EXPLAIN ANALYZE` output for the five hottest read paths
on the production schema. Each file is regenerated when:

* a migration touches the relevant table or index, OR
* a query in code changes (new join, new filter, new ORDER BY), OR
* `pg_stat_statements` flags a regression on that query.

Capturing the plans in version control makes regressions auditable —
a reviewer can diff `documents-list.txt` between two PRs and see at a
glance whether the planner switched off the expected index.

## How to regenerate

Run against a recently-migrated DB with realistic data volume:

```bash
DIRECT_DATABASE_URL=... psql -X -f docs/performance/_capture.sql \
  > docs/performance/$(date +%Y-%m-%d)-capture.txt
```

The `_capture.sql` script wraps each query in `EXPLAIN (ANALYZE,
BUFFERS, VERBOSE)` and prefixes a comment so the output is
self-documenting. Capture against synthetic data ≥ 100k rows for
`chunks` and ≥ 10k rows for `documents`/`flashcards` — anything less
and the planner picks seq-scans that don't reflect production.

## Files in this directory

| File | Query | Expected plan shape |
|---|---|---|
| `documents-list.txt` | `GET /documents` keyset pagination | Index scan on `(user_id, deleted_at, created_at DESC)` composite; cursor filter via row constructor; LIMIT N+1 |
| `vector-search.txt` | RAG retrieval — `chunks ORDER BY embedding <=> :q LIMIT 20` | HNSW index scan (`chunks_embedding_idx`); should NOT fall through to seq-scan |
| `due-flashcards.txt` | `GET /study/flashcards/due` | Index scan on `(user_id, next_review_time)`; filter `next_review_time <= now()` pushed into index |
| `chat-sessions-list.txt` | `GET /study/chat/sessions` with N+1 fix | Single LEFT JOIN to a COUNT subquery; one round trip regardless of session count |
| `analytics-aggregates.txt` | `compute_flashcard_aggregates` SQL aggregate | `GROUP BY user_id` with `CASE` over EF buckets; index-only scan on `(user_id, easiness_factor, next_review_time)` |

## Reading the plan files

Each file leads with a `--` SQL comment naming the source query. Look
for these regression signs:

* **Seq Scan** on a table that should be using an index — usually means
  the planner has stale stats (run `ANALYZE`) or the index was renamed.
* **Hash Join** where a Nested Loop was expected — fine for batch sizes
  ≤ 20 but expensive for the N+1 patterns we already eliminated.
* **Sort** node above the LIMIT — the ORDER BY isn't using an existing
  index. Likely a new column added without updating the composite index.

When in doubt, compare side-by-side with the previous capture. PRs
that change query shape should land the new capture in the same
commit so reviewers can verify the plan didn't degrade.
