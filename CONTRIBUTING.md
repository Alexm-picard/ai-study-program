# Contributing to StudyForesight

## 1. Prerequisites

Before you start, make sure the following tools are installed and available on your `PATH`:

| Tool | Version | Notes |
|------|---------|-------|
| Python | 3.11 | Pinned via `.python-version`; use `pyenv` or `asdf` |
| Node.js | 20+ | LTS recommended; use `nvm` or `fnm` |
| PostgreSQL | 15+ | Must have the `pgvector` extension installed |
| Redis | 7+ | Local instance or Upstash dev URL |
| uv | latest | Optional but recommended for fast venv creation |

You also need access to the following services for a fully functional local setup (free tiers work):

- Clerk (auth)
- Supabase (storage)
- Cloudflare Workers AI (LLM and embeddings)
- Upstash Redis

Copy `.env.example` to `.env` and fill in the required values before running any backend command.

## 2. Setup

### Quick path (recommended)

```bash
make dev
```

`make dev` will:

1. Copy `.env.example` to `.env` if `.env` does not yet exist.
2. Install Python dependencies from `requirements.txt` (or `requirements.lock` if present).
3. Run `npm install` inside `frontend/`.
4. Start `uvicorn api.main:app --reload --port 8000` and `npm run dev` concurrently.
5. Exit both processes cleanly on Ctrl-C.

### Manual fallback

```bash
# Backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
pip install -r requirements-dev.txt
uvicorn api.main:app --reload --port 8000

# Frontend (separate terminal)
cd frontend
npm install
npm run dev
```

### Database migrations

Migrations require the `DIRECT_DATABASE_URL` variable (the pooler URL does not support the `SET` commands Alembic uses):

```bash
DIRECT_DATABASE_URL=... python -m alembic upgrade head
```

### Seed data

Populate the database with one test user, five documents, and twenty flashcards:

```bash
make seed
# or directly:
python scripts/seed_dev_data.py
```

The seed script is idempotent — running it multiple times will not create duplicate records.

## 3. Branch strategy

| Branch prefix | Purpose |
|---------------|---------|
| `main` | Default and production branch; protected |
| `feat/` | New features, e.g. `feat/google-drive-import` |
| `fix/` | Bug fixes, e.g. `fix/jwt-clock-skew` |
| `chore/` | Maintenance, dependency updates, CI tweaks |

Branch from `main` unless a PR target branch is specified in the issue.

## 4. Commit style

- Use the **imperative mood** in the subject line: "Add rate-limit middleware" not "Added rate-limit middleware".
- Keep the subject line under 72 characters.
- Reference the GitHub issue number when applicable: `Fix flashcard SRS interval (#123)`.
- Separate subject from body with a blank line when a body is needed.

Examples:

```
Add SBOM generation step to CI security scan

Closes #88.
```

```
Fix OAuth token encryption key derivation
```

## 5. Test tiers

Tests are split into markers so you can run only the subset you need.

| Marker | Command | Database | Speed |
|--------|---------|----------|-------|
| `unit` | `pytest -m unit` | SQLite in-memory | Fast (< 30 s) |
| `integration` | `pytest -m integration` | testcontainers Postgres + pgvector | Slower (requires Docker) |

Run the full suite before opening a PR:

```bash
pytest -x -q
```

The `conftest.py` stubs all third-party SDKs (Supabase, Clerk, QStash, Redis, Stripe, PostHog) at `sys.modules` level, so no live credentials are needed for unit tests.

## 6. Linting and formatting

```bash
make lint      # ruff check + black --check (read-only)
make format    # black + ruff --fix (writes changes)
```

The pre-commit hook runs `black` and `ruff` automatically on staged files. Install the hooks once:

```bash
make pre-commit
```

Important: if you add a stdlib import and `ruff` has not yet seen a usage of it in the same file, it will remove the import on the next edit. Always add the import and its first usage in the same edit.

## 7. Adding migrations

Never squash, delete, or modify existing migration files. Every file in `alembic/versions/` represents a point in the applied history and deleting one will break upgrade paths for existing databases. The CI guardrail job `guard-migrations` will fail any PR that removes a migration file.

Workflow for a new schema change:

```bash
# 1. Create a new revision
alembic revision -m "add_foo_column_to_documents"

# 2. Edit the generated file in alembic/versions/ — fill in upgrade() and downgrade()

# 3. Apply locally
DIRECT_DATABASE_URL=... python -m alembic upgrade head

# 4. Verify
DIRECT_DATABASE_URL=... python -m alembic current
```

Always provide a working `downgrade()` function so the rollback procedure works.

## 8. Submitting pull requests

1. Ensure all tests pass: `pytest -x -q`.
2. Ensure linting is clean: `make lint`.
3. Push your branch and open a PR against `main`.
4. The PR must pass the full CI pipeline, including:
   - `test-backend` and `test-frontend` jobs
   - `security-scan` (Trivy + SBOM)
   - `guard-migrations` (for PRs that touch `alembic/versions/`)
5. Request a review from at least one team member before merging.
6. Do not merge your own PR without a review unless the change is trivial (e.g. a typo fix in documentation).
7. Prefer squash-merge to keep the `main` history linear, unless the branch history is meaningful.
