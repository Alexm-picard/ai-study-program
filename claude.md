# kiro-app — Project DNA
Last updated: 2026-03-22 | Stack: Python 3.11, FastAPI, React 19, TypeScript

## What this project does
AI-powered study platform that transforms notes and documents into active learning.
Users upload documents (PDF, DOCX, TXT) which are processed via RAG pipelines into
flashcards and AI-powered study sessions with spaced repetition.

## Stack
- **Backend**: Python 3.11 + FastAPI + SQLAlchemy 2.x + Alembic + Supabase Postgres
- **Frontend**: React 19 + TypeScript + Vite 7 + Tailwind CSS 4
- **Auth**: Clerk (JWT RS256 / JWKS) — `clerk_user_id` is the Clerk string ID; `user_id` is UUID PK
- **Storage**: Supabase Storage (private bucket)
- **Vector DB**: Pinecone
- **Queue**: Upstash QStash (workers called via `/internal/process-document`)
- **Cache**: Upstash Redis (semantic cache + rate limiting)
- **LLM/Embeddings**: Cloudflare Workers AI
- **Payments**: Stripe
- **Email**: Resend
- **Analytics**: PostHog
- **Error Tracking**: Sentry

## Entry points
- Backend: `api/main.py` → uvicorn
- Frontend: `frontend/src/main.tsx` → Vite
- Document worker: `workers/document_processor.py`
- Migrations: `alembic/versions/` — run with `DIRECT_DATABASE_URL`

## Critical conventions
- **Auth lookup**: `get_current_user` looks up by `clerk_user_id` (string), NOT `user_id` (UUID)
- **Flashcard.user_id**: Stores Clerk ID (string) directly — inconsistent with User model (known tech debt)
- **CORS**: `allowed_origins` comes from `settings.allowed_origins` env var — never hardcode `["*"]` with credentials
- **Chunking**: TEXT/DOCX → SEMANTIC_PARAGRAPH; PDF → FIXED_SIZE
- **Prompts**: `construct_prompt()` returns `(system_prompt, user_prompt)` tuple
- **Error responses**: always `{ "detail": "..." }` (FastAPI default)
- **No print()**: use `logger` from Python's logging module everywhere
- **Idempotency**: document processing uses atomic SETNX via `try_claim()` in `workers/idempotency.py`

## What NOT to do
- No `print()` in any service or API file — use `logger`
- No `next(get_db())` pattern — always use FastAPI `Depends(get_db)` or a context manager
- No `allow_origins=["*"]` with `allow_credentials=True` — invalid and insecure
- No direct Pinecone metadata > 1000 chars — truncate before upsert
- No synchronous blocking calls in async FastAPI routes
- No hardcoded secrets — all in env vars via `api/config.py` Settings class

## Key files to know
- `api/config.py` — Settings (pydantic-settings), all env vars live here
- `api/main.py` — App factory, CORS, global exception handler, router mounts
- `api/middleware.py` — Rate limiting (Redis zadd), request logging
- `models/database.py` — SQLAlchemy engine, session factory, Base
- `services/rag_engine.py` — RAG query pipeline (singleton)
- `services/llm_service.py` — Cloudflare Workers AI client (singleton)
- `services/flashcard_service.py` — SM-2 spaced repetition + flashcard CRUD
- `workers/document_processor.py` — Full document pipeline (extract → chunk → embed → upsert)
- `workers/embeddings.py` — EmbeddingGenerator singleton
- `workers/idempotency.py` — Atomic idempotency via Redis SETNX

## Not yet implemented (stubs)
- OCR for PDF/IMAGE — raises NotImplementedError
- Speech-to-Text for AUDIO — raises NotImplementedError
- `oauth_states` dict is in-memory (loses state on restart) — TODO: move to Redis

## Environment
- Local dev: `uvicorn api.main:app --reload` + `cd frontend && npm run dev`
- Tests: `venv/bin/python -m pytest tests/ -q`
- Migrations: `alembic upgrade head` (requires `DIRECT_DATABASE_URL`)
