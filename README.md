# StudyForesight

An AI study platform. Upload a PDF, Word document, photo of your notes, or audio recording; StudyForesight extracts the text, embeds it in pgvector, and gives you a RAG chat that answers from your documents and returns the source passages it used, auto-generated flashcards with SM-2 spaced repetition, and a real-time collaborative editor.

**Live demo**: <https://studyforesight.com> · **Stack**: Python 3.11 / FastAPI · React 19 / Vite · PostgreSQL + pgvector · Redis · Cloudflare Workers AI · Clerk auth · Supabase Storage · Render (backend) · Vercel (frontend)

### Engineering highlights

- **Two-stage retrieval behind a per-user cache.** pgvector cosine search, then MMR re-ranking on embedding cosine, behind a Redis semantic cache whose keys are namespaced by user. Source: [`services/rag/engine.py`](services/rag/engine.py), [`services/rag/mmr.py`](services/rag/mmr.py), [`services/semantic_cache/manager.py`](services/semantic_cache/manager.py)
- **Tenant isolation in Postgres, behind the app's own filters.** Row-level security policies cover all 15 `user_id` tables plus `chat_messages`. Authenticated requests switch to a restricted role, so a query that forgets its user filter still returns only the caller's rows (opt-in through `RLS_DB_ROLE`, because Supabase's default login role bypasses policies). Source: [`models/database.py`](models/database.py), [`alembic/versions/0011_request_role_for_rls.py`](alembic/versions/0011_request_role_for_rls.py), [`tests/integration/test_rls_request_role.py`](tests/integration/test_rls_request_role.py)
- **Idempotent ingestion.** Redis `SET NX` fast path plus a Postgres `processed_messages` table (`INSERT … ON CONFLICT DO NOTHING`) as the authoritative dedup layer. Source: [`workers/idempotency.py`](workers/idempotency.py), [`ENGINEERING.md`](ENGINEERING.md) §5
- **Tested.** 1,339 backend tests (1,269 unit + 10 property + 52 integration + 8 benchmarks) at 86.93% line coverage, as of 2026-12-10. Source: [Testing](#testing), [`docs/TESTING.md`](docs/TESTING.md)

Design rationale for the five biggest decisions is in [`ENGINEERING.md`](ENGINEERING.md).

---

## Demo

A 21-second animated walkthrough, built in HyperFrames from the app's own components and design tokens: a PDF lands in the drop zone, walks `PENDING → PROCESSING → Ready`, the tutor answers a question with a source citation, then a generated flashcard gets graded and the due count ticks down.

[![StudyForesight demo — click to play](demo/demo.jpg)](demo/demo.mp4)

**[▶ Get the video](https://github.com/Alexm-picard/ai-study-program/raw/main/demo/demo.mp4)** — 1080p, 21s, with sound (2.1 MB MP4; GitHub serves it as a download, so open it in your player).

The HyperFrames composition that produced it, plus the brief behind it, is in [`demo/`](demo/).

---

## Measured Metrics

| Metric | Value | How measured |
|--------|-------|-------------|
| Backend tests | **1,339** = 1,269 unit + 10 property + 52 integration + 8 benchmarks | `pytest --collect-only -q`, as of 2026-12-10 |
| Backend line coverage | **86.93%** of `api/`, `services/`, `workers/`, `models/` (enforced floor: 75%) | Unit + property suite on Python 3.11, as of 2026-12-10 |
| Offline eval: context precision | **0.981** | 52 questions, ground-truth passages stand in for retrieval, token-overlap scoring; run 2026-12-10 ([result](eval/results/eval_offline_20261211_001155.json)) |
| Offline eval: answer faithfulness | **0.984** | Same run; token-overlap heuristic, not an LLM judge |

### Latency targets (not yet measured)

These are thresholds. No recorded run in the repo measures them yet.

| Target | Value | Defined in | Status |
|--------|-------|------------|--------|
| `/study/query` p95, cache miss (embedding + pgvector + LLM) | ≤ 800 ms | [`docs/SLO.md`](docs/SLO.md) §1; gate in [`load-test.yml`](.github/workflows/load-test.yml) | No recorded result. The nightly load test has no login configured, so it only exercises `/health` |
| `/study/query` p95, semantic-cache hit | < 10 ms | Not defined in any SLO or benchmark | Unverified |
| Vector search p95, HNSW index at 100k chunks | < 50 ms | Pass threshold printed by [`scripts/bench_vector_search.py`](scripts/bench_vector_search.py) (`make bench`) | No benchmark output recorded |
| Benchmark regression gate | Fail CI when a benchmark is > 25% slower than baseline | [`scripts/check_benchmarks.py`](scripts/check_benchmarks.py), CI `benchmarks` job | Inactive: `tests/benchmarks/baseline.json` is gitignored, so CI finds no baseline and the check exits 0 |

---

## Architecture

### C4 Level 2 — Container Diagram

```mermaid
C4Container
    title StudyForesight — Container Diagram

    Person(user, "Student", "Uploads documents, studies with flashcards and RAG chat")

    System_Boundary(sf, "StudyForesight") {
        Container(frontend, "React SPA", "React 19 / Vite / TypeScript", "Study UI, document library, flashcard review, collaborative editor")
        Container(api, "FastAPI Backend", "Python 3.11 / FastAPI / SQLAlchemy", "REST API: auth, document ingestion, RAG, SRS, analytics")
        Container(worker, "Document Worker", "Python (FastAPI BackgroundTasks)", "Text extraction, chunking, embedding, preview generation")
        ContainerDb(postgres, "Postgres + pgvector", "Supabase Postgres 15", "Users, documents, chunks (1024-dim embeddings), flashcards, sessions")
        ContainerDb(redis, "Redis", "Upstash Redis", "Semantic cache, rate limiting, idempotency keys")
        Container(storage, "Object Storage", "Supabase Storage", "Raw uploaded files (private bucket)")
    }

    System_Ext(clerk, "Clerk", "Auth & user management (JWKS RS256)")
    System_Ext(cloudflare, "Cloudflare Workers AI", "bge-large-en-v1.5 embeddings + llama-3.1-8b-instruct inference")
    System_Ext(qstash, "Upstash QStash", "Optional external producer of signed processing requests (ADR-0015)")

    Rel(user, frontend, "Uses", "HTTPS")
    Rel(frontend, api, "API calls", "HTTPS / JSON + JWT")
    Rel(frontend, clerk, "Auth", "HTTPS")
    Rel(api, postgres, "Reads/Writes", "SQLAlchemy / pgvector")
    Rel(api, redis, "Cache & rate-limit", "TLS")
    Rel(api, storage, "Upload/Download", "HTTPS")
    Rel(api, clerk, "JWKS verification", "HTTPS")
    Rel(worker, cloudflare, "Embed text + generate", "HTTPS")
    Rel(worker, postgres, "Write chunks", "SQLAlchemy")
    Rel(qstash, api, "POST /internal/process-document", "HTTPS + sig")
```

### RAG Query Sequence

```mermaid
sequenceDiagram
    participant U as Browser
    participant A as FastAPI
    participant R as Redis (cache)
    participant P as Postgres (pgvector)
    participant C as Cloudflare AI

    U->>A: POST /study/query {question}
    A->>R: exact-match, then semantic cache (cosine ≥ 0.95)
    alt cache hit
        R-->>A: cached answer
        A-->>U: answer + sources
    else cache miss
        A->>C: embed question → 1024-dim vector
        C-->>A: vector
        A->>P: SELECT chunks ORDER BY embedding <=> $vec LIMIT 10
        P-->>A: top-10 chunks
        A->>A: MMR rerank (embedding cosine) → top-5
        A->>C: llama-3.1-8b-instruct (system + context + question)
        C-->>A: answer text
        A->>R: SET cache (TTL 3600s)
        A-->>U: answer + chunks + follow-up questions
    end
```

### Document Processing Pipeline

```
POST /documents/upload
  → SHA-256 duplicate check
  → Supabase Storage upload
  → BackgroundTask: process_document()
      ├── TextExtractor  (PDF → pypdf, IMAGE → RapidOCR, AUDIO → Whisper, DOCX → python-docx)
      ├── TextChunker    (FIXED_SIZE for PDF/OCR/audio; TXT/DOCX strategy assigned per user by A/B test)
      ├── EmbeddingGenerator  (Cloudflare Workers AI bge-large-en-v1.5, 1024-dim)
      ├── pgvector upsert  (HNSW index, cosine ops)
      └── Preview generation  (thumbnail/HTML/waveform stored as JSONB)
```

### RAG Query Flow

```
POST /study/query
  → Semantic cache check  (Redis, cosine similarity threshold)
  → Embed question  →  pgvector similarity search
  → MMR reranking  (Maximal Marginal Relevance on embedding cosine; Jaccard fallback when embeddings are missing)
  → LLM call  (Cloudflare llama-3.1-8b-instruct)
  → Cache store + analytics
  → Return: answer + source chunks + follow-up questions + flashcard suggestions
```

### Chunking Strategies

| Strategy | When Used | How |
|----------|-----------|-----|
| `FIXED_SIZE` | OCR / audio transcripts | 500-token windows, 50-token overlap |
| `SLIDING_WINDOW` | Dense technical text | Configurable stride |
| `SEMANTIC_PARAGRAPH` | Structured text | Paragraph boundary detection |
| `SEMANTIC_EMBEDDING` | Rich documents | Embed sentences, detect topic boundary via cosine divergence |

### Spaced Repetition

SM-2 algorithm with content-difficulty adjustment (`services/spaced_repetition.py`). New cards are due immediately. Easiness factor updated on each review based on quality rating (0–5). `services/gap_detection.py` surfaces knowledge gaps from review history.

### Real-time Collaboration

StudyDocs uses Yjs CRDT + WebSocket (`api/editor_collab.py`) for conflict-free concurrent editing. The broadcast layer uses **Redis pub/sub** (`collab:{doc_id}` channels) so the sync layer is stateless and horizontally scalable — any number of API instances can serve the same document without shared in-memory state. Gracefully falls back to in-process broadcast when Redis is unavailable (local dev without Redis).

Documents are indexed into pgvector for RAG retrieval alongside uploaded files.

### Adaptive Difficulty

`services/adaptive_difficulty.py` computes a `DifficultyLevel` (BEGINNER / INTERMEDIATE / ADVANCED) from the user's average SM-2 easiness factor across reviewed flashcards. This level is injected into the RAG system prompt so explanations are automatically calibrated to the user's current mastery. Surfaced in the Study page as a live badge.

---

## Engineering Depth

| Area | Implementation |
|------|---------------|
| **Semantic caching** | Redis: exact match on the question's SHA-256, then embedding similarity (default cosine ≥ 0.95); oldest-first eviction at 200 entries/user, 1 h TTL refreshed on each hit. Every key is namespaced by user UUID (`cache:{user_id}:…`, `cache:exact:{user_id}:…`), so lookups never read another user's entries; keys are not scoped by document or tutoring mode, and only uploads (not deletes or reprocessing) invalidate a user's cache |
| **Circuit breaker** | CLOSED → OPEN → HALF_OPEN state machine wrapping LLM, embedding, and storage calls |
| **A/B testing** | Deterministic hash-based variant assignment (no DB queries), PostHog outcome tracking |
| **Rate limiting** | Per-user Redis sliding window; upload 10/hr, AI 60/min, default 100/min; 3× premium multiplier |
| **Budget guard** | Daily/monthly token cost limits, concurrent request cap, kill switch |
| **Eval framework** | 52-question dataset across 15 subjects; four token-overlap metrics (context precision, context recall, faithfulness, relevance); offline, mock-LLM and live modes. An LLM-as-judge faithfulness hook exists (`eval/metrics.py:compute_llm_faithfulness`) but the runner only drives it with a deterministic stub |
| **Distributed tracing** | Correlation IDs on every request; `/internal/trace/{id}` endpoint shows per-stage timing |
| **Graceful shutdown** | Lifespan handler: disposes the DB pool + flushes buffered PostHog events on SIGTERM |
| **Structured logging** | JSON format via python-json-logger; `LOG_FORMAT=json` env var |
| **Multi-stage Docker** | Builder + slim runtime image, non-root appuser (UID 1001), HEALTHCHECK |

---

## RAG Quality

One dataset: [`eval/dataset.json`](eval/dataset.json), 52 questions across 15 subjects (biology, computer science, history, physics, chemistry, mathematics, and more), each with a reference answer and the passage that supports it.

**Method: offline mode (`make eval-offline`).** Retrieval and generation are both skipped. Each question's ground-truth passage stands in for the retrieved chunks and its reference answer stands in for the generated answer, then four token-overlap heuristics score the result. No LLM or embedding model is called. These scores check the dataset and the metric code and act as an upper bound; they are not a measurement of the live pipeline.

| Metric | Score | How it is computed ([`eval/metrics.py`](eval/metrics.py)) |
|--------|-------|-----------------------------------------------------------|
| Context Precision | **0.981** | Share of retrieved chunks whose token cosine with the question is > 0.1 |
| Context Recall | 0.584 | Share of reference-answer tokens that appear in the retrieved chunks |
| Answer Faithfulness | **0.984** | Share of answer sentences (> 3 words) whose token cosine with the context is > 0.15 |
| Answer Relevance | 0.311 | Token cosine between the question and the answer |
| **Overall** | **0.749** | 0.25 × precision + 0.25 × recall + 0.30 × faithfulness + 0.20 × relevance |

Answer relevance is low because the metric is a set-overlap cosine, |Q∩A| / √(|Q|·|A|), and questions are much shorter than answers (median 9 vs 35 unique tokens), so even an answer that repeats every question word scores at most √(|Q|/|A|), which averages 0.50 on this dataset.

Run on 2026-12-10: [`eval/results/eval_offline_20261211_001155.json`](eval/results/eval_offline_20261211_001155.json) (filename timestamp is UTC). The newest result is served at `/eval/results` and displayed in the Eval Dashboard page. `make eval-mock-llm` adds an embedding-relevance score and an LLM-as-judge faithfulness score, but both are computed by deterministic local stubs, not a model. `make eval` runs the same four metrics against the live pipeline; no live-run results are committed.

### Chunking Strategy Benchmark

Benchmarked across 5 documents from 5 domains ([`eval/results/chunking_comparison.md`](eval/results/chunking_comparison.md), 2026-04-15; `make benchmark-chunking` reproduced the same numbers on 2026-12-10):

| Strategy | Avg Chunks/Doc | Avg Tokens/Chunk | Coherence ↑ | Boundary Overlap ↓ |
|----------|---------------|------------------|-------------|-------------------|
| `FIXED_SIZE` | 1.0 | 232.8 | 0.148 | **0.095** |
| `SLIDING_WINDOW` | 1.0 | 232.8 | 0.148 | 0.095 |
| `SEMANTIC_PARAGRAPH` | 4.4 | 52.9 | **0.169** | 0.120 |

`SEMANTIC_PARAGRAPH` achieves the highest intra-chunk coherence (tighter topic focus). `FIXED_SIZE` has the cleanest chunk boundaries. The production pipeline uses `FIXED_SIZE` for PDF, OCR and audio text; TXT/DOCX uploads get `FIXED_SIZE`, `SLIDING_WINDOW` or `SEMANTIC_PARAGRAPH` from a deterministic per-user A/B assignment (`services/ab_testing.py`).

---

## Impact — 2026 Q2 hardening sweep

A multi-week sweep covering correctness, performance, and operational
readiness. Each row is a concrete measurable delta against the same
codebase a month earlier. Details in
[ADR-0016](docs/adr/0016-phase-1-3-completion-status.md) and
[ADR-0017](docs/adr/0017-phase-4-completion-status.md).

| Area | Before | After | Where |
|------|--------|-------|-------|
| **RLS policy coverage** | 4 `user_id` tables (+ `chat_messages`) have policies, 11 tracked gaps | All 15 `user_id` tables (+ `chat_messages`) have policies, `_KNOWN_RLS_GAPS = frozenset()` | `alembic/versions/0007_rls_backfill.py`, `tests/integration/test_rls_coverage.py` |
| **Data integrity** | No numeric/enum CHECK constraints | CHECKs on flashcards EF/interval/repetitions, users storage, budget amounts, tutoring_mode enum | `alembic/versions/0008_check_constraints.py` |
| **Budget race** | Non-atomic check-then-charge (double-billing under concurrency) | Per-user Postgres advisory lock serialising check+charge | `services/budget_guard.py` + 6 regression tests |
| **Idempotency** | Redis-only `SET NX` (fails open on eviction) | Two-tier: Redis fast path + Postgres `processed_messages` authoritative | `workers/idempotency.py` + `alembic/versions/0006_processed_messages.py` |
| **Prompt injection** | Length check only | Sealed `<UNTRUSTED_*>` tags + output sanitiser + 13 regression tests | `services/rag/prompts.py` + `tests/test_prompt_injection_defense.py` |
| **Upload hardening** | MIME + magic-byte check | + PDF active-content scan (`/JavaScript`, `/Launch`, `/OpenAction`, `/EmbeddedFile`) + DOCX macro/ActiveX/embedded-exe rejection | `api/security.py:scan_file_content` + 14 tests |
| **Security headers** | HSTS + X-Frame + CSP | + COOP/CORP + CSP `frame-ancestors 'none'` + 9 tests | `api/security_headers.py` |
| **Layout.tsx** | 662 LOC, god component | 251 LOC, 5 extracted sibling components | `frontend/src/components/` |
| **Study.tsx** | 431 LOC, 20 useState hooks | 249 LOC, 5 extracted sub-components + 1 custom hook | `frontend/src/pages/Study.tsx` |
| **Inline hex colors** | 245 sites across 22 files | 93 sites (−62%), canonical palette via CSS vars | `frontend/src/index.css` |
| **TS strict flags** | `strict` only | `+ noUnusedLocals + noUnusedParameters + noImplicitReturns + noUncheckedIndexedAccess` | `frontend/tsconfig.app.json` |
| **Chat sessions N+1** | `len(s.messages)` per row (N+1) | Single LEFT JOIN + COUNT aggregate | `api/study/chat.py:list_chat_sessions` |
| **Analytics aggregations** | Python `.all()` + iterate | SQL `CASE` buckets + `GROUP BY date` | `api/study/_analytics_helpers.py` |
| **Pagination** | Offset-based on documents list | Offset + opaque keyset cursor + `next_cursor` in response | `api/pagination.py` + `api/documents/crud.py` |
| **Pre-auth RLS** | Broken by FORCE RLS on `users` | `rls_bypass(session)` context manager for JWT + webhook paths | `models/database.py` |
| **Repository pattern** | 3 aggregates | 5 aggregates (+ ChatRepository, UserRepository), adopted in auth + chat routes + webhook | `services/repositories/` |

Also shipped (from the same effort, not in the table):
rescued production from a mid-stream migration state into a clean
`0008_check_constraints` head with zero user-visible downtime
([postmortem](docs/postmortems/2026-04-24-migration-rescue.md));
[ADR-0015](docs/adr/0015-queue-consolidation.md) documenting the
single-dispatch queue design; and
[ENGINEERING.md](ENGINEERING.md) explaining the top five design
decisions and their tradeoffs in plain prose.

---

## Testing

```bash
# Backend: all 1,339 tests (integration tier needs Docker for testcontainers)
pytest -x -q

# Frontend: unit + accessibility tests
cd frontend && npm test

# E2E: Playwright tests (auth routing, public pages)
cd frontend && npx playwright test
```

Backend test tiers (counts from `pytest --collect-only -q` as of 2026-12-10; 1,339 total):
- **Unit** (SQLite in-memory, fast): 1,269 tests. Third-party SDKs stubbed at `sys.modules` level. Together with the property tier: 86.93% line coverage of `api/`, `services/`, `workers/`, `models/` on Python 3.11; CI fails below 75% (`--cov-fail-under=75`).
- **Integration** (real Postgres + pgvector via testcontainers): 52 tests covering document insert/query, flashcard SM-2 updates, cascade deletes, JSONB preview round-trips, and row-level security through the real endpoints. See `tests/integration/`.
- **Property** (Hypothesis): 10 tests for SM-2 algorithm invariants (EF ≥ 1.3, monotonic intervals) + MMR rerank invariants.
- **Benchmarks** (pytest-benchmark): 8 tests over the MMR reranker, SM-2 scheduler, and output sanitiser. See `tests/benchmarks/`.
- **Contract** (Schemathesis): OpenAPI schema conformance for the public endpoints (`/health`, `/ready`, `/`) on every CI run.
- **Nightly load** (Locust): 100 concurrent users, 2-minute run — SLA gate: p95 < 800 ms, error rate < 1%. Without a `LOCUST_AUTH_TOKEN` secret it only exercises `/health`.

---

## Live Demo

Public demo: **<https://studyforesight.com>** (API: `api.studyforesight.com`, auth: `clerk.studyforesight.com`).

To run locally instead:

```bash
docker compose up -d postgres redis           # Postgres + Redis
pip install -r requirements.txt && uvicorn api.main:app --reload
cd frontend && npm install && npm run dev
```

---

## Getting Started (5 minutes)

### Prerequisites

- Python 3.11+
- Node 20+
- Docker (for Postgres + Redis)

### 1. Clone and start infrastructure

```bash
git clone https://github.com/Alexm-picard/ai-study-program
cd ai-study-program
docker compose up -d postgres redis   # Postgres (pgvector) + Redis only
```

### 2. Configure environment

```bash
cp .env.example .env
# Open .env and fill in:
#   CLERK_SECRET_KEY, CLERK_PUBLISHABLE_KEY, CLERK_JWKS_URL
#   CLOUDFLARE_ACCOUNT_ID, CLOUDFLARE_API_TOKEN
#   SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY
```

Minimum required keys for local dev: Clerk + Cloudflare Workers AI. Supabase Storage is needed for file uploads.

### 3. Backend

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt

# Apply migrations
DIRECT_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/studyforesight \
  python -m alembic upgrade head

# Start API
uvicorn api.main:app --reload
# → http://localhost:8000
# → http://localhost:8000/docs  (Swagger UI)
```

### 4. Frontend

```bash
cd frontend
cp .env.example .env.local    # add VITE_CLERK_PUBLISHABLE_KEY
npm install
npm run dev
# → http://localhost:5173
```

---

## Development Commands

```bash
make dev            # docker compose up -d (also starts the api + frontend containers)
make test           # Run all backend tests
make test-cov       # Tests with HTML coverage report
make lint           # ruff + black check
make format         # black + ruff --fix
make type-check     # mypy

# Evaluation
make eval               # Run RAG eval against live backend
make eval-offline       # Run with expected answers (no LLM calls)
make eval-mock-llm      # Run with mock LLM (realistic metrics, no cost)
make benchmark-chunking # Compare chunking strategies

# Migrations (requires direct DB connection)
DIRECT_DATABASE_URL=postgresql://... python -m alembic upgrade head
DIRECT_DATABASE_URL=postgresql://... python -m alembic revision -m "description"
```

---

## API Reference

Full interactive docs at `http://localhost:8000/docs` (Swagger UI).

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/documents/upload` | Upload file (PDF, DOCX, TXT, image, audio) |
| `GET` | `/documents` | List documents with pagination + search |
| `DELETE` | `/documents/{id}` | Soft-delete document |
| `GET` | `/documents/{id}/preview` | Get rendered preview (HTML/thumbnail/waveform) |
| `POST` | `/study/query` | RAG query against user's documents |
| `GET` | `/study/flashcards/due` | Get due flashcards |
| `POST` | `/study/flashcards/review` | Submit SM-2 review (quality 0–5) |
| `POST` | `/study/chat/sessions` | Create chat session |
| `POST` | `/study/chat/sessions/{id}/messages` | Send message with RAG context |
| `GET` | `/study/analytics` | Study analytics (retention, streak, query history) |
| `GET` | `/study/gaps` | Knowledge gap report (weak topics by SM-2 easiness factor) |
| `GET` | `/study/difficulty` | Adaptive difficulty level (beginner / intermediate / advanced) |
| `GET` | `/study/query/stream` | Streaming RAG response via Server-Sent Events |
| `GET` | `/study/flashcards/export` | Export flashcards as FSRS-compatible JSON or Anki format |
| `GET` | `/study/export` | Export all study data as JSON |
| `GET` | `/health` | Liveness check |
| `GET` | `/ready` | Readiness check (DB, Redis, embeddings) |
| `GET` | `/internal/ws-stats` | WebSocket connection stats |
| `GET` | `/internal/trace/{request_id}` | Per-request pipeline timing |
| `GET` | `/eval/results` | Latest RAG eval scores (public) |

---

## Deployment

| Service | Platform | Trigger |
|---------|----------|---------|
| Backend | Render (Docker) | Push to `main` (requires manual approval) |
| Frontend | Vercel | Push to `main` (automatic) |
| Staging | Render | Push to `develop` (automatic + smoke tests) |

CI pipeline: lint (ruff, black) → type check (mypy, with untyped-def checks on `services/rag/` and `services/semantic_cache/`) → SAST (bandit, pip-audit) → backend unit + integration tests → frontend build → Trivy CVE scan (blocks on CRITICAL; HIGH is reported to the Security tab). Pushes to `develop` deploy to staging and run smoke tests; production deploys from `main` after the backend tests and security scan pass.

Migrations are defined as a separate Render job (`studyforesight-migrate` in `infrastructure/render.yaml`, running `alembic upgrade head`) rather than on web-service boot, which avoids the multi-instance race where each replica runs its own migration. See [ROLLBACK.md](docs/deployment/ROLLBACK.md) for the rollback runbook.

---

## License

Proprietary — all rights reserved.
