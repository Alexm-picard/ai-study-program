# StudyForesight — Architecture

> **REMOVED 2026-05-08:** The Google Drive integration was removed to avoid Google OAuth verification requirements. Any references to `api/google_drive/`, `/integrations/google-drive`, `/oauth/google/callback`, or `drive_file_id` in this document are retained for historical reference only and no longer reflect the running system.

## Component Overview

```
Browser
  │
  ├── Clerk (auth)          ← JWT RS256, JWKS endpoint
  │
  └── Vercel (frontend)
        │  React 19 + Vite + Tailwind
        │  API calls via ApiClient (snake_case → camelCase transform)
        │
        ▼
    Render (backend)
      FastAPI / Python 3.11
        │
        ├── api/middleware.py         JWTContextMiddleware → RateLimitMiddleware
        │                             MetricsMiddleware → TraceMiddleware
        │                             SecurityHeadersMiddleware → CorrelationIDMiddleware
        │
        ├── api/study/                RAG query, flashcards, chat, analytics
        ├── api/documents/            Upload, CRUD, preview
        ├── api/google_drive/         OAuth PKCE, file listing, import
        ├── api/editor_collab.py      Yjs WebSocket relay (Redis pub/sub)
        │
        ├── services/rag/             Custom RAG engine (engine, mmr, expansion, prompts)
        ├── services/semantic_cache/  Redis cosine-similarity cache
        ├── services/circuit_breaker  CLOSED→OPEN→HALF_OPEN state machine
        ├── services/flashcard_service SM-2 spaced repetition
        │
        ├── workers/document_processor.py   Background processing pipeline
        ├── workers/text_extraction.py       PDF/IMAGE/AUDIO/DOCX→text
        ├── workers/chunking.py              Paragraph/fixed/sliding chunking
        ├── workers/embeddings.py            Cloudflare Workers AI (1024-dim)
        │
        ├── Supabase Postgres + pgvector     Primary datastore + vector search
        ├── Upstash Redis                    Semantic cache, rate limits, collab pub/sub
        └── Supabase Storage                 Raw file storage (private bucket)
```

## Upload → Process → Query Sequence

```
Browser          FastAPI          BackgroundTask       Cloudflare AI      pgvector
   │                │                   │                    │                │
   │─POST /upload──▶│                   │                    │                │
   │                │──SHA-256 check────▶(DB)                │                │
   │                │──upload file─────▶(Supabase Storage)   │                │
   │                │──create Document(PENDING)──────────────▶(DB)            │
   │                │──enqueue──────────▶│                    │                │
   │◀──202 accepted─│                   │                    │                │
   │                │                   │──extract text      │                │
   │                │                   │──chunk text        │                │
   │                │                   │──embed chunks──────▶               │
   │                │                   │◀──1024-dim vectors─│                │
   │                │                   │──upsert chunks──────────────────────▶
   │                │                   │──generate preview  │                │
   │                │                   │──update Document(COMPLETED)─────────▶

Browser          FastAPI          services/rag/         Redis cache        pgvector
   │                │                   │                    │                │
   │─POST /study/query──────────────────▶                   │                │
   │                │                   │──exact cache check─▶               │
   │                │                   │──embed question────▶(Cloudflare)   │
   │                │                   │──semantic cache────▶               │
   │                │                   │──vector search──────────────────────▶
   │                │                   │◀──top-k chunks─────────────────────│
   │                │                   │──MMR rerank (NumPy)│                │
   │                │                   │──LLM call──────────▶(Cloudflare)   │
   │                │                   │──cache store───────▶               │
   │◀──answer + sources + flashcards────│                    │                │
```

## Failure Modes

| Component | Failure mode | Handling |
|-----------|-------------|----------|
| Cloudflare AI (embeddings) | Timeout / 429 | `CircuitBreaker`: OPEN after 5 failures; `EmbeddingTimeoutError` raised |
| Cloudflare AI (LLM) | Timeout | `CircuitBreaker` + 3-attempt retry with exponential backoff |
| Redis (cache) | Unreachable | Cache miss on read; write silently skipped; request continues |
| Supabase Storage | Unreachable | Upload fails with 503; document stays PENDING |
| pgvector | Connection error | FastAPI 503; `/ready` probe returns `unavailable` |
| JWT (Clerk) | Invalid signature | 401; `request.state.user_id = None` |
| SQS queue | Publish failure | Non-fatal; BackgroundTasks path already running; logged at WARNING |

## Key Design Decisions

See `docs/adr/` for full decision records:

- [ADR 0001](adr/0001-custom-rag-vs-langchain.md) — Custom RAG engine vs. LangChain (LangChain removed)
- [ADR 0002](adr/0002-srs-algorithm-choice.md) — SM-2 kept; FSRS removed
- [ADR 0003](adr/0003-migration-baseline-squash.md) — Migration baseline squash
- [ADR 0004](adr/0004-query-expansion-strategy.md) — Query-time expansion with LRU cache
- [ADR 0005](adr/0005-async-sqlalchemy.md) — Async SQLAlchemy deferred pending testcontainers
- [ADR 0006](adr/0006-test-infrastructure.md) — Testcontainers approach (deferred)
- [ADR 0007](adr/0007-queue-backend.md) — BackgroundTasks + SQS; QStash removed
- [ADR 0008](adr/0008-jwt-validation.md) — Single JWT verification point
