# Deployment Guide: study.alexpicard.info

This guide covers everything needed to get the app live at `study.alexpicard.info` (frontend) and `api.alexpicard.info` (backend), then complete the webhook setup that was skipped during initial service configuration.

## Architecture

```
study.alexpicard.info  →  Vercel  (React frontend)
api.alexpicard.info    →  Render  (FastAPI backend)
```

Both subdomains are managed via Cloudflare DNS on your existing `alexpicard.info` domain.

---

## Phase 1: Deploy Backend to Render

### 1.1 Create a Render account

1. Go to [render.com](https://render.com) and sign up with GitHub
2. Authorize Render to access your repository

### 1.2 Create a new Web Service

1. Click **New +** → **Web Service**
2. Connect your GitHub repo (`ai-study-platform`)
3. Configure:

   | Setting | Value |
   |---------|-------|
   | Name | `ai-study-platform-api` |
   | Region | Oregon (US West) |
   | Branch | `main` |
   | Runtime | Python 3 |
   | Build Command | `pip install -r requirements.txt` |
   | Start Command | `uvicorn api.main:app --host 0.0.0.0 --port $PORT` |
   | Plan | Free |

4. Click **Create Web Service**

### 1.3 Add environment variables in Render

Go to your service → **Environment** → **Add Environment Variable** and add every key from your `.env` file. The critical ones:

```
DATABASE_URL
SUPABASE_URL
SUPABASE_ANON_KEY
SUPABASE_SERVICE_ROLE_KEY
SUPABASE_STORAGE_BUCKET
CLERK_SECRET_KEY
CLERK_PUBLISHABLE_KEY
CLERK_JWKS_URL
CLERK_WEBHOOK_SECRET
PINECONE_API_KEY
PINECONE_INDEX_NAME
PINECONE_ENVIRONMENT
QSTASH_TOKEN
QSTASH_CURRENT_SIGNING_KEY
QSTASH_NEXT_SIGNING_KEY
QSTASH_URL
REDIS_URL
STRIPE_SECRET_KEY
STRIPE_PUBLISHABLE_KEY
STRIPE_WEBHOOK_SECRET
STRIPE_PRICE_ID_PREMIUM
STRIPE_PRICE_ID_ENTERPRISE
RESEND_API_KEY
RESEND_FROM_EMAIL
POSTHOG_API_KEY
POSTHOG_HOST
SENTRY_DSN
CLOUDFLARE_ACCOUNT_ID
CLOUDFLARE_API_TOKEN
CLOUDFLARE_WORKERS_AI_ENDPOINT
ENVIRONMENT=production
SECRET_KEY
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
REFRESH_TOKEN_EXPIRE_DAYS=30
FREE_TIER_STORAGE_LIMIT=104857600
PREMIUM_TIER_STORAGE_LIMIT=10737418240
RATE_LIMIT_PER_MINUTE=100
UPLOAD_RATE_LIMIT_PER_HOUR=10
```

5. Click **Save Changes** — Render will deploy automatically

### 1.4 Note your Render URL

After deployment, Render gives you a URL like:
```
https://ai-study-platform-api.onrender.com
```

Keep this — you'll need it for DNS and webhooks.

### 1.5 Add custom domain in Render

1. Go to your service → **Settings** → **Custom Domains**
2. Click **Add Custom Domain**
3. Enter: `api.alexpicard.info`
4. Render will show you a CNAME target — copy it (looks like `ai-study-platform-api.onrender.com`)

---

## Phase 2: Deploy Frontend to Vercel

### 2.1 Create a Vercel account

1. Go to [vercel.com](https://vercel.com) and sign up with GitHub

### 2.2 Import your project

1. Click **Add New → Project**
2. Import your GitHub repo
3. Configure:

   | Setting | Value |
   |---------|-------|
   | Framework Preset | Vite |
   | Root Directory | `./` |
   | Build Command | `cd frontend && npm install && npm run build` |
   | Output Directory | `frontend/dist` |

4. Click **Deploy** (it will fail — that's fine, env vars aren't set yet)

### 2.3 Add environment variables in Vercel

Go to **Project → Settings → Environment Variables** and add:

```
VITE_CLERK_PUBLISHABLE_KEY   = pk_test_d2lzZS1yZWRmaXNoLTU2LmNsZXJrLmFjY291bnRzLmRldiQ
VITE_API_URL                 = https://api.alexpicard.info
VITE_POSTHOG_KEY             = phc_...
VITE_POSTHOG_HOST            = https://app.posthog.com
VITE_SENTRY_DSN              = https://...
```

Set all of these for **Production** and **Preview** environments.

### 2.4 Redeploy

Go to **Deployments** → click the latest → **Redeploy**.

### 2.5 Add custom domain in Vercel

1. Go to **Project → Settings → Domains**
2. Click **Add**
3. Enter: `study.alexpicard.info`
4. Vercel will show you a CNAME target: `cname.vercel-dns.com`

---

## Phase 3: Configure Cloudflare DNS

Your domain `alexpicard.info` must be managed by Cloudflare. If it isn't already, add it at [dash.cloudflare.com](https://dash.cloudflare.com) and update your registrar's nameservers.

### 3.1 Add DNS records

Go to **Cloudflare Dashboard → alexpicard.info → DNS → Records → Add record**

Add these two records:

**Frontend (Vercel):**

| Field | Value |
|-------|-------|
| Type | CNAME |
| Name | `study` |
| Target | `cname.vercel-dns.com` |
| Proxy status | Proxied (orange cloud ON) |
| TTL | Auto |

**Backend (Render):**

| Field | Value |
|-------|-------|
| Type | CNAME |
| Name | `api` |
| Target | `ai-study-platform-api.onrender.com` *(use your actual Render URL)* |
| Proxy status | DNS only (orange cloud OFF) |
| TTL | Auto |

> The backend must be **DNS only** (grey cloud). Render handles its own SSL and Cloudflare proxying can interfere with it.

### 3.2 Configure SSL/TLS

1. Go to **SSL/TLS → Overview**
2. Set mode to **Full (strict)**
3. Go to **SSL/TLS → Edge Certificates** and enable:
   - **Always Use HTTPS**
   - **Automatic HTTPS Rewrites**

### 3.3 Wait for propagation

DNS changes typically take 5–30 minutes. You can check with:

```bash
nslookup study.alexpicard.info
nslookup api.alexpicard.info
```

---

## Phase 4: Verify Domains

Once DNS propagates, verify both endpoints:

```bash
# Backend health check
curl https://api.alexpicard.info/health

# Frontend (should return HTML)
curl -I https://study.alexpicard.info
```

The backend should return:
```json
{"status": "healthy", "timestamp": "...", "version": "1.0.0"}
```

---

## Phase 5: Complete Webhook Setup

Now that you have URLs, go back and finish the webhook configuration that was skipped.

### 5.1 Stripe webhook (section 6.4)

1. Go to [Stripe Dashboard → Developers → Webhooks](https://dashboard.stripe.com/webhooks)
2. Click **Add endpoint**
3. Set URL: `https://api.alexpicard.info/webhooks/stripe`
4. Subscribe to events:
   - `checkout.session.completed`
   - `customer.subscription.deleted`
5. Click **Add endpoint**
6. Copy the **Signing secret** (`whsec_...`)
7. Update `.env` and Render environment variables:
   ```
   STRIPE_WEBHOOK_SECRET=whsec_...
   ```

### 5.2 Clerk webhook (section 2.4)

1. Go to [Clerk Dashboard → Webhooks](https://dashboard.clerk.com)
2. Click **Add endpoint**
3. Set URL: `https://api.alexpicard.info/webhooks/clerk`
4. Subscribe to: `user.created`
5. The signing secret is already in your `.env` as `CLERK_WEBHOOK_SECRET` — verify it matches

### 5.3 Update CORS in the backend

Open `api/main.py` and make sure `study.alexpicard.info` is in the allowed origins:

```python
allow_origins=[
    "https://study.alexpicard.info",
    "https://ai-study-platform.vercel.app",  # Vercel default domain
    "http://localhost:5173",                  # Local dev
]
```

Commit and push — Render will redeploy automatically.

### 5.4 Update Clerk allowed redirect URLs

1. Go to Clerk Dashboard → **Configure → Restrictions → Allowed redirect URLs**
2. Add:
   - `https://study.alexpicard.info`
   - `https://study.alexpicard.info/*`

---

## Phase 6: Update .env with Final URLs

Add these to your `.env` (and to Render/Vercel env vars):

```env
# These were placeholders — now fill them in
GOOGLE_REDIRECT_URI=https://api.alexpicard.info/oauth/google/callback
STRIPE_WEBHOOK_SECRET=whsec_...   # from Phase 5.1
```

And in Vercel:
```
VITE_API_URL=https://api.alexpicard.info
```

---

## Final Checklist

- [ ] Backend live at `https://api.alexpicard.info/health`
- [ ] Frontend live at `https://study.alexpicard.info`
- [ ] Stripe webhook pointing to `https://api.alexpicard.info/webhooks/stripe`
- [ ] Clerk webhook pointing to `https://api.alexpicard.info/webhooks/clerk`
- [ ] Clerk allowed redirect URLs include `https://study.alexpicard.info`
- [ ] CORS in `api/main.py` includes `https://study.alexpicard.info`
- [ ] `VITE_API_URL=https://api.alexpicard.info` set in Vercel
- [ ] All `.env` placeholders replaced in Render environment variables
