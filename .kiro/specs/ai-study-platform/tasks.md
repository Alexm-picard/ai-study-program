# Implementation Tasks: AI Study Platform - New Stack Migration

## Overview
This task list migrates the AI Study Platform to a modern, fully free-tier production stack:
- **Backend**: Supabase (Postgres DB + Storage + Edge Functions as API/workers)
- **Frontend**: Vercel (React/Vite)
- **Auth**: Clerk (10K MAU free)
- **Vector DB**: Pinecone (free tier: 1 index, 100K vectors)
- **Queue**: Upstash QStash (free tier, replaces SQS)
- **Payments**: Stripe (free to integrate)
- **Email**: Resend (3K emails/month free)
- **Analytics**: PostHog (1M events/month free)
- **Error Tracking**: Sentry (5K errors/month free)
- **DNS**: Cloudflare (free)
- **LLM + Embeddings**: Cloudflare Workers AI (kept from previous stack)

## Task Breakdown

### Phase 1: Project Configuration

- [x] 1. Update Configuration and Environment
  - [x] 1.1 Update `api/config.py` to add Supabase, Clerk, Pinecone, Stripe, Resend, PostHog, and Sentry config vars
  - [x] 1.2 Update `.env.example` with all new service environment variables
  - [x] 1.3 Update `requirements.txt` with new dependencies: `supabase`, `pinecone-client`, `stripe`, `resend`, `sentry-sdk`, `clerk-backend-api`
  - [x] 1.4 Remove `render.yaml` and create `vercel.json` at root for full-stack Vercel deployment config

### Phase 2: Authentication Migration (Clerk)

- [x] 2. Replace existing auth with Clerk
  - [x] 2.1 Rewrite `api/auth.py` to validate Clerk JWT tokens using Clerk's JWKS endpoint
  - [x] 2.2 Update `api/middleware.py` to use Clerk user ID (`sub` claim) as the `userId` throughout the app
  - [x] 2.3 Update `frontend/src/contexts/AuthContext.tsx` to use `@clerk/clerk-react` SDK
  - [x] 2.4 Wrap the React app with `<ClerkProvider>` in `frontend/src/main.tsx`
  - [x] 2.5 Replace login/register pages with Clerk's `<SignIn>` and `<SignUp>` components
  - [x] 2.6 Remove old bcrypt password hashing and JWT generation code from `api/auth.py`
  - [x] 2.7 Remove `users.password_hash` column via Alembic migration (Clerk owns auth state)

### Phase 3: Database Migration (Supabase Postgres)

- [ ] 3. Migrate from Neon PostgreSQL to Supabase Postgres
  - [x] 3.1 Create Supabase project and enable the `vector` extension in the SQL editor
  - [x] 3.2 Update `DATABASE_URL` in `.env` to point to Supabase connection string (use pooler URL for edge functions)
  - [x] 3.3 Run `alembic upgrade head` against Supabase to apply all existing migrations
  - [x] 3.4 Enable Row Level Security (RLS) on `documents`, `chunks`, `study_sessions`, and `flashcards` tables
  - [x] 3.5 Write RLS policies so each table only allows access where `user_id = auth.uid()` (mapped from Clerk user ID)
  - [x] 3.6 Remove DynamoDB flashcard table usage — migrate flashcard scheduling data to the Supabase `flashcards` Postgres table

### Phase 4: File Storage Migration (Supabase Storage)

- [x] 4. Replace AWS S3 with Supabase Storage
  - [x] 4.1 Create a `documents` bucket in Supabase Storage with private access
  - [x] 4.2 Rewrite `services/aws_clients.py` → `services/storage_client.py` using the `supabase-py` SDK for upload/download/delete
  - [x] 4.3 Update `api/documents.py` to use `storage_client.py` for all file operations
  - [x] 4.4 Update S3 URI references to use Supabase Storage path format: `{userId}/{documentId}/{filename}`
  - [x] 4.5 Remove all `boto3` S3 client code and `AWS_S3_BUCKET` config references

### Phase 5: Queue Migration (Upstash QStash)

- [x] 5. Replace AWS SQS with Upstash QStash
  - [x] 5.1 Add `upstash-qstash` to `requirements.txt`
  - [x] 5.2 Rewrite the SQS publish call in `api/documents.py` to use QStash HTTP API to enqueue a document processing job
  - [x] 5.3 Create a Supabase Edge Function `process-document` that receives QStash webhook callbacks and runs the processing pipeline
  - [x] 5.4 Update `workers/document_processor.py` logic to be callable from the Edge Function handler
  - [x] 5.5 Remove all `boto3` SQS client code and `AWS_SQS_QUEUE_URL` config references

### Phase 6: Vector DB Migration (Pinecone)

