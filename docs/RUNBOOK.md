# StudyForesight — Oncall Runbook

Three scenarios that cover the overwhelming majority of production
incidents this system can produce. Each has **detect → triage → mitigate
→ post-incident** steps. Skim the detect row first — if it matches, jump
to the relevant section.

| Scenario                          | Detect (signal)                                                 | Severity |
|-----------------------------------|-----------------------------------------------------------------|----------|
| 1. Elevated 5xx on `/study/query` | Sentry error surge OR `error_rate > 1%` in 5-min window         | SEV-2    |
| 2. DB connection pool exhausted   | 500 spikes across many endpoints + `FATAL: too many connections`| SEV-1    |
| 3. LLM circuit breaker tripped    | `CircuitState: OPEN` logs + all RAG queries returning 503       | SEV-2    |

References:
- SLO targets — `docs/SLO.md`
- Observability strategy — `docs/adr/0014-observability-strategy.md`
- Rollback procedure — `docs/deployment/ROLLBACK.md`

---

## 1. Elevated 5xx on `/study/query`

### Detect
- Sentry issues surfacing `QueryRequest` / `RAGQueryEngine` frames.
- Load-test post-deploy check fails with `error_rate > 1 %`.
- User report: "my AI tutor keeps saying something went wrong."

### Triage (5 min)

1. **Pull one correlation ID** from a recent Sentry event. GET
   `/internal/trace/{id}` — read the stage timings:

   | Stage stuck at > normal    | Likely cause                        |
   |----------------------------|-------------------------------------|
   | `embed`                    | Cloudflare Workers AI degraded      |
   | `vector_search`            | pgvector / pg pool issue (see §2)   |
   | `semantic_cache`           | Redis (Upstash) degraded            |
   | `query_expansion`          | LLM path issue, same as RAG LLM     |
   | `llm_call` / after rerank  | Cloudflare LLM degraded / rate-lim  |

2. **Check the circuit breaker state** (structured log grep for
   `CircuitState`). If `OPEN`, jump to §3.

3. **Check upstream status** — status.cloudflare.com, status.upstash.com,
   status.supabase.com. Post the URL in the incident channel if degraded.

### Mitigate

- **Cloudflare embed/LLM degraded**: no manual mitigation; the circuit
  breaker will open, fail fast, and close once upstream recovers. Post
  a status banner. Queue up a retry of any user-visible failed queries
  (they're cached as failures — invalidate via
  `GET /internal/cache/purge?user_id=...` if needed for specific users).
- **Redis degraded**: semantic cache falls back to bypass automatically
  (see `services/semantic_cache/manager.py::_safe_call`). This *raises
  cost* but keeps correctness. Confirm the bypass is engaged by the
  absence of `cache_check` stage timings in traces.
- **Recently deployed change**: if the Sentry spike starts at the deploy
  timestamp, roll back via Render's deploy history (see
  `docs/deployment/ROLLBACK.md`). Do not debug live — restore, then
  post-mortem.

### Post-incident
- Capture the correlation IDs of 5 failed + 5 succeeded requests from
  the window. Attach to the post-mortem.
- If the cause was a missing upstream retry, open a PR adding one
  with a test that exercises the failure mode.

---

## 2. DB connection pool exhausted

### Detect
- Simultaneous 5xx across multiple unrelated endpoints
  (`/documents`, `/study/*`, `/auth/me`).
- Supabase dashboard: connections hitting the cap (default 60).
- Postgres logs: `FATAL: sorry, too many clients already`.
- Render logs: `QueuePool limit of size X overflow Y reached`.

### Triage (5 min)

1. Confirm it's pool exhaustion, not Postgres itself down:
   `psql $DIRECT_DATABASE_URL -c 'SELECT 1'` from a local shell. If this
   succeeds, Postgres is up — it's the app-side pool.

