# ADR 0014 — Observability strategy: correlation IDs, Sentry, and OTel

**Status**: Accepted
**Date**: 2026-04-23
**Author**: Alex Picard
**Affects**: `api/main.py`, `api/correlation.py`, `api/tracing.py`, `api/logging_config.py`, Sentry integration

---

## Context

An earlier iteration of this project had three separate "observability"
stories that didn't compose:

1. Print-style logging — no structure, no correlation.
2. Sentry for errors only — useful but opaque about *what happened
   before* the error.
3. Ad-hoc stage timing sprinkled inside `services/rag/engine.py`.

The tension: this is a small project that doesn't need a full Honeycomb
+ Grafana stack, but it does have an async RAG pipeline whose p95
behavior nobody can explain from logs alone. The question was what
level of investment makes the system *debuggable from the outside*
without over-building.

Options considered:

1. **"Sentry is enough"** — accept that non-error latency regressions
   are debugged ad-hoc. Cheap, but pretends production doesn't have
   slow-but-successful requests (which is where p95 lives).
2. **Full OTel from day one** — instrument FastAPI, SQLAlchemy, httpx,
   and export to a vendor (Honeycomb/Grafana Cloud). Expensive during
   greenfield work, but pays off once traffic is real.
3. **Correlation IDs + explicit stage tracing + Sentry today;
   OTel when traffic justifies it** (chosen).

---

## Decision

**Adopt a three-layer observability stack, phased:**

**Layer 1 — Correlation IDs (implemented).**
`api/correlation.py` sets a `request_id_var` contextvar at the top of
every request. Every log line, error, and response header carries the
same ID. `GET /internal/trace/{id}` returns the full per-stage timing
trace for that request, keyed by ID.

**Layer 2 — Sentry with request context (implemented).**
`Sentry.init` with `before_send` scrubbing Authorization headers.
Every unhandled exception is captured with the correlation ID, user ID,
and the current tracing stage list.

**Layer 3 — OpenTelemetry auto-instrumentation (planned; opt-in now).**
FastAPI + SQLAlchemy + httpx auto-instrumentors hook into the standard
middleware / engine / transport layers. Tracer exports to the platform
configured via `OTEL_EXPORTER_OTLP_ENDPOINT`. Disabled by default;
enabled when `OTEL_SDK_DISABLED=false`. This is what lets us say
"p95 for `/study/query` is 450ms, split 80ms embedding / 120ms vector
search / 220ms LLM / 30ms other."

---

## Consequences

### Positive

- Every error in Sentry has a correlation ID. Click through →
  `/internal/trace/{id}` → full stage breakdown. That closes the
  "what did the request do before it failed" loop in one click.
- OTel adds distributed tracing the moment we cross a service boundary
  (e.g. QStash → `/internal/process-document`) without changing any
  handler code.
- The opt-in nature of Layer 3 means local dev and CI are not forced
  to pay the OTel cost.

### Negative

- No metrics/SLO dashboard yet — that comes with Layer 3 + a Grafana
  wiring. `docs/SLO.md` defines the targets; actually measuring them
  against real traffic is gated on a vendor hookup.
- `/internal/trace/{id}` is in-process state. Restart loses it.
  Acceptable because the authoritative view lives in Sentry + OTel
  once wired; the in-process trace is a dev-time convenience.
- OTel's auto-instrumentors are maintained separately from the core
  SDK and occasionally break on FastAPI/SQLAlchemy upgrades.

### Deferred

- **Metrics** — Prometheus-style counters (cache hit rate, circuit
  breaker state, queue depth). A `/metrics` endpoint behind
  `require_internal_network` is a small add once OTel is in place;
  the Prometheus and OTel metrics APIs coexist cleanly.
- **Runbook-dashboard link** — each scenario in `docs/RUNBOOK.md`
  should link to the specific Grafana dashboard that validates the
  mitigation. Gated on Layer 3 being wired.

---

## Verification

- Layer 1: `tests/test_correlation.py` asserts every response carries
  an `X-Request-ID` header and that nested service calls propagate it.
- Layer 2: `tests/test_sentry_scrubbing.py` asserts the `before_send`
  hook removes Authorization and Cookie headers from the captured
  payload.
- Layer 3: n/a until wired. Verification plan is "enable OTel in a
  staging deploy, issue a RAG query, confirm spans for
  `http.server` → `sqlalchemy` → `httpx` appear in the configured
  backend."

---

## Related

- `docs/SLO.md` — defines the latency and error-rate targets this
  stack is meant to make observable.
- `docs/RUNBOOK.md` — the scenarios that rely on this observability
  to diagnose.
- ADR 0009 (Middleware Stack) — where correlation ID middleware sits
  relative to CORS, auth, and rate limiting.
