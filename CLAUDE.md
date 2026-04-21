# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this project does
AI-powered study platform called **StudyForesight**. Users upload documents (PDF, DOCX, TXT, IMAGE, AUDIO) which are processed into flashcards and AI-powered chat sessions with spaced repetition (SM-2 algorithm). Google Drive integration allows importing files directly from a connected Drive account.

## Stack
- **Backend**: Python 3.11, FastAPI, SQLAlchemy 2.x, Alembic, Supabase Postgres
- **Frontend**: React 19, TypeScript, Vite 7, Tailwind CSS 4
- **Auth**: Clerk (JWT RS256 / JWKS) — `clerk_user_id` is the Clerk string ID; `user_id` is UUID PK in DB
- **Storage**: Supabase Storage (private bucket)
- **Vector DB**: pgvector (Postgres extension — `chunks.embedding` column, `Vector(1024)` cosine search)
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

### Migrations (requires DIRECT_DATABASE_URL — pooler URL doesn't work)
```bash
DIRECT_DATABASE_URL=... venv/bin/python -m alembic upgrade head   # apply migrations
alembic revision -m "description"                                  # create new migration
DIRECT_DATABASE_URL=... venv/bin/python -m alembic current        # check current revision
```

### Frontend
```bash
cd frontend && npm run dev             # dev server (Vite, port 5173)
cd frontend && npm run build           # production build + type check
```

## Architecture

### API routers
All routers are registered in `api/main.py`:

| Prefix | File | Notes |
|--------|------|-------|
| `/auth` | `api/auth.py` | Clerk JWT validation |
| `/documents` | `api/documents/` + `api/preview.py` | Upload, list, delete, reprocess, preview |
| `/study/query` | `api/study/query.py` | RAG single-shot + SSE streaming |
| `/study/flashcards` | `api/study/flashcards.py` | SM-2 flashcard review |
| `/study/chat` | `api/study/chat.py` | Chat sessions + messages |
| `/study/analytics` | `api/study/analytics.py` | Gap report, difficulty level |
| `/study-packs` | `api/study_packs.py` | Collaborative study packs |
| `/editor` | `api/editor_documents/` | Collaborative document editor |
| `/user` | `api/user.py` + `api/preferences.py` | Profile, preferences |
| `/integrations/google-drive` | `api/google_drive/` | OAuth PKCE flow, file listing, import, thumbnail |
| `/oauth/google/callback` | `api/google_drive/` (`oauth_router`) | Redirect URI Google calls after auth |
| `/internal` | `api/internal.py` | QStash webhook — calls same processor as background tasks |
| `/webhooks` | `api/webhooks.py` | Stripe, Clerk webhooks |
| `/support` | `api/support.py` | Support ticket creation |

### Request flow
```
Browser → Clerk JWT → FastAPI (api/main.py)
                          ├── JWTContextMiddleware (caches decoded JWT claims)
                          ├── RateLimitMiddleware (Redis zadd sliding window)
                          └── Router → Depends(get_current_user) → handler
```

`get_current_user` (`api/auth.py`) validates the Bearer JWT via Clerk's JWKS endpoint, then looks up the User row by `clerk_user_id` (string), not `user_id` (UUID). This distinction matters everywhere.

### Document processing pipeline
```
POST /documents/upload  (or Google Drive import via POST /integrations/google-drive/import)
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
  → pgvector upsert into chunks table (content capped at 1000 chars)
  → _generate_preview()              workers/preview/ dispatcher
      PDF → pdf_preview.py (image thumbnail via pypdf)
      DOCX → docx_preview.py (HTML via mammoth)
      IMAGE → image_preview.py (signed URL)
      TXT → txt_preview.py (first N lines)
      AUDIO → audio_preview.py (waveform metadata)
  → Document status → COMPLETED
```

Preview results are stored as JSON in `documents.preview_data` and served via `GET /documents/{id}/preview`. The frontend fetches these lazily as cards scroll into view.

QStash also delivers to `/internal/process-document` which calls the same `process_document_message`. Idempotency is enforced via atomic Redis SETNX in `workers/idempotency.py`.

### Google Drive integration
OAuth PKCE flow (`api/google_drive.py`):
1. `GET /integrations/google-drive/authorize` — generates `code_verifier` (stored in Redis with TTL), computes S256 `code_challenge` manually (do **not** pass `code_verifier` to `authorization_url()` — it corrupts the URL), returns auth URL
2. Google redirects to `GET /oauth/google/callback` — retrieves verifier from Redis via `getdel`, calls `flow.fetch_token(code=code, code_verifier=code_verifier)`, stores encrypted tokens in `oauth_tokens` table
3. Drive-imported documents store `drive_file_id` on the `Document` row; `GET /integrations/google-drive/files/{id}/thumbnail` fetches the Drive `thumbnailLink` on demand