- [x] 6. Replace pgvector with Pinecone
  - [x] 6.1 Create a Pinecone index named `study-platform` with dimension `1024` and metric `cosine`
  - [x] 6.2 Add `pinecone-client` to `requirements.txt` and add `PINECONE_API_KEY` + `PINECONE_INDEX_NAME` to config
  - [x] 6.3 Rewrite `services/rag_engine.py` vector search to use Pinecone `query()` with `filter={"user_id": userId}` for data isolation
  - [x] 6.4 Rewrite `workers/embeddings.py` to upsert vectors into Pinecone after generating embeddings via Cloudflare Workers AI
  - [x] 6.5 Update vector upsert to include metadata: `{user_id, document_id, chunk_id, content}` for each vector
  - [x] 6.6 Remove `pgvector` extension dependency and `embedding` column from the `chunks` Postgres table via Alembic migration
  - [x] 6.7 Remove HNSW index migration files that are no longer needed

### Phase 7: Payments Integration (Stripe)

- [x] 7. Add Stripe for subscription payments
  - [x] 7.1 Add `stripe` to `requirements.txt` and add `STRIPE_SECRET_KEY` + `STRIPE_WEBHOOK_SECRET` to config
  - [x] 7.2 Create Stripe products and prices for FREE, PREMIUM, and ENTERPRISE tiers in the Stripe dashboard
  - [x] 7.3 Create `api/billing.py` with endpoints: `POST /billing/checkout` (create Stripe Checkout session) and `POST /billing/portal` (customer portal)
  - [x] 7.4 Create `api/webhooks.py` to handle `checkout.session.completed` and `customer.subscription.deleted` Stripe webhook events
  - [x] 7.5 Update `users.subscription_tier` in Supabase Postgres when webhook events are received
  - [x] 7.6 Add `stripe_customer_id` column to the `users` table via Alembic migration

### Phase 8: Email Integration (Resend)

- [x] 8. Add Resend for transactional emails
  - [x] 8.1 Add `resend` to `requirements.txt` and add `RESEND_API_KEY` + `RESEND_FROM_EMAIL` to config
  - [x] 8.2 Create `services/email_service.py` with functions: `send_welcome_email`, `send_document_processed_email`, `send_subscription_confirmation_email`
  - [x] 8.3 Call `send_welcome_email` from the Clerk webhook handler when a new user is created (`user.created` event)
  - [x] 8.4 Call `send_document_processed_email` from `workers/document_processor.py` when processing completes or fails
  - [x] 8.5 Call `send_subscription_confirmation_email` from the Stripe webhook handler on successful subscription

### Phase 9: Analytics Integration (PostHog)

- [x] 9. Add PostHog for product analytics
  - [x] 9.1 Add `posthog` to `requirements.txt` and add `POSTHOG_API_KEY` + `POSTHOG_HOST` to config
  - [x] 9.2 Create `services/analytics.py` wrapping PostHog's Python SDK with helper functions: `track_document_uploaded`, `track_query_made`, `track_flashcard_reviewed`, `track_subscription_changed`
  - [x] 9.3 Add PostHog event calls at key user actions in `api/documents.py`, `api/study.py`, and `api/billing.py`
  - [x] 9.4 Install `posthog-js` in the frontend and initialize in `frontend/src/main.tsx` with user identification via Clerk user ID
  - [x] 9.5 Add frontend page view tracking and feature flag support

### Phase 10: Error Tracking Integration (Sentry)

- [x] 10. Add Sentry for error tracking
  - [x] 10.1 Add `sentry-sdk[fastapi]` to `requirements.txt` and add `SENTRY_DSN` to config
  - [x] 10.2 Initialize Sentry in `api/main.py` with `sentry_sdk.init()`, enabling FastAPI and SQLAlchemy integrations
  - [x] 10.3 Add Sentry user context (Clerk user ID) to all API requests via middleware
  - [x] 10.4 Install `@sentry/react` in the frontend and initialize in `frontend/src/main.tsx`
  - [x] 10.5 Wrap the React app with `Sentry.ErrorBoundary` for frontend error capture

### Phase 11: DNS Configuration (Cloudflare)

- [x] 11. Configure Cloudflare DNS
  - [x] 11.1 Add the Vercel frontend domain to Cloudflare DNS with a `CNAME` record pointing to `cname.vercel-dns.com`
  - [x] 11.2 Add the Supabase Edge Functions custom domain (if applicable) to Cloudflare DNS
  - [x] 11.3 Enable Cloudflare proxying (orange cloud) for DDoS protection and CDN caching on the frontend domain
  - [x] 11.4 Configure SSL/TLS mode to "Full (strict)" in Cloudflare dashboard

### Phase 12: Frontend Deployment (Vercel)

