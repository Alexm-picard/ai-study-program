# Rollback Runbook

## Overview

This runbook covers rollback procedures for the StudyForesight backend (Render) and frontend (Vercel). Most rollbacks are non-destructive because:
- The backend is stateless (all state lives in Postgres + Redis)
- Database migrations are forward-only (no data is deleted without a soft-delete first)
- Render preserves the previous deploy image

---

## Backend Rollback (Render)

### Step 1 — Identify the bad deploy

```bash
# Using the Render API (replace RENDER_API_KEY and SERVICE_ID)
curl -s -H "Authorization: Bearer $RENDER_API_KEY" \
  "https://api.render.com/v1/services/$SERVICE_ID/deploys?limit=5" \
  | jq '.[] | {id, status, createdAt, commit: .commit.id}'
```

Look for the last deploy with `"status": "live"` before the broken one. Note its `id`.

### Step 2 — Roll back to previous image

```bash
# Trigger rollback to a specific deploy ID
curl -s -X POST \
  -H "Authorization: Bearer $RENDER_API_KEY" \
  -H "Content-Type: application/json" \
  "https://api.render.com/v1/services/$SERVICE_ID/deploys" \
  -d "{\"deployId\": \"$PREVIOUS_DEPLOY_ID\"}"
```

Or via Render Dashboard: **Service → Deploys → [previous deploy] → Rollback to this deploy**.

### Step 3 — Verify health

```bash
curl -f https://api.studyforesight.com/health
curl -f https://api.studyforesight.com/ready
```

Both must return 200 within 60 seconds of rollback completing.

---

## Frontend Rollback (Vercel)

### Option A — Vercel CLI (fastest)

```bash
npm i -g vercel
vercel rollback [deployment-url]
# or rollback to the previous production deployment:
vercel rollback --scope studyforesight
```

### Option B — Vercel Dashboard

1. Go to **Project → Deployments**
2. Find the last known-good deployment
3. Click **⋯ → Promote to Production**

### Verify

```bash
curl -I https://studyforesight.com | grep "x-vercel-deployment-url"
```

---

## Database Migration Rollback

Migrations are forward-only by design (backward migrations exist only for the migration reversibility CI check). **Do not run `alembic downgrade`** in production without approval from the team lead.

If a migration introduced a schema bug:

1. **Soft-drop approach (preferred)**: Write a new migration that fixes the issue (renames column, drops invalid constraint, backfills data). Deploy this as a hotfix.

2. **Hard downgrade (emergency only)**:
   ```bash
   DIRECT_DATABASE_URL=$PROD_DIRECT_DB_URL python -m alembic downgrade -1
   ```
   This requires a direct (non-pooler) DB connection. Coordinate with on-call before running.

3. **Point-in-time recovery**: Supabase supports PITR (point-in-time recovery) within the retention window. Use the Supabase dashboard → Database → Backups.

---

## Redis State Rollback

Redis holds: rate-limit windows, semantic cache, OAuth PKCE state, idempotency keys.

- **Rate-limit windows** expire naturally (max 3600 seconds). No action needed.
- **Semantic cache**: flush all if a bad cache entry is causing incorrect responses:
  ```bash
  redis-cli -u $UPSTASH_REDIS_URL FLUSHDB
  ```
  This only affects cache (performance degrades temporarily, no data loss).
- **OAuth tokens** are stored in Postgres (encrypted), not Redis. Redis only holds the PKCE verifier (TTL 300s). No action needed.

---

## Runbook Decision Tree

```
Is the API returning 5xx?
  ├── Yes → Check /health and /ready
  │         ├── /health 200, /ready 503 (DB down) → Supabase incident? Wait or restore from PITR
  │         └── /health 5xx → Roll back backend (Step 1-3 above)
  └── No → Is the frontend broken?
            └── Yes → Roll back frontend (Vercel)
```

---

## Post-Rollback Checklist

- [ ] `/health` returns 200
- [ ] `/ready` returns `{"status": "ready"}` or `{"status": "degraded"}` (not `unavailable`)
- [ ] A sample authenticated request (`GET /auth/me`) returns 200
- [ ] Document upload smoke test passes
- [ ] Write incident report in `docs/incidents/YYYY-MM-DD-<title>.md`
- [ ] Open a GitHub issue for the root cause before re-deploying the broken version
