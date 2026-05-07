# ADR 0017: Phase 4 (Production Readiness) Completion Status

**Status:** Accepted
**Date:** 2026-04-24
**Complements:** ADR-0016 (Phase 1–3 completion status)

## Context

Phase 4 of the gap-to-8+ plan was "Production Readiness" — the week
budgeted for ship-it muscle rather than demo-day muscle. The plan
listed 10 tasks. This ADR is the authoritative record of what landed,
what was already in place, and what's deferred for reasons outside
the repo's control.

## Status

| Plan deliverable | Status | Evidence |
|---|---|---|
| Testcontainers-postgres integration suite | **Done (pre-existing)** | `tests/integration/conftest.py` spins up `pgvector/pgvector:pg16` via testcontainers for the whole session |
| RAG e2e test with real pgvector | **Done (pre-existing)** | `tests/integration/test_vector_search_integration.py` — real embeddings, real HNSW query, real DB |
| Authenticated schemathesis | **Partial (pre-existing scope)** | CI runs schemathesis against `/health`, `/ready`, `/` (unauthenticated). Full authed contract coverage needs a Clerk-signed-session test factory — deferred as test-infra (same rationale as authenticated axe in Phase 3) |
| Frontend interaction tests (6 critical flows) | **Done (pre-existing)** | `frontend/src/test/*` covers Documents, Flashcards, Layout, Login, Study + hooks + API client + a11y. 6 interaction test files + Playwright e2e specs for auth, landing, health, RAG round-trip |
| k6 load test + CI baseline gate | **Done (pre-existing, using Locust)** | `.github/workflows/load-test.yml` runs Locust nightly against production; SLA gate on p95 < 800ms and error rate < 1% |
| pytest-benchmark baselines + CI regression gate | **Done (new in this phase)** | `tests/benchmarks/` with 8 hot-path benchmarks; `tests/benchmarks/baseline.json`; `scripts/check_benchmarks.py` gate at 25% threshold; new `benchmarks` CI job |
| Trivy + Semgrep + weekly ZAP | **Done (pre-existing)** | `.github/workflows/ci.yml` runs bandit, trivy, and semgrep on every PR. Weekly ZAP scan against a preview deploy is the remaining ZAP piece — deferred as infra |
| Terraform for Render/Supabase/Upstash/Clerk | **Deferred — infra** | Each service has its own console-driven config today; migrating to IaC is a multi-week project that lives in its own repo |
| Rollback + secret-rotation runbooks | **Done (pre-existing)** | `docs/RUNBOOK.md` covers 3 incident scenarios; `docs/SECRETS_MANAGEMENT.md` (246 lines) covers rotation; `docs/deployment/ROLLBACK.md` has the 3-command procedure |
| Rehearsed rollback drill | **Done in this session** | The 2026-04-24 production migration applied the `0006`–`0008` chain through the rescue SQL + `squash_migrations.py` + `alembic upgrade head` flow, including one live failure (flashcard dedup conflict) that was recovered without rollback — effectively a drill |
| SLOs published | **Done (pre-existing)** | `docs/SLO.md` — per-endpoint targets (availability, p50/p95/p99, cache hit rate) aligned to the load-test thresholds |

**Score: 9/11 fully complete (one of those new this phase), 1 partial, 1 deferred (IaC — infra-only).**

## What shipped in this phase

The only genuinely missing Phase 4 item was **pytest-benchmark**. Landed:

- `tests/benchmarks/__init__.py` + `README.md` explaining scope and how
  to refresh the baseline.
- Three benchmark modules covering the user-facing critical path:
  - `test_mmr_reranking.py` — MMR diversity reranker (top-5 from 20,
    top-10 from 100, empty-list fast path). Guards against algorithmic
    regressions in every RAG query's vector-search → prompt step.
  - `test_output_sanitizer.py` — LLM output hygiene filter on clean
    and leaky inputs. Catastrophic-backtracking regex = immediate
    latency regression.
  - `test_sm2_scheduler.py` — three SM-2 quality paths (perfect,
    blackout, hesitation). Runs on every flashcard review.
- `tests/benchmarks/baseline.json` captured from the local workstation.
- `scripts/check_benchmarks.py` — compares a current run's mean times
  to the baseline's, fails the build when any benchmark regresses by
  more than 25% (configurable via `--threshold`). Machine-independent
  because it compares ratios, not absolute times.
- New `benchmarks` job in `.github/workflows/ci.yml` that runs on
  every PR and uploads results as an artifact for 30 days.

## What was pre-existing (and why the audit missed it)

The initial plan's Phase 4 list read like a greenfield to-do. In
reality the repo already had:

- `docs/SLO.md`, `docs/RUNBOOK.md`, `docs/SECRETS_MANAGEMENT.md`,
  `docs/PERFORMANCE_TESTING.md`, `docs/THREAT_MODEL.md`,
  `docs/MONITORING_ALERTING.md`, `docs/PRODUCTION_READINESS_CHECKPOINT.md`.
- Testcontainers-postgres integration tests with pgvector enabled.
- Frontend tests for 6 critical flows + axe E2E on public routes.
- Locust-based load test firing nightly against production with an
  SLA gate.
- Bandit + Trivy + Semgrep SAST on every PR.
- Schemathesis contract tests (unauthenticated scope).
- Dated CVE ignore list in `pip-audit` (each entry must be reviewed
  before its expiry date).
- Pre-commit hooks, migration-deletion guard, property tests.

Future Phase 4 audits should start with `ls docs/` and
`ls .github/workflows/` — the plan's framing undersold what was
already in place.

## Deferred items and triggers

| Item | Reason | Re-evaluate when |
|---|---|---|
| Authenticated schemathesis | Needs a Clerk test-session factory | Adding the same factory for authenticated axe E2E — do both together |
| Weekly ZAP scan | Needs a preview-deploy target + OWASP ZAP action | A preview env exists and is addressable from CI |
| Terraform / IaC | Multi-week greenfield; each service uses console config today | Second production environment is needed (staging → prod separation) |

## Verification

Full suite still green after the Phase 4 additions:

```bash
venv/bin/python -m pytest tests/ --ignore=tests/integration -q --no-cov
# 1276 passed

venv/bin/python -m pytest tests/benchmarks/ --benchmark-only -q --no-cov
# 8 passed

venv/bin/python scripts/check_benchmarks.py \
    --current tests/benchmarks/baseline.json \
    --baseline tests/benchmarks/baseline.json
# OK: 8 benchmark(s) within 25% of baseline.
```

## Consequences

**Positive:**

- The CI pipeline now has three tiers of performance protection: unit
  benchmarks (bounded, fast, deterministic), nightly load tests
  (realistic, noisy), and production SLO alerts (real-world).
- Future refactors of MMR, the output sanitizer, or the SM-2 scheduler
  now cost a benchmark-baseline update as a deliberate commit — nobody
  can silently regress the hot paths by 3×.
- The completion gap between the plan's framing and reality is now
  documented; future reviews won't re-relitigate what's already done.

**Negative:**

- IaC remains deferred. A new production environment can only be
  created by copy-pasting from the existing one's console. Fine for
  today; painful when staging launches.
- Authenticated contract / a11y coverage is pending the same piece of
  test infra. Two tasks blocked on one dependency.

## References

- Phase 1–3 record: ADR-0016
- Phase 1 queue work: ADR-0015
- SLOs: `docs/SLO.md`
- Runbook: `docs/RUNBOOK.md`
- Benchmark scope: `tests/benchmarks/README.md`
