# Vercel Frontend Deployment Guide

## Overview

This guide covers deploying the AI Study Platform frontend (React + Vite) to Vercel. The frontend uses:

- **Clerk** for authentication (`@clerk/clerk-react`)
- **PostHog** for product analytics (`posthog-js`)
- **Sentry** for error tracking (`@sentry/react`)
- **Supabase Edge Functions** as the backend API

## Prerequisites

- GitHub repository with the project code
- Vercel account at [vercel.com](https://vercel.com) (free Hobby plan is sufficient)
- Clerk application created (see `CLERK_SETUP.md`)
- Backend deployed to Supabase Edge Functions (see `SUPABASE_SETUP.md`)
- PostHog project created (optional, see [posthog.com](https://posthog.com))
- Sentry project created (optional, see [sentry.io](https://sentry.io))

---

## Step 1: Connect GitHub Repository to Vercel

1. Go to [vercel.com/new](https://vercel.com/new) and click **Import Git Repository**
2. Authorize Vercel to access your GitHub account if prompted
3. Select the `ai-study-platform` repository
4. In the **Configure Project** screen, set:

   | Setting | Value |
   |---------|-------|
   | Framework Preset | **Vite** |
   | Root Directory | `./` (leave as root — `vercel.json` handles the build) |
   | Build Command | `cd frontend && npm install && npm run build` |
   | Output Directory | `frontend/dist` |
   | Install Command | `cd frontend && npm install` |

   > The `vercel.json` at the repository root already configures these values. Vercel will pick them up automatically.

5. Click **Deploy** — the first deployment will fail because environment variables are not yet set. That is expected; proceed to Step 2.

---

## Step 2: Set Environment Variables

Go to **Project → Settings → Environment Variables** and add the following variables.

### Required Variables

| Variable | Environment | Description |
|----------|-------------|-------------|
| `VITE_CLERK_PUBLISHABLE_KEY` | Production, Preview | Clerk publishable key (`pk_live_...` for production, `pk_test_...` for preview) |
| `VITE_API_URL` | Production, Preview | Backend base URL (Supabase Edge Functions or custom domain) |

### Optional Variables (analytics & error tracking)

| Variable | Environment | Description |
|----------|-------------|-------------|
| `VITE_POSTHOG_KEY` | Production, Preview | PostHog project API key (`phc_...`) |
| `VITE_POSTHOG_HOST` | Production, Preview | PostHog host (default: `https://app.posthog.com`) |
| `VITE_SENTRY_DSN` | Production, Preview | Sentry DSN for error reporting |

### How to Add Variables

1. In the Vercel dashboard, go to your project → **Settings** → **Environment Variables**
2. For each variable:
   - Enter the **Key** (e.g., `VITE_CLERK_PUBLISHABLE_KEY`)
   - Enter the **Value**
   - Select the environments: **Production**, **Preview**, and/or **Development**
   - Click **Save**
3. After adding all variables, go to **Deployments** and click **Redeploy** on the latest deployment

### Environment-Specific Values

Use different Clerk keys per environment to keep production and preview isolated:

| Environment | Clerk Key | Notes |
|-------------|-----------|-------|
| Production | `pk_live_...` | Live Clerk application |
| Preview | `pk_test_...` | Test Clerk application |

For `VITE_API_URL`:

| Environment | Value |
|-------------|-------|
| Production | `https://api.yourdomain.com` or `https://<ref>.supabase.co/functions/v1` |
| Preview | `https://<ref>.supabase.co/functions/v1` (staging Supabase project) |

> See `frontend/.env.example` for a full list of frontend environment variables with descriptions.

---

## Step 3: Verify the Deployment

After redeploying with environment variables set:

1. Go to **Deployments** → click the latest deployment URL (e.g., `https://ai-study-platform.vercel.app`)
2. Verify the app loads without console errors
3. Test the Clerk sign-in flow:
   - Click **Sign In** — Clerk's hosted UI should appear
   - Sign in with a test account
   - Verify the authenticated state is reflected in the UI
4. Check the browser console for any missing environment variable warnings

---

## Step 4: Configure Preview Deployments for Pull Requests

Vercel automatically creates preview deployments for every pull request. The `vercel.json` includes GitHub integration settings that enable this:

```json
"github": {
  "enabled": true,
  "autoAlias": true,
  "silent": false,
  "autoJobCancelation": true
}
```

### What This Provides

- Every PR gets a unique preview URL: `https://ai-study-platform-git-<branch>-<team>.vercel.app`
- Vercel posts a comment on the PR with the preview URL
- Cancelled/superseded builds are automatically stopped (`autoJobCancelation: true`)
- The preview URL is aliased to the branch name (`autoAlias: true`)

### Configuring Preview Environment Variables

Preview deployments use the **Preview** environment scope. Set `VITE_CLERK_PUBLISHABLE_KEY` to your test Clerk key (`pk_test_...`) for the Preview scope so preview deployments use the test Clerk environment.

### Disabling Previews for Specific Branches (Optional)

To skip preview deployments for certain branches (e.g., `dependabot/**`), add an **Ignored Build Step** in Vercel:

1. Go to **Project → Settings → Git**
2. Under **Ignored Build Step**, enter a command that exits with code `1` to skip the build:
   ```bash
   if [[ "$VERCEL_GIT_COMMIT_REF" == dependabot/* ]]; then exit 0; else exit 1; fi
   ```

---

## Step 5: Set Up Custom Domain

### 5.1 Add Domain in Vercel

1. Go to **Project → Settings → Domains**
2. Click **Add**
3. Enter your domain (e.g., `app.yourdomain.com`)
4. Vercel will display the required DNS record:

   ```
   Type:   CNAME
   Name:   app
   Value:  cname.vercel-dns.com
   ```

5. Leave this page open — you will add this record in Cloudflare next

### 5.2 Add CNAME Record in Cloudflare

1. Log in to [Cloudflare Dashboard](https://dash.cloudflare.com)
2. Select your domain
3. Go to **DNS → Records** → **Add record**
4. Fill in:

   | Field | Value |
   |-------|-------|
   | Type | `CNAME` |
   | Name | `app` (or `@` for root domain) |
   | Target | `cname.vercel-dns.com` |
   | Proxy status | **Proxied** (orange cloud) |
   | TTL | Auto |

5. Click **Save**

> Cloudflare supports CNAME flattening at the root (`@`), so you can point your apex domain directly at Vercel.

### 5.3 Verify Domain in Vercel

1. Return to Vercel **Settings → Domains**
2. Click **Refresh** next to your domain
3. Vercel will verify the CNAME and automatically provision an SSL certificate via Let's Encrypt
4. DNS propagation typically takes 5–30 minutes; Vercel shows a green checkmark when complete

### 5.4 Configure SSL/TLS in Cloudflare

Since Vercel provisions a valid SSL certificate, use **Full (strict)** mode:

1. In Cloudflare Dashboard → **SSL/TLS → Overview**
2. Select **Full (strict)**
3. Go to **SSL/TLS → Edge Certificates** and enable:
   - **Always Use HTTPS**
   - **Automatic HTTPS Rewrites**

> Using **Flexible** mode causes redirect loops because both Cloudflare and Vercel redirect HTTP → HTTPS. Always use **Full (strict)** with Vercel.

### 5.5 Update CORS in the Backend

After adding the custom domain, update the allowed origins in your Supabase Edge Function or FastAPI backend:

```python
# api/main.py
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://app.yourdomain.com",       # Custom domain
        "https://ai-study-platform.vercel.app",  # Vercel default domain
        "http://localhost:3000",             # Local development
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

---

## vercel.json Reference

The `vercel.json` at the repository root configures the deployment:

```json
{
  "version": 2,
  "buildCommand": "cd frontend && npm install && npm run build",
  "outputDirectory": "frontend/dist",
  "installCommand": "cd frontend && npm install",
  "framework": "vite",
  "rewrites": [
    { "source": "/(.*)", "destination": "/index.html" }
  ],
  "headers": [
    {
      "source": "/(.*)",
      "headers": [
        { "key": "X-Content-Type-Options", "value": "nosniff" },
        { "key": "X-Frame-Options", "value": "DENY" },
        { "key": "X-XSS-Protection", "value": "1; mode=block" },
        { "key": "Referrer-Policy", "value": "strict-origin-when-cross-origin" },
        { "key": "Permissions-Policy", "value": "camera=(), microphone=(), geolocation=()" }
      ]
    },
    {
      "source": "/assets/(.*)",
      "headers": [
        { "key": "Cache-Control", "value": "public, max-age=31536000, immutable" }
      ]
    }
  ],
  "env": {
    "VITE_CLERK_PUBLISHABLE_KEY": "@vite_clerk_publishable_key",
    "VITE_API_URL": "@vite_api_url",
    "VITE_POSTHOG_KEY": "@vite_posthog_key",
    "VITE_SENTRY_DSN": "@vite_sentry_dsn"
  },
  "github": {
    "enabled": true,
    "autoAlias": true,
    "silent": false,
    "autoJobCancelation": true
  }
}
```

Key points:
- **`rewrites`**: Sends all routes to `index.html` so React Router handles client-side navigation
- **`headers`**: Security headers applied to all responses; long-term cache for hashed Vite assets
- **`env`**: References Vercel secret names (set via dashboard or CLI with `vercel env add`)
- **`github`**: Enables automatic PR preview deployments

---

## Troubleshooting

### Build fails: "Missing VITE_CLERK_PUBLISHABLE_KEY"

The app throws at startup if this variable is absent. Ensure it is set in Vercel under the correct environment scope (Production and/or Preview) and redeploy.

### 404 on page refresh

The `rewrites` rule in `vercel.json` must be present. Verify the file is committed and Vercel picked it up in the build logs.

### Clerk sign-in redirects to wrong URL

Ensure the Vercel deployment URL (and custom domain) are added to the **Allowed redirect URLs** list in the Clerk dashboard under **Configure → Restrictions**.

### CORS errors from the frontend

The backend must include the Vercel deployment URL in its CORS `allow_origins`. Add both the `*.vercel.app` URL and the custom domain.

### SSL error with Cloudflare

Set Cloudflare SSL/TLS mode to **Full (strict)**. **Flexible** mode causes redirect loops with Vercel.

### Preview deployment uses wrong Clerk environment

Set `VITE_CLERK_PUBLISHABLE_KEY` to `pk_test_...` for the **Preview** environment scope in Vercel, and `pk_live_...` for **Production**.

---

## Resources

- [Vercel Documentation](https://vercel.com/docs)
- [Vite Deployment — Vercel](https://vitejs.dev/guide/static-deploy.html#vercel)
- [Clerk + Vite Setup](https://clerk.com/docs/quickstarts/react)
- [Sentry React SDK](https://docs.sentry.io/platforms/javascript/guides/react/)
- [PostHog React Integration](https://posthog.com/docs/libraries/react)
- [Cloudflare DNS Setup](./CLOUDFLARE_DNS_SETUP.md)
