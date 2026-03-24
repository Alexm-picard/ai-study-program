# Cloudflare DNS Setup Guide

## Overview

This guide covers configuring Cloudflare DNS for the AI Study Platform. Cloudflare provides free DNS hosting with DDoS protection, CDN caching, and SSL/TLS management.

## Prerequisites

- A domain name registered and transferred to (or using) Cloudflare DNS
- Cloudflare account at [dash.cloudflare.com](https://dash.cloudflare.com)
- Frontend deployed to Vercel (see `VERCEL_DEPLOYMENT.md`)
- Supabase project created (see `SUPABASE_SETUP.md`)

---

## Task 11.1 — Add Vercel Frontend CNAME Record

The frontend is a React/Vite app deployed to Vercel. To point your custom domain at Vercel, add a CNAME record in Cloudflare.

### Steps

1. Log in to [Cloudflare Dashboard](https://dash.cloudflare.com)
2. Select your domain from the account home
3. Click **DNS** → **Records** in the left sidebar
4. Click **Add record**
5. Fill in the fields:

   | Field | Value |
   |-------|-------|
   | Type | `CNAME` |
   | Name | `app` (or `@` for root domain, or your chosen subdomain) |
   | Target | `cname.vercel-dns.com` |
   | Proxy status | Proxied (orange cloud) — see Task 11.3 |
   | TTL | Auto |

6. Click **Save**

### Example DNS Record

```
Type    Name    Content                  Proxy
CNAME   app     cname.vercel-dns.com     Proxied
```

> If you want the root domain (`yourdomain.com`) to serve the frontend, use `@` as the Name. Cloudflare supports CNAME flattening at the root, so this works even though standard DNS doesn't allow root CNAMEs.

### Verify in Vercel

After adding the DNS record, register the domain in Vercel:

1. Go to Vercel Dashboard → Your Project → **Settings** → **Domains**
2. Click **Add**
3. Enter your domain (e.g., `app.yourdomain.com`)
4. Vercel will verify the CNAME and provision an SSL certificate automatically

DNS propagation typically takes 5–30 minutes. Vercel will show a green checkmark once verified.

---

## Task 11.2 — Add Supabase Edge Functions Custom Domain (If Applicable)

Supabase Edge Functions are served from `<project-ref>.supabase.co` by default. A custom domain is optional but useful for branding and to avoid exposing your Supabase project reference.

### When to Use a Custom Domain for Supabase

- You want API calls to go through `api.yourdomain.com` instead of `<ref>.supabase.co`
- You want Cloudflare CDN/DDoS protection on your Edge Function endpoints

### Steps (if using a custom domain for Supabase)

1. In Cloudflare Dashboard → **DNS** → **Records**, click **Add record**
2. Fill in the fields:

   | Field | Value |
   |-------|-------|
   | Type | `CNAME` |
   | Name | `api` (or your chosen subdomain, e.g., `functions`) |
   | Target | `<your-project-ref>.supabase.co` |
   | Proxy status | DNS only (grey cloud) — Supabase handles its own SSL |
   | TTL | Auto |

3. Click **Save**

> **Important**: Set proxy status to **DNS only** (grey cloud) for Supabase. Proxying through Cloudflare can interfere with Supabase's own SSL termination and WebSocket connections used by Supabase Realtime.

### Configure Supabase Custom Domain

After adding the DNS record, configure the custom domain in Supabase:

1. Go to [Supabase Dashboard](https://supabase.com/dashboard) → Your Project
2. Navigate to **Project Settings** → **Custom Domains**
3. Enter your custom domain (e.g., `api.yourdomain.com`)
4. Follow the verification steps Supabase provides
5. Update `SUPABASE_URL` in your `.env` and Vercel environment variables to use the custom domain

### Update Environment Variables

If you configure a Supabase custom domain, update these values:

```bash
# .env (local) and Vercel environment variables
SUPABASE_URL=https://api.yourdomain.com
VITE_API_URL=https://api.yourdomain.com
```

> **Note**: If you are not using a custom domain for Supabase, skip this task. The default `<ref>.supabase.co` URL works fine for most deployments.

---

## Task 11.3 — Enable Cloudflare Proxying (Orange Cloud)

Enabling the Cloudflare proxy on your frontend domain routes traffic through Cloudflare's global network, providing:

- **DDoS protection**: Absorbs and mitigates volumetric attacks
- **CDN caching**: Static assets cached at Cloudflare edge nodes worldwide
- **Web Application Firewall (WAF)**: Free tier includes basic rules
- **IP masking**: Your origin server IP is hidden from the public internet

### Steps

1. In Cloudflare Dashboard → **DNS** → **Records**
2. Find the CNAME record for your frontend domain (added in Task 11.1)
3. Click the **Edit** (pencil) icon
4. Under **Proxy status**, click the cloud icon to toggle it to **Proxied** (orange cloud)
5. Click **Save**

The record should now show an orange cloud icon:

```
Type    Name    Content                  Proxy
CNAME   app     cname.vercel-dns.com     ✅ Proxied (orange cloud)
```

### Verify Proxying is Active

Once proxied, traffic flows: `User → Cloudflare Edge → Vercel`

You can verify by checking the response headers — proxied requests include `cf-ray` and `server: cloudflare` headers:

```bash
curl -I https://app.yourdomain.com
# Look for: server: cloudflare
# Look for: cf-ray: ...
```

### Caching Behavior

Cloudflare automatically caches static assets (JS, CSS, images) based on file extension. The React/Vite build outputs hashed filenames (e.g., `index-abc123.js`), so cache invalidation is handled automatically on each deploy.

To configure caching rules:

1. Go to **Caching** → **Cache Rules** in the Cloudflare dashboard
2. The default configuration works well for Vite apps — no changes needed for basic setup

---

## Task 11.4 — Configure SSL/TLS Mode to "Full (strict)"

Setting SSL/TLS to "Full (strict)" ensures end-to-end encryption between the user, Cloudflare, and Vercel. This is the most secure option and is required when the origin (Vercel) has a valid SSL certificate.

### Why "Full (strict)"?

| Mode | Description | Security |
|------|-------------|----------|
| Off | No HTTPS | ❌ Insecure |
| Flexible | HTTPS to Cloudflare, HTTP to origin | ⚠️ Partial |
| Full | HTTPS to both, but origin cert not validated | ⚠️ Partial |
| **Full (strict)** | HTTPS to both, origin cert must be valid | ✅ Recommended |

Vercel automatically provisions valid SSL certificates for all custom domains, so "Full (strict)" works out of the box.

### Steps

1. In Cloudflare Dashboard, select your domain
2. Click **SSL/TLS** in the left sidebar
3. Click **Overview**
4. Under **Your SSL/TLS encryption mode**, select **Full (strict)**

   ![SSL/TLS mode selector showing Full (strict) option]

5. The change takes effect immediately — no save button needed

### Enable HTTPS Redirect (Recommended)

While in the SSL/TLS section, also enable automatic HTTPS redirects:

1. Click **SSL/TLS** → **Edge Certificates**
2. Enable **Always Use HTTPS** — redirects all HTTP requests to HTTPS
3. Enable **Automatic HTTPS Rewrites** — rewrites mixed content HTTP links to HTTPS

### Verify SSL Configuration

```bash
# Check SSL certificate and TLS version
curl -vI https://app.yourdomain.com 2>&1 | grep -E "SSL|TLS|issuer|subject"

# Or use an online tool
# https://www.ssllabs.com/ssltest/analyze.html?d=app.yourdomain.com
```

A correctly configured domain should show:
- TLS 1.2 or 1.3
- Certificate issued by a trusted CA (Let's Encrypt via Vercel, or Cloudflare's own cert)
- No mixed content warnings

---

## Complete DNS Records Summary

After completing all tasks, your Cloudflare DNS records should look like this:

| Type | Name | Content | Proxy | Purpose |
|------|------|---------|-------|---------|
| CNAME | `app` | `cname.vercel-dns.com` | Proxied ☁️ | Frontend (Vercel) |
| CNAME | `api` | `<ref>.supabase.co` | DNS only ⬜ | Supabase (optional) |

---

## Cloudflare Settings Checklist

After completing all tasks, verify these settings in the Cloudflare dashboard:

- [ ] CNAME record for frontend pointing to `cname.vercel-dns.com` — **Proxied**
- [ ] Supabase CNAME record (if applicable) — **DNS only**
- [ ] SSL/TLS mode set to **Full (strict)**
- [ ] **Always Use HTTPS** enabled
- [ ] **Automatic HTTPS Rewrites** enabled
- [ ] Vercel domain shows green checkmark in Vercel dashboard

---

## Troubleshooting

### SSL Error: "ERR_SSL_VERSION_OR_CIPHER_MISMATCH"

**Cause**: SSL/TLS mode mismatch between Cloudflare and origin.

**Fix**: Ensure SSL/TLS mode is set to **Full (strict)**, not **Flexible**. Flexible mode can cause redirect loops with Vercel.

### 526 Error: "Invalid SSL Certificate"

**Cause**: Cloudflare cannot validate the origin's SSL certificate.

**Fix**:
1. Verify the domain is correctly added in Vercel (**Settings** → **Domains**)
2. Wait for Vercel to finish provisioning the SSL certificate (can take up to 10 minutes)
3. Temporarily switch to **Full** (not strict) while the cert provisions, then switch back

### DNS Not Propagating

**Cause**: DNS changes can take time to propagate globally.

**Fix**:
1. Wait 5–30 minutes after making changes
2. Check propagation status at [dnschecker.org](https://dnschecker.org)
3. Clear your local DNS cache: `sudo dscacheutil -flushcache` (macOS) or `ipconfig /flushdns` (Windows)

### Redirect Loop

**Cause**: Usually caused by SSL/TLS mode set to **Flexible** while Vercel also redirects HTTP → HTTPS.

**Fix**: Set SSL/TLS mode to **Full (strict)** to break the loop.

### Vercel Domain Verification Failing

**Cause**: CNAME record not yet propagated or incorrect value.

**Fix**:
1. Verify the CNAME target is exactly `cname.vercel-dns.com`
2. Check the record is **Proxied** (orange cloud) — Vercel supports Cloudflare-proxied domains
3. In Vercel, click **Refresh** on the domain verification page

---

## Resources

- [Cloudflare DNS Documentation](https://developers.cloudflare.com/dns/)
- [Cloudflare SSL/TLS Documentation](https://developers.cloudflare.com/ssl/)
- [Vercel Custom Domains](https://vercel.com/docs/projects/domains)
- [Supabase Custom Domains](https://supabase.com/docs/guides/platform/custom-domains)
- [Cloudflare Community](https://community.cloudflare.com)
