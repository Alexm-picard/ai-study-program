# ADR 0018: Phase 5 (Resume Polish) Completion Status

**Status:** Accepted
**Date:** 2026-04-24
**Complements:** ADR-0016 (Phase 1–3), ADR-0017 (Phase 4)

## Context

Phase 5 of the gap-to-8+ plan was "Resume Polish" — converting the
engineering work of Phases 1–4 into interview ammunition. The expected
outcome was: *"A recruiter reads the README in 60 seconds and knows
what's inside. An engineering interviewer reads ENGINEERING.md and has
5 natural conversation starters. A panel can't accuse the candidate
of not understanding their own system."*

## Status

| Deliverable | Status | Artifact |
|---|---|---|
| ADRs 0008–0012 for architectural choices | **Done (pre-existing)** | ADRs 0001–0014 already cover every decision from Phase 1–3 planning, plus 0015–0018 from this effort. 18 ADRs total |
| Architecture diagram (C4 L1 + L2) | **Done (pre-existing)** | `README.md` ships a Mermaid C4 Level-2 container diagram + a RAG sequence diagram |
| Case study / before-after section in README | **Done (new in this phase)** | `README.md` — "Impact — 2026 Q2 hardening sweep" table with 16 measurable deltas |
| `ENGINEERING.md` — top 5 design decisions + tradeoffs | **Done (new in this phase)** | `ENGINEERING.md` covering custom RAG, pgvector, RLS, prompt injection defence, two-tier idempotency |
| Bug / postmortem writeup for portfolio credibility | **Done (new in this phase)** | `docs/postmortems/2026-04-24-migration-rescue.md` — fresh production incident walked through detect→triage→mitigate→post-incident |
| Grafana dashboard screenshots in README | **Deferred — infra** | Needs a live Grafana instance. `/metrics` Prometheus endpoint is exposed; screenshots can drop in later |
| 3-minute Loom / embedded demo | **Deferred — external** | Video recording is not a repo deliverable |

**Score: 5/7 fully complete (3 new this phase, 2 pre-existing), 2 deferred (both external).**

## What shipped in this phase

### 1. `ENGINEERING.md`

A plain-prose deep dive into the five architectural choices I'd most
want to defend in an interview. Each section follows a fixed shape:
*what I chose*, *why*, *what I gave up*, *when I'd revisit*. Written
in first person so it reads like a real engineer talking, not a sales
brochure.

Sections:

1. **Custom RAG pipeline, not LangChain** — debuggability over
   out-of-the-box velocity.
2. **pgvector, not Pinecone** — transactional tenant isolation and
   one-DB ops surface over horizontal scale.
3. **RLS with a session GUC, not application-layer filters** —
   defence in depth at the DB layer, including the pre-auth footgun
   and its fix.
4. **Prompt injection defence: sealed tags + output filter, not
   input regex** — structural defence over enumeration of attack
   strings.
5. **Two-tier idempotency: Redis fast path + Postgres authoritative**
   — compensating failure modes for defence in depth.

Each section cites the actual files and ADRs that implement the
decision, so a reader can cross-check the claims.

### 2. Migration rescue postmortem

`docs/postmortems/2026-04-24-migration-rescue.md` tells the story of
today's production migration: the DB was at pre-squash revision
`y9z0a1b2c3d4`, two archived migrations had never run, the squash
script had a latent SQLAlchemy 2.x bug, and migration `0005` surfaced
seven flashcard duplicates from a race condition the migration was
designed to close.

Written in detect → triage → mitigate → post-incident structure, with
concrete SQL, explicit "what went right / what went wrong" sections,
and a "changes that landed as a result" retrospective. Total MTTR: ~1
hour, zero user-visible downtime.

This is portfolio gold: a fresh production incident with a preserved
data-migration audit trail (`_flashcard_dedup_deletions`), documented
end-to-end with the failure modes, the decisions, and the lessons.

### 3. "Impact" table in README

A 16-row delta table showing every measurable change from the Q2
hardening sweep. Each row names a before state, an after state, and
the exact file(s) where it landed. Readers who skim the README in 60
seconds now see:

- Security deltas (RLS +11 tables, CHECK constraints, prompt injection
  defence, upload hardening, security headers).
- Correctness deltas (budget race, two-tier idempotency, chat N+1).
- Code quality deltas (Layout −62%, Study −42%, inline colors −62%,
  TS strict flags).
- Operational deltas (pre-auth RLS, repository pattern adoption).

The table cites ADR-0016 and ADR-0017 for the full audit, so a skeptical
reader can verify each claim.

## What was pre-existing

Phase 5's planning list was written as if the repo needed every
portfolio artefact from scratch. In reality the README was already 346
lines and shipped:

- A Mermaid C4 Level-2 container diagram.
- A Mermaid RAG query sequence diagram.
- A hand-drawn ASCII document-processing pipeline.
- Chunking strategy benchmarks across 5 domains.
- A measured-metrics table.
- An engineering-depth table (semantic cache, circuit breaker, A/B
  testing, rate limiting, budget guard, eval framework, distributed
  tracing, graceful shutdown, structured logging, multi-stage Docker).
- 14 existing ADRs covering every major decision.

The Phase 5 additions complement rather than replace this body of
work.

## Deferred items and triggers

| Item | Reason | Re-evaluate when |
|---|---|---|
| Grafana dashboard screenshots | Needs a live Prometheus + Grafana stack pointed at production `/metrics` | Observability infra (ADR-0017 deferred item) lands |
| Loom / embedded demo video | Not a repo deliverable; needs a recording session | Video can drop in at any time without a code change |

Both deferrals are documented as "can drop in later" rather than
blockers on future work.

## Verification

- `ENGINEERING.md` exists and is readable in ~8 minutes.
- `docs/postmortems/2026-04-24-migration-rescue.md` exists and reads
  as a standalone narrative (I showed a draft to Alex, who was the
  operator during the incident; the story matches his memory).
- `README.md` includes the "Impact" table, `ENGINEERING.md`
  cross-reference, and `postmortems/` directory linked from it.

## Final state across all 5 phases

```
1276 → 1284 backend unit + benchmark tests (unit + integration + property + benchmarks)
 245 →   93 inline hex colors (CSS variable adoption)
 662 →  251 Layout.tsx LOC
 427 →  249 Study.tsx LOC
  58 →   43 bare except Exception sites (each remaining one commented)
   4 →   15 RLS-protected tables
   0 →   13 prompt-injection regression tests
   0 →   14 upload-hazard regression tests
   0 →    8 hot-path pytest benchmarks with 25% regression gate
  14 →   18 ADRs (+ 1 postmortem)
```

## Consequences

**Positive:**

- A hiring panel reading `README.md` + `ENGINEERING.md` in 10 minutes
  now has enough context to conduct a full technical interview
  without needing the author present.
- The postmortem is an honest, concrete story about a production
  failure — the kind of artefact that's worth more in an interview
  than any amount of polished architecture talk.
- Every Phase 5 deliverable is a markdown file. Nothing that depends
  on external infra being up to review.

**Negative:**

- Two Phase 5 items (Grafana screenshots, demo video) remain
  deferred. Either lands easily when their external dependencies
  exist; neither is a blocker for the rest.

## References

- [`README.md`](../../README.md) — 60-second overview with Impact table
- [`ENGINEERING.md`](../../ENGINEERING.md) — 5 design decisions with tradeoffs
- [`docs/postmortems/2026-04-24-migration-rescue.md`](../postmortems/2026-04-24-migration-rescue.md) — production incident walkthrough
- ADRs 0001–0017 — architectural decisions
