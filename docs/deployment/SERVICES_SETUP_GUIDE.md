# Services Setup Guide

Complete step-by-step instructions for setting up every external service required by the AI Study Platform. Follow these in order — some services depend on others being configured first.

---

## Prerequisites

- A `.env` file copied from `.env.example` at the project root
- Python 3.11+ with dependencies installed (`pip install -r requirements.txt`)
- Node.js 18+ for the frontend

---

## 1. Supabase (Database + Storage)

**Free tier:** 500MB DB, 1GB storage, 500K Edge Function invocations/month

### 1.1 Create a project

1. Go to [supabase.com](https://supabase.com) and sign up / log in
2. Click **New project**
3. Choose an organization, set a project name (e.g. `ai-study-platform`), set a strong database password, and pick a region close to you
4. Wait ~2 minutes for provisioning

### 1.2 Get your API keys

1. In your project dashboard go to **Settings → API**
2. Copy the following into `.env`:

```env
SUPABASE_URL=https://<project-ref>.supabase.co
SUPABASE_ANON_KEY=<anon/public key>
SUPABASE_SERVICE_ROLE_KEY=<service_role key>
```

### 1.3 Get your database connection strings

1. Go to **Settings → Database → Connection string**
2. Copy the **URI** tab value — this is your `DIRECT_DATABASE_URL` (used by Alembic)
3. Go to **Settings → Database → Connection pooling**
4. Copy the **URI** with mode `Transaction` — this is your `DATABASE_URL`

```env
DATABASE_URL=postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:6543/postgres
DIRECT_DATABASE_URL=postgresql://postgres.<ref>:<password>@db.<ref>.supabase.co:5432/postgres
```

### 1.4 Enable the vector extension

1. Go to **SQL Editor** in your project
2. Run:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

### 1.5 Run database migrations

```bash
alembic upgrade head
```

### 1.6 Enable Row Level Security

In the SQL Editor, run:

```sql
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE study_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE flashcards ENABLE ROW LEVEL SECURITY;

-- Service role bypasses RLS (used by your FastAPI backend with SUPABASE_SERVICE_ROLE_KEY)
-- RLS blocks direct public/anon access; user isolation is enforced at the API layer via Clerk JWT validation
CREATE POLICY "service_role_documents" ON documents FOR ALL TO service_role USING (true);
CREATE POLICY "service_role_chunks" ON chunks FOR ALL TO service_role USING (true);
CREATE POLICY "service_role_sessions" ON study_sessions FOR ALL TO service_role USING (true);
CREATE POLICY "service_role_flashcards" ON flashcards FOR ALL TO service_role USING (true);
```

### 1.7 Create the storage bucket

Run the setup script:

```bash
python scripts/setup_supabase_storage.py
```

Or manually in the Supabase dashboard: go to **Storage → New bucket**, name it `documents`, set it to **Private**.

Set in `.env`:

```env
SUPABASE_STORAGE_BUCKET=documents
```

---

## 2. Clerk (Authentication)

**Free tier:** 10,000 MAU

### 2.1 Create an application

1. Go to [clerk.com](https://clerk.com) and sign up / log in
2. Click **Create application**
3. Name it (e.g. `AI Study Platform`), choose **Email** and **Google** as sign-in options
4. Click **Create application**

### 2.2 Get your API keys

1. Go to **API Keys** in the left sidebar
2. Copy into `.env`:

```env
CLERK_PUBLISHABLE_KEY=pk_test_...
CLERK_SECRET_KEY=sk_test_...
```

### 2.3 Get the JWKS URL

1. Go to **JWT Templates** or check your Clerk dashboard URL
2. Your JWKS URL follows this pattern:

```env
CLERK_JWKS_URL=https://<your-app>.clerk.accounts.dev/.well-known/jwks.json
```

You can find your exact frontend API URL under **Settings → Domains**.

### 2.4 Set up a webhook (for welcome emails)

1. Go to **Webhooks → Add endpoint**
2. Set the URL to your backend: `https://your-api-domain.com/webhooks/clerk`
3. Subscribe to the `user.created` event
4. Copy the **Signing Secret** into `.env`:

```env
CLERK_WEBHOOK_SECRET=whsec_...
```

### 2.5 Frontend environment variable

```env
VITE_CLERK_PUBLISHABLE_KEY=pk_test_...
```

---

## 3. Pinecone (Vector Database)

**Free tier:** 1 index, 100K vectors, 1M reads/month

### 3.1 Create an account and index

1. Go to [pinecone.io](https://www.pinecone.io) and sign up
2. Click **Create index**
3. Set:
   - Name: `study-platform`
   - Dimensions: `1024` (matches Cloudflare Workers AI embedding output)
   - Metric: `cosine`
   - Cloud: AWS, Region: `us-east-1`
4. Click **Create index**

### 3.2 Get your API key

1. Go to **API Keys** in the left sidebar
2. Copy into `.env`:

```env
PINECONE_API_KEY=...
PINECONE_INDEX_NAME=study-platform
PINECONE_ENVIRONMENT=us-east-1-aws
```

---

## 4. Upstash (QStash Queue + Redis Cache)

**Free tier:** QStash 500 messages/day, Redis 10K commands/day

### 4.1 Create a QStash token

1. Go to [console.upstash.com](https://console.upstash.com) and sign up / log in
2. Click **QStash** in the sidebar
3. Copy the token and signing keys into `.env`:

```env
QSTASH_TOKEN=...
QSTASH_CURRENT_SIGNING_KEY=...
QSTASH_NEXT_SIGNING_KEY=...
QSTASH_URL=https://qstash.upstash.io/v2/publish/
```

### 4.2 Create a Redis database

1. Click **Redis** in the sidebar → **Create database**
2. Name it (e.g. `study-platform-cache`), pick a region, keep **TLS** enabled
3. Copy the **Redis URL** (starts with `rediss://`) into `.env`:

```env
REDIS_URL=rediss://default:<password>@<endpoint>.upstash.io:6379
```

---

## 5. Cloudflare Workers AI (LLM + Embeddings)

**Free tier:** 10,000 requests/day

### 5.1 Get your account ID

1. Go to [dash.cloudflare.com](https://dash.cloudflare.com) and log in
2. Your **Account ID** is shown in the right sidebar on the main dashboard

### 5.2 Create an API token

1. Go to **My Profile → API Tokens → Create Token**
2. Use the **Edit Cloudflare Workers** template, or create a custom token with:
   - Permission: **Account → Workers AI → Edit**
3. Copy into `.env`:

```env
CLOUDFLARE_ACCOUNT_ID=...
CLOUDFLARE_API_TOKEN=...
CLOUDFLARE_WORKERS_AI_ENDPOINT=https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run
```

---

## 6. Stripe (Payments)

**Free to integrate** — 2.9% + 30¢ per transaction only when processing real payments

### 6.1 Create an account

1. Go to [stripe.com](https://stripe.com) and sign up
2. Stay in **Test mode** (toggle in the top-right)

### 6.2 Get API keys

1. Go to **Developers → API keys**
2. Copy into `.env`:

```env
STRIPE_SECRET_KEY=sk_test_...
STRIPE_PUBLISHABLE_KEY=pk_test_...
```

### 6.3 Create products and prices

1. Go to **Product catalog → Add product**
2. Create two products:
   - **Premium** — set a recurring monthly price (e.g. $9.99/month)
   - **Enterprise** — set a recurring monthly price (e.g. $49.99/month)
3. Copy each price ID into `.env`:

```env
STRIPE_PRICE_ID_PREMIUM=price_...
STRIPE_PRICE_ID_ENTERPRISE=price_...
```

### 6.4 Set up a webhook //TODO

1. Go to **Developers → Webhooks → Add endpoint**
2. Set URL to: `https://your-api-domain.com/webhooks/stripe`
3. Subscribe to:
   - `checkout.session.completed`
   - `customer.subscription.deleted`
4. Copy the **Signing secret** into `.env`:

```env
STRIPE_WEBHOOK_SECRET=whsec_...
```

For local testing use the Stripe CLI:

```bash
stripe listen --forward-to localhost:8000/webhooks/stripe
```

---

## 7. Resend (Transactional Email)

**Free tier:** 3,000 emails/month

### 7.1 Create an account

1. Go to [resend.com](https://resend.com) and sign up

### 7.2 Add and verify a domain (or use the sandbox)

- For testing you can send from `onboarding@resend.dev` without domain verification
- For production: go to **Domains → Add domain** and add your DNS records in Cloudflare

### 7.3 Get your API key

1. Go to **API Keys → Create API Key**
2. Copy into `.env`:

```env
RESEND_API_KEY=re_...
RESEND_FROM_EMAIL=noreply@yourdomain.com
```

For testing without a domain use:

```env
RESEND_FROM_EMAIL=onboarding@resend.dev
```

---

## 8. PostHog (Analytics)

**Free tier:** 1M events/month

### 8.1 Create an account

1. Go to [posthog.com](https://posthog.com) and sign up
2. Choose **PostHog Cloud (US)** or **EU** depending on your users

### 8.2 Get your project API key

1. Go to **Settings → Project → Project API key**
2. Copy into `.env`:

```env
POSTHOG_API_KEY=phc_...
POSTHOG_HOST=https://app.posthog.com

VITE_POSTHOG_KEY=phc_...
VITE_POSTHOG_HOST=https://app.posthog.com
```

---

## 9. Sentry (Error Tracking)

**Free tier:** 5,000 errors/month

### 9.1 Create an account and project

1. Go to [sentry.io](https://sentry.io) and sign up
2. Click **Create Project**
3. Select **FastAPI** for the backend project, complete setup
4. Create a second project and select **React** for the frontend

### 9.2 Get your DSN

1. Go to **Settings → Projects → [your project] → Client Keys (DSN)**
2. Copy the DSN for the backend into `.env`:

```env
SENTRY_DSN=https://<key>@o<org>.ingest.sentry.io/<project>
```

For the frontend, add to your Vercel environment variables:

```env
VITE_SENTRY_DSN=https://<key>@o<org>.ingest.sentry.io/<project-frontend>
```

---

## 10. Vercel (Frontend Deployment)//TODO

**Free tier:** Unlimited personal deployments

### 10.1 Connect your repo.

1. Go to [vercel.com](https://vercel.com) and sign up / log in
2. Click **Add New → Project**
3. Import your GitHub repository
4. Set **Root Directory** to `frontend/`
5. Framework preset will auto-detect as **Vite**

### 10.2 Set environment variables

In the Vercel project settings under **Environment Variables**, add:

```
VITE_CLERK_PUBLISHABLE_KEY
VITE_API_URL              (your backend URL)
VITE_POSTHOG_KEY
VITE_POSTHOG_HOST
VITE_SENTRY_DSN
```

### 10.3 Deploy

Click **Deploy**. Vercel will build and deploy automatically on every push to `main`.

---

## 11. Cloudflare DNS (Optional but recommended) //TODO

**Free tier:** DNS is always free

### 11.1 Add your domain

1. Go to [dash.cloudflare.com](https://dash.cloudflare.com) → **Add a site**
2. Enter your domain and select the **Free** plan
3. Update your domain registrar's nameservers to the ones Cloudflare provides

### 11.2 Point frontend to Vercel

Add a CNAME record:

| Type  | Name | Content                | Proxy |
|-------|------|------------------------|-------|
| CNAME | @    | cname.vercel-dns.com   | On    |

### 11.3 SSL settings

Go to **SSL/TLS → Overview** and set mode to **Full (strict)**.

---

## 12. Google OAuth (Drive Integration — optional)

Only needed if you want the Google Drive import feature.

### 12.1 Create a project

1. Go to [console.cloud.google.com](https://console.cloud.google.com)
2. Create a new project
3. Go to **APIs & Services → Enable APIs** and enable **Google Drive API**

### 12.2 Create OAuth credentials

1. Go to **APIs & Services → Credentials → Create Credentials → OAuth client ID**
2. Application type: **Web application**
3. Add authorized redirect URI: `http://localhost:8000/oauth/google/callback`
4. Copy into `.env`:

```env
GOOGLE_CLIENT_ID=...
GOOGLE_CLIENT_SECRET=...
GOOGLE_REDIRECT_URI=http://localhost:8000/oauth/google/callback
```

---

## Final .env Checklist

Once all services are set up, verify every variable is filled in:

```bash
grep -E "^[A-Z_]+=your-|^[A-Z_]+=<|^[A-Z_]+=change-" .env
```

Any lines returned still have placeholder values that need to be replaced.

Then run the migration verification script:

```bash
python scripts/verify_migration.py
```

And run the integration tests:

```bash
pytest tests/integration/ -v
```