2. Check for **connection leaks**. Any recently-added code path that
   opens a `SessionLocal()` without closing? Common culprits:
   - Background task forgetting `with SessionLocal() as db:`.
   - Raw `next(get_db())` instead of `Depends(get_db)` in a new handler.
   - Infinite loop in a worker re-opening the connection every iteration.

3. Check PG activity for long-running queries:
   ```sql
   SELECT pid, now() - query_start AS age, state, query
   FROM pg_stat_activity
   WHERE state != 'idle' AND now() - query_start > interval '30 seconds'
   ORDER BY age DESC;
   ```

### Mitigate

- **Kill the stragglers** (only if >5 min old and clearly abandoned):
  `SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE ...`.
  Measure twice; killing a real transaction is worse than waiting.
- **Scale the pool temporarily** via Render env:
  `SQLALCHEMY_POOL_SIZE=30` (default 10), `SQLALCHEMY_MAX_OVERFLOW=40`.
  Redeploy. This is a *symptom mask*, not a fix — follow up.
- **Bounce the app** if a leak is confirmed but not yet patched:
  Render → Manual Restart. Gets you 30 minutes of headroom.

### Post-incident
- Add an integration test that exercises the code path which leaked.
- Consider adding a pool-leak alarm: `SELECT count(*) FROM
  pg_stat_activity WHERE application_name = 'studyforesight'` on a
  5-min interval; alert if approaches the pool cap.

---

## 3. LLM circuit breaker tripped

### Detect
- `services/circuit_breaker.py` logs: `CircuitState changed: CLOSED →
  OPEN for llm-service`.
- All `/study/query` responses return 503 "AI tutor temporarily
  unavailable" OR the generic RAG empty-answer fallback.
- Sentry: run of `CloudflareAIError` events that then abruptly stops
  (breaker has opened — no new requests attempted).

### Triage (2 min)

1. **Is it open because upstream is actually broken, or is it a
   breaker bug?** Make a direct request to Cloudflare Workers AI
   from an ops shell:
   ```bash
   curl -X POST \
     "https://api.cloudflare.com/client/v4/accounts/$CF_ACCOUNT_ID/ai/run/@cf/meta/llama-3.1-8b-instruct" \
     -H "Authorization: Bearer $CF_API_TOKEN" \
     -d '{"prompt":"Hello"}'
   ```
   - 200 → breaker is stuck open; proceed to §mitigate.
   - 5xx/429/timeout → upstream really is degraded; wait.

2. **Check the breaker config**: default is 5 consecutive failures → OPEN
   for 60 seconds → HALF_OPEN (1 probe) → CLOSED on success. If upstream
   recovered but the breaker is still open after 2+ minutes, treat as
   "stuck".

### Mitigate

- **Stuck-open breaker**: cycle the app (Render → Manual Restart).
  The breaker is in-process state; restart resets it.
- **Upstream genuinely degraded**: surface a status banner to users. RAG
  path already falls back to "I don't have enough information" — no
  silent failure, but quality is degraded. Do not attempt to bypass the
  breaker; the fail-fast behavior is what prevents request queues
  building up.
- **Recurring false trips**: the failure threshold or recovery timeout
  may be too aggressive for observed upstream variance. File a follow-up
  to tune `CircuitBreaker(failure_threshold=..., recovery_timeout=...)`
  in `services/llm_service.py`.

### Post-incident
- Capture the trip → recover timeline from logs.
- If upstream was the cause, file a reliability note with Cloudflare
  support (include timestamps + request IDs).
- If the breaker tripped on a transient network issue that shouldn't
  count, add the error class to the "non-trip" list in
  `services/circuit_breaker.py`.

---

## Escalation

- **SEV-1** (DB down, full outage): page via the configured oncall
  channel, roll back immediately if deploy-correlated, do not debug
  live.
- **SEV-2**: post in the incident channel with correlation IDs +
  current SLO burn rate; investigate without rolling back unless a
  deploy is clearly implicated.

Post-mortems are blameless. Target document: what happened, timeline,
what worked, what didn't, concrete follow-ups (each with an owner and a
date).
