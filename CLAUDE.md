# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this project does
AI-powered study platform. Users upload documents (PDF, DOCX, TXT, IMAGE, AUDIO) which are processed into flashcards and AI-powered chat sessions with spaced repetition (SM-2 algorithm).

## Stack
- **Backend**: Python 3.11, FastAPI, SQLAlchemy 2.x, Alembic, Supabase Postgres
- **Frontend**: React 19, TypeScript, Vite 7, Tailwind CSS 4
- **Auth**: Clerk (JWT RS256 / JWKS) — `clerk_user_id` is the Clerk string ID; `user_id` is UUID PK in DB
- **Storage**: Supabase Storage (private bucket)
- **Vector DB**: Pinecone
- **Queue**: Upstash QStash → `/internal/process-document`
- **Cache**: Upstash Redis (semantic cache + rate limiting)
- **LLM/Embeddings**: Cloudflare Workers AI
- **Payments**: Stripe | **Email**: Resend | **Analytics**: PostHog | **Errors**: Sentry

## Commands

### Backend
```bash
uvicorn api.main:app --reload          # dev server
pip install -r requirements.txt        # install deps
pip install -r requirements-dev.txt    # install dev deps
pytest                                 # run all tests
pytest tests/test_documents.py         # run single test file
pytest tests/test_documents.py::test_upload_document_with_valid_txt_file_returns_202  # single test
pytest -x -q                           # stop on first failure, quiet
make lint                              # ruff + black --check
make format                            # black + ruff --fix
```

### Migrations (requires DIRECT_DATABASE_URL)
```bash
alembic upgrade head                   # apply all migrations
alembic revision -m "description"      # create new migration
```

### Frontend
```bash
cd frontend && npm run dev             # dev server (Vite, port 5173)
cd frontend && npm run build           # production build + type check
```

## Architecture

### Request flow
```
Browser → Clerk JWT → FastAPI (api/main.py)
                          ├── RateLimitMiddleware (Redis zadd sliding window)
                          ├── MetricsMiddleware
                          └── Router → Depends(get_current_user) → handler
```

`get_current_user` (`api/auth.py`) validates the Bearer JWT via Clerk's JWKS endpoint, then looks up the User row by `clerk_user_id` (string), not `user_id` (UUID). This distinction matters everywhere.

### Document processing pipeline
```
POST /documents/upload
  → validate type/size/quota
  → SHA-256 duplicate check (file_hash column)
  → upload to Supabase Storage
  → create Document row (PENDING)
  → BackgroundTasks(_process_document_background)   ← primary path
  → QStash publish (non-fatal fallback)

_process_document_background → process_document_message (workers/document_processor.py)
  → TextExtractor.extract_text()     workers/text_extraction.py
      PDF → pypdf
      IMAGE → RapidOCR (rapidocr-onnxruntime, no system deps)
      AUDIO → Cloudflare Workers AI Whisper (binary octet-stream body)
      TXT/DOCX → standard decode / python-docx
  → TextChunker                      workers/chunking.py
      TEXT/DOCX → SEMANTIC_PARAGRAPH
      PDF/IMAGE/AUDIO → FIXED_SIZE
  → EmbeddingGenerator               workers/embeddings.py (singleton)
      → Cloudflare Workers AI text embeddings
  → Pinecone upsert (metadata content capped at 1000 chars)
  → Document status → COMPLETED
```

QStash also delivers to `/internal/process-document` which calls the same `process_document_message`. Idempotency is enforced via atomic Redis SETNX in `workers/idempotency.py`.

### Study / RAG flow
```
POST /study/query
  → semantic cache check (Redis)
  → embed question → Pinecone similarity search
  → MMR reranking (Jaccard token overlap)
  → construct_prompt() → (system_prompt, user_prompt)
  → LLMService.generate_response() → Cloudflare Workers AI
  → cache store
  → return answer + source chunks + follow-up questions + flashcards
```

`construct_prompt()` always returns a tuple `(system_prompt, user_prompt)` — never a single string.

### Chat sessions
`POST /study/chat/sessions` → creates `ChatSession`; `POST /study/chat/sessions/{id}/messages` → calls RAG engine with conversation history, streams or returns `ChatMessage`.

### Flashcard SRS
`services/flashcard_service.py` + `services/spaced_repetition.py`. SM-2 algorithm. New cards are due immediately (not +1 day). `Flashcard.user_id` stores Clerk ID (string) — inconsistent with all other models that use UUID FK. Known tech debt.

### Auth identity inconsistency
- `users.user_id` — UUID (PK)
- `users.clerk_user_id` — Clerk string (e.g. `user_abc123`)
- `flashcards.user_id` — stores Clerk string directly (no FK, legacy)
- All other tables FK to `users.user_id` (UUID)

## Key conventions

- **Error responses**: always `{ "detail": "..." }` (FastAPI default)
- **No print()**: use `logger = logging.getLogger(__name__)` everywhere
- **No `next(get_db())`**: always use FastAPI `Depends(get_db)` or a context manager
- **Pinecone metadata**: truncate content to ≤ 1000 chars before upsert
- **Async routes**: never call blocking I/O in async FastAPI handlers; Cloudflare/httpx calls in workers run in background threads (sync httpx is safe there)
- **CORS**: `allowed_origins` from `settings.allowed_origins` env var — never hardcode `["*"]` with credentials
- **Singletons**: `get_rag_engine()`, `get_llm_service()`, `get_embedding_generator()` — all cached; don't instantiate directly in handlers

## Testing
Tests use SQLite in-memory via an extensive conftest at `tests/conftest.py`. All third-party SDKs (Pinecone, Supabase, Clerk, QStash, Redis, Stripe, PostHog, etc.) are stubbed at `sys.modules` level before any app import. PostgreSQL-specific types (UUID, JSONB, ARRAY) are monkey-patched to SQLite equivalents.

The `client` fixture has `raise_server_exceptions=False` — test failures show as 500 responses. To debug a failing test, add `pytest -s` and look at the logged exception in the server output.

**Linter gotcha**: The pre-commit hook runs `black` and `ruff`. If you add a stdlib import (e.g. `import hashlib`) and the code using it is not yet in the same file, `ruff` will remove it as unused on the next edit. Always add the import and its usage in the same edit.

## Deployment

- **Backend**: Render (Docker via `Dockerfile`). Build command: `pip install -r requirements.txt`. Python 3.11 pinned via `.python-version`.
- **Frontend**: Vercel (configured in `frontend/vercel.json` + root `vercel.json`).
- **Migrations**: run manually with `DIRECT_DATABASE_URL` (pooler URL doesn't support `SET` commands Alembic uses).
- **Env vars on Render**: `ALLOWED_ORIGINS` must include the Vercel frontend URL (comma-separated). `CLERK_JWKS_URL` is required — missing it causes 503 on every authenticated endpoint.