OAuth tokens are encrypted at rest using Fernet (`services/encryption.py`) keyed from `settings.secret_key`.

`os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")` is set at module level to suppress scope-change errors (Google returns extra scopes: openid, profile, email).

### Study / RAG flow
```
POST /study/query
  → semantic cache check (Redis)
  → embed question → pgvector cosine similarity search (services/vector_search.py)
  → MMR reranking (Jaccard token overlap)
  → construct_prompt() → (system_prompt, user_prompt)   ← always a tuple, never a string
  → LLMService.generate_response() → Cloudflare Workers AI
  → cache store
  → return answer + source chunks + follow-up questions + flashcards
```

### Chat sessions
`POST /study/chat/sessions` → creates `ChatSession`; `POST /study/chat/sessions/{id}/messages` → calls RAG engine with conversation history, returns `ChatMessage`.

### Flashcard SRS
`services/flashcard_service.py` + `services/spaced_repetition.py`. SM-2 algorithm. New cards are due immediately (not +1 day). `Flashcard.user_id` is a UUID FK to `users.user_id`.

### Frontend routing
All routes defined in `frontend/src/App.tsx`. Authenticated routes are wrapped in `<ProtectedRoute>`:

| Path | Page |
|------|------|
| `/` | `Landing.tsx` (public marketing page) |
| `/login`, `/register` | Clerk auth pages |
| `/dashboard` | `Home.tsx` |
| `/documents` | `Documents.tsx` (Library — upload, browse, preview cards) |
| `/documents/:documentId/view` | `DocumentView.tsx` |
| `/study` | `Study.tsx` (RAG chat) |
| `/flashcards` | `Flashcards.tsx` |
| `/drive` | `GoogleDrive.tsx` |
| `/settings`, `/account`, `/history` | Settings, Account, History |

### Frontend API client
`frontend/src/lib/api.ts` — singleton `ApiClient` class. Attaches Clerk JWT via request interceptor. Response interceptor transforms all snake_case keys to camelCase, so backend `drive_file_id` arrives as `driveFileId` in TypeScript. Always add types to `frontend/src/types/index.ts` when adding new API response shapes.

## Key conventions

- **Error responses**: always `{ "detail": "..." }` (FastAPI default)
- **No print()**: use `logger = logging.getLogger(__name__)` everywhere
- **No `next(get_db())`**: always use FastAPI `Depends(get_db)` or a context manager
- **pgvector metadata**: truncate chunk content to ≤ 1000 chars before upsert into the `chunks` table
- **Async routes**: never call blocking I/O in async FastAPI handlers; Cloudflare/httpx calls in workers run in background threads (sync httpx is safe there)
- **CORS**: `allowed_origins` from `settings.allowed_origins` env var — never hardcode `["*"]` with credentials
- **Singletons**: `get_rag_engine()`, `get_llm_service()`, `get_embedding_generator()` — all cached; don't instantiate directly in handlers
- **Google Drive MIME types**: Workspace files (`application/vnd.google-apps.*`) must use `files().export_media()` not `get_media()`. Mapping is in `_GOOGLE_EXPORT_MAP` in `api/google_drive.py`.

## Testing
Tests use SQLite in-memory via an extensive conftest at `tests/conftest.py`. All third-party SDKs (Supabase, Clerk, QStash, Redis, Stripe, PostHog, etc.) are stubbed at `sys.modules` level before any app import. PostgreSQL-specific types (UUID, JSONB, ARRAY, pgvector Vector) are monkey-patched to SQLite equivalents. See ADR 0006 for the planned migration to testcontainers-postgres for integration tests.

The `client` fixture has `raise_server_exceptions=False` — test failures show as 500 responses. To debug a failing test, add `pytest -s` and look at the logged exception in the server output.

**Linter gotcha**: The pre-commit hook runs `black` and `ruff`. If you add a stdlib import (e.g. `import hashlib`) and the code using it is not yet in the same file, `ruff` will remove it as unused on the next edit. Always add the import and its usage in the same edit.

## Deployment

- **Backend**: Render (Docker via `Dockerfile`). Python 3.11 pinned via `.python-version`.
- **Frontend**: Vercel (configured in `frontend/vercel.json` + root `vercel.json`).
- **Migrations**: run manually with `DIRECT_DATABASE_URL` (pooler URL doesn't support `SET` commands Alembic uses).
- **Env vars on Render**: `ALLOWED_ORIGINS` must include the Vercel frontend URL (comma-separated). `CLERK_JWKS_URL` is required — missing it causes 503 on every authenticated endpoint. `GOOGLE_REDIRECT_URI` must be set to the production callback URL and registered in Google Cloud Console.
