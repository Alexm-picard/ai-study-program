# StudyForesight — Threat Model

> **REMOVED 2026-05-08:** The Google Drive integration described in Section 2 ("Google Drive OAuth Token Storage") and the trust-boundary diagram was removed to avoid Google OAuth verification requirements. Those sections are retained for historical reference only and no longer reflect the running system. The `oauth_tokens` table and `services/encryption.py` still exist as generic OAuth scaffolding for any future provider.

## Scope

This document covers the StudyForesight backend API (FastAPI/Python on Render), the React frontend (Vercel), and the supporting services: Supabase Postgres, Upstash Redis, Cloudflare Workers AI, Clerk authentication, and Google Drive OAuth.

---

## Trust Boundaries

```
[Browser / Clerk SDK]
        │ HTTPS + Clerk JWT (RS256)
        ▼
[Vercel CDN — static frontend]
        │ HTTPS API calls with Authorization: Bearer <JWT>
        ▼
[Render — FastAPI backend]
        ├─► [Supabase Postgres + pgvector]
        ├─► [Upstash Redis]
        ├─► [Cloudflare Workers AI]
        ├─► [Supabase Storage]
        └─► [Google Drive API]
```

---

## STRIDE Analysis

### Spoofing
| Threat | Mitigation |
|--------|-----------|
| Forged JWTs | Clerk RS256 JWTs verified via JWKS (`PyJWKClient`); algorithm locked to RS256 |
| Clerk webhook impersonation | `svix` library verifies `svix-signature` header with shared secret |
| QStash webhook impersonation | `x-qstash-signature` verified against `QSTASH_CURRENT_SIGNING_KEY` |
| Google OAuth token theft | Tokens encrypted at rest with Fernet (`services/encryption.py`) keyed from `SECRET_KEY` |

### Tampering
| Threat | Mitigation |
|--------|-----------|
| Document ID traversal | Every document query filters on `user_id = current_user.user_id` |
| Chunk injection via upload | File type validated on MIME + extension; content sanitised before embedding |
| Prompt injection via RAG query | Input length capped; system prompt instructs model to refuse out-of-scope instructions; structured output validation |
| SQL injection | SQLAlchemy ORM with parameterised queries throughout; no raw `text()` with interpolation |

### Repudiation
| Threat | Mitigation |
|--------|-----------|
| Unauthenticated API actions | All mutating endpoints behind `Depends(get_current_user)` |
| Missing audit trail | `correlation_id` on every request; structured JSON logs sent to Sentry + PostHog |

### Information Disclosure
| Threat | Mitigation |
|--------|-----------|
| Internal tracebacks in responses | Global exception handler returns sanitised 500; real exception goes to Sentry |
| User data cross-contamination | DB queries always include `user_id` filter; no shared state between requests |
| Secret leakage via `/ready` | `/ready` checks only credential existence (not live calls); no secrets in response body |
| Redis data exposure | Upstash Redis uses TLS; keys namespaced per user |
| `.env` on disk | `.env` is `.gitignore`d; production uses Render environment variables |

### Denial of Service
| Threat | Mitigation |
|--------|-----------|
| Request flooding | `slowapi` rate limiting (per-IP + per-user via Redis sliding window) |
| Large file upload | File size cap enforced at `MAX_FILE_SIZE_MB` (default 50 MB) |
| Expensive RAG queries | Semantic cache (Redis); circuit breaker via `pybreaker` on Cloudflare AI calls |
| DB connection exhaustion | SQLAlchemy connection pool with `pool_size` + `max_overflow` limits; pool metrics exposed via `/metrics` |

### Elevation of Privilege
| Threat | Mitigation |
|--------|-----------|
| Internal endpoint access | `/internal/*` requires `X-Internal-API-Key` matching `INTERNAL_API_SECRET` (≠ `SECRET_KEY` enforced by config validator) |
| Admin action via webhooks | Clerk/Stripe webhooks only trigger user provisioning/deletion — no privilege escalation path |
| Container escape | Non-root UID 1001 in Docker; read-only filesystem for source files |

---

## OWASP LLM Top-10 Checklist

| # | Risk | Status |
|---|------|--------|
| LLM01 | Prompt injection | Mitigated: length cap + system prompt guardrails + no direct user-controlled system prompt |
| LLM02 | Insecure output handling | Mitigated: flashcard/answer fields are plain text; rendered with React's default escaping |
| LLM03 | Training data poisoning | N/A — we use a hosted model (Cloudflare Workers AI) |
| LLM04 | Model denial of service | Mitigated: circuit breaker + rate limiting; timeout on Cloudflare calls |
| LLM05 | Supply chain vulnerabilities | `pip-audit` + Trivy in CI; lockfile pins all transitive deps |
| LLM06 | Sensitive information disclosure | RAG context comes only from the user's own documents; cross-user search impossible by design |
| LLM07 | Insecure plugin design | No plugins; external calls are Cloudflare AI (embedding + inference) only |
| LLM08 | Excessive agency | Model produces text only; no tool-use / code execution |
| LLM09 | Overreliance | Out-of-scope — UI/product responsibility |
| LLM10 | Model theft | N/A — hosted model |

---

## High-Risk Areas

### 1. File Upload Pipeline
**Risk**: Malicious file uploads (SSRF via PDF links, zip bombs, polyglots).
**Current controls**: MIME type + extension allowlist; size cap; processing in background worker (isolated from API process in principle; co-process in practice).
**Residual risk**: PDF/DOCX parsers (`pypdf`, `python-docx`) run arbitrary user-supplied binary content. A malicious document could exploit parser vulnerabilities.
**Recommendation**: Run document processing in a separate container/sandbox.

### 2. Google Drive OAuth Token Storage
**Risk**: Stolen `SECRET_KEY` exposes all OAuth tokens.
**Current controls**: Fernet encryption; `SECRET_KEY` not in source.
**Residual risk**: If Render environment is compromised, all tokens are at risk.
**Recommendation**: Rotate tokens on a schedule; add token revocation on account deletion.

### 3. Prompt Injection
**Risk**: User uploads a document with injected instructions that manipulate the LLM response for other users.
**Current controls**: RAG context is per-user; system prompt instructs model to stay on topic.
**Residual risk**: A user could craft a document that manipulates their own responses.
**Recommendation**: Structured output (Pydantic model) for LLM responses; reject answers that deviate from expected schema.

---

## Security Controls Inventory

| Control | Implementation | Coverage |
|---------|---------------|----------|
| Authentication | Clerk RS256 JWKS | All authenticated endpoints |
| Authorisation | `user_id` filter on every DB query | All data endpoints |
| Rate limiting | `slowapi` (Redis-backed) | All endpoints |
| Input validation | Pydantic schemas + file type allowlist | Upload + query endpoints |
| Secret management | Render env vars + Fernet for OAuth tokens | All secrets |
| Transport security | HTTPS enforced (HSTS 2-year) | All routes |
| CSP | Strict CSP on API routes, relaxed on Swagger | All routes |
| Dependency scanning | `pip-audit` + Trivy (CI) | All builds |
| SAST | Bandit + Semgrep (CI) | All PRs |
| Error handling | Sentry capture + sanitised 500 responses | All endpoints |
| Logging | Structured JSON with `correlation_id` | All requests |

---

## Out of Scope

- Frontend CSP (managed by Vercel headers config)
- Clerk's internal security posture
- Cloudflare Workers AI model security
- Supabase infrastructure security
