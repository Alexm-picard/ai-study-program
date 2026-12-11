# StudyForesight — Service Level Objectives

These SLOs define the target behavior for StudyForesight's user-facing
endpoints. They are the budget against which regressions are measured, and
the shape of a future alert rule set. The `/study/query` p95 target is
anchored to the threshold in the nightly load test
(`.github/workflows/load-test.yml`). These are targets; no measured
results are recorded in the repo yet.

The measurement window is **30 rolling days** unless otherwise noted.

---

## 1. `/study/query` — RAG answer endpoint

The user-facing latency-critical endpoint. Everything else exists to make
this feel fast.

| Metric                                 | Target          | Notes                                                     |
|----------------------------------------|-----------------|-----------------------------------------------------------|
| Availability (2xx / total)             | ≥ **99.5 %**    | Allows ~3.6 h/month of degradation                        |
| p50 latency                            | ≤ **350 ms**    | Cache-warm path dominated by LLM generation               |
| p95 latency                            | ≤ **800 ms**    | Cache-miss path with vector search + LLM                  |
| p99 latency                            | ≤ **1500 ms**   | Includes cold LLM spin-up                                 |
| Semantic cache hit rate (warm users)   | ≥ **40 %**      | Steady-state target once user has 20+ queries             |
| Error rate (5xx)                       | ≤ **0.5 %**     | Excludes 4xx (client errors are not SLO violations)       |

**Loss budget** (monthly): ~3.6 hours of downtime OR ~0.5 % of requests
serving 5xx. Consuming >75 % of the budget in a week triggers a freeze
on non-incident work until the budget recovers.

---

## 2. `/documents/upload` — ingest endpoint

Upload is async; the SLO covers only the acknowledgment leg. Processing
completion is separately tracked in §3.

| Metric                     | Target        | Notes                                                 |
|----------------------------|---------------|-------------------------------------------------------|
| Availability (2xx+202)     | ≥ **99.5 %**  |                                                       |
| p95 latency                | ≤ **1500 ms** | Includes multipart stream + Supabase Storage write    |
| Error rate (5xx)           | ≤ **1 %**     | 413/415/409 are 4xx, not counted                      |

---

## 3. Document processing — background worker

Measured from `Document.created_at` to `Document.processed_at = COMPLETED`.
This is user-perceived time between "I uploaded" and "I can chat with it."

| File type      | p95 processing time      | p99 processing time |
|----------------|--------------------------|---------------------|
| TXT (≤ 100 KB) | ≤ **10 s**               | ≤ 30 s              |
| PDF (≤ 1 MB)   | ≤ **45 s**               | ≤ 120 s             |
| DOCX           | ≤ **30 s**               | ≤ 90 s              |
| IMAGE (OCR)    | ≤ **60 s**               | ≤ 180 s             |
| AUDIO (≤ 5 min)| ≤ **120 s** per min of audio | ≤ 240 s/min     |

Processing success rate ≥ **98 %** over the 30-day window. A 2 % failure
budget covers transient Cloudflare AI / embedding provider errors.

---

## 4. `/study/flashcards/*` — SRS endpoints

| Metric                  | Target        |
|-------------------------|---------------|
| Availability            | ≥ **99.9 %** |
| p95 latency             | ≤ **200 ms**  |
| Error rate (5xx)        | ≤ **0.1 %**   |

SRS endpoints are synchronous DB reads/writes and should never be slow.

---

## 5. Auth surface — `/auth/*`, JWT validation middleware

| Metric                       | Target       | Notes                                    |
|------------------------------|--------------|------------------------------------------|
| Availability                 | ≥ **99.9 %** | Auth failure blocks everything else      |
| p95 JWKS cache refresh       | ≤ **50 ms**  | Cold refresh; steady state < 1 ms        |
| JWT verification failures    | < **0.1 %**  | Excludes legitimately expired tokens     |

---

## 6. Background dependencies — informational, not budgeted

These are upstream providers. SLO violations on them translate into
circuit-breaker openings and degraded modes, not budget consumption for
StudyForesight itself.

| Dependency          | Typical p95         | Circuit breaker trigger          |
|---------------------|---------------------|----------------------------------|
| Cloudflare Workers AI (embed) | 200 ms       | ≥ 5 consecutive failures          |
| Cloudflare Workers AI (LLM)   | 700 ms       | ≥ 5 consecutive failures          |
| Supabase Postgres             | 15 ms (intra-region) | Connection pool exhaustion       |
| Upstash Redis                 | 5 ms                | 10 s command timeout              |
| Clerk JWKS                    | 30 ms (cold)        | Fallback to cached JWKS for 5 min |

---

## How these SLOs are enforced

### Pre-merge
- `e2e` CI job catches availability regressions on the public pages.

### Nightly
- `load-test` workflow (`.github/workflows/load-test.yml`) runs Locust
  against production with 100 users for 2 minutes; an aggregate p95 >
  800 ms or error rate > 1 % fails the job. `/study/query` is skipped
  unless a `LOCUST_AUTH_TOKEN` secret is set, so today it only measures
  `/health` and does not test the `/study/query` targets above.

### Production
- Sentry captures every 5xx with correlation ID (ADR 0014, Layer 2).
- Once OpenTelemetry is wired (ADR 0014, Layer 3), a Grafana dashboard
  ties each target above to a live panel; alert rules fire on burn-rate
  windows (fast: 5 % budget in 1 h; slow: 10 % in 6 h).

### Review cadence
- Monthly: SLO review meeting. Budgets consumed, incidents, proposed
  target adjustments.
- Per-incident: post-mortem includes "did this breach an SLO; was
  detection fast enough; does the budget need resizing."

---

## Non-goals

- No SLO on `/internal/*` — only accessed by QStash, budgeted via queue
  retry semantics, not latency.
- No uptime SLO on the React SPA beyond what Vercel provides out of the
  box. Static hosting is not on our reliability hot path.