- [x] 12. Deploy frontend to Vercel
  - [x] 12.1 Connect the GitHub repository to Vercel and set the root directory to `frontend/`
  - [x] 12.2 Set all required environment variables in Vercel dashboard: `VITE_CLERK_PUBLISHABLE_KEY`, `VITE_API_URL`, `VITE_POSTHOG_KEY`, `VITE_SENTRY_DSN`
  - [x] 12.3 Configure Vercel preview deployments for pull requests
  - [x] 12.4 Set up custom domain in Vercel and point to Cloudflare DNS

### Phase 13: Cleanup and Removal

- [x] 13. Remove old stack dependencies
  - [x] 13.1 Remove all `boto3` / AWS SDK imports and references from the codebase
  - [x] 13.2 Remove `services/aws_clients.py` and all LocalStack-related scripts
  - [x] 13.3 Remove Neon/pgvector-specific Alembic migrations that are superseded
  - [x] 13.4 Remove `render.yaml` and Render-specific deployment config
  - [x] 13.5 Update `docker-compose.yml` to remove LocalStack service, keep only local Postgres + Redis for dev

### Phase 14: Testing and Validation

- [-] 14. Verify full stack migration
  - [ ] 14.1 Test Clerk authentication flow end-to-end (sign up, sign in, token validation)
  - [ ] 14.2 Test document upload to Supabase Storage and processing via QStash → Edge Function
  - [ ] 14.3 Test RAG query with Pinecone vector search and Cloudflare LLM response
  - [ ] 14.4 Test Stripe checkout flow and webhook subscription tier update
  - [ ] 14.5 Test Resend email delivery for welcome and document processed emails
  - [ ] 14.6 Verify PostHog events appear in the PostHog dashboard
  - [ ] 14.7 Verify Sentry captures errors from both backend and frontend
  - [ ] 14.8 Test spaced repetition flashcard flow with Supabase Postgres (no DynamoDB)
  - [ ] 14.9 Run full integration test suite and fix any failures

### Phase 15: Documentation Update

- [ ] 15. Update documentation for new stack
  - [ ] 15.1 Rewrite `README.md` with new stack overview and setup instructions
  - [ ] 15.2 Update `docs/ARCHITECTURE.md` with new architecture diagrams
  - [ ] 15.3 Create `docs/deployment/SUPABASE_SETUP.md` covering DB, Storage, Edge Functions, and RLS setup
  - [ ] 15.4 Create `docs/deployment/CLERK_SETUP.md` covering Clerk application setup and JWT config
  - [ ] 15.5 Create `docs/deployment/PINECONE_SETUP.md` covering index creation and API key setup
  - [ ] 15.6 Create `docs/deployment/STRIPE_SETUP.md` covering products, webhooks, and test mode
  - [ ] 15.7 Update `docs/MIGRATION_GUIDE.md` to document migration from previous stack to this one

## Task Dependencies

```
1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9 → 10 → 11 → 12 → 13 → 14 → 15
```

- Phase 1 (config) must complete before all other phases
- Phase 2 (Clerk auth) must complete before Phase 3+ (user ID is needed everywhere)
- Phase 3 (Supabase DB) must complete before Phase 4, 5, 6 (storage/queue/vector all depend on DB)
- Phase 6 (Pinecone) must complete before Phase 14 (RAG tests depend on vector search)
- Phase 7 (Stripe) must complete before Phase 8 (email confirmation depends on Stripe webhooks)
- Phase 13 (cleanup) should run after Phases 3-6 are validated
- Phase 14 (testing) must complete before Phase 15 (docs)

## Free Tier Limits Reference

| Service | Free Tier |
|---------|-----------|
| Supabase | 500MB DB, 1GB storage, 500K Edge Function invocations/month |
| Clerk | 10,000 MAU |
| Pinecone | 1 index, 100K vectors, 1M reads/month |
| Upstash QStash | 500 messages/day |
| Stripe | Free to integrate; 2.9% + 30¢ per transaction |
| Resend | 3,000 emails/month |
| PostHog | 1M events/month |
| Sentry | 5,000 errors/month |
| Cloudflare DNS | Free |
| Vercel | Unlimited personal deployments |
| Cloudflare Workers AI | 10,000 requests/day |

## Success Criteria

- [ ] All services running on free tier infrastructure
- [ ] No AWS/Render/Neon dependencies remaining
- [ ] Clerk authentication working end-to-end
- [ ] Pinecone vector search returning relevant results
- [ ] Stripe checkout and webhook flow working in test mode
- [ ] Resend emails delivered successfully
- [ ] PostHog events visible in dashboard
- [ ] Sentry capturing errors from backend and frontend
- [ ] All integration tests passing
- [ ] Zero cost for demo/development usage

## Notes

- Do NOT change any business logic during migration
- Keep all existing API contracts intact
- Stripe should be configured in test mode initially
- Clerk user IDs replace the old `userId` UUID — ensure consistent mapping throughout
- Pinecone namespace per user is an alternative to metadata filtering if isolation issues arise
