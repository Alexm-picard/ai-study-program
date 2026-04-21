# ADR 0008 — JWT Validation: Single Verification Point

**Status:** Accepted
**Date:** 2026-04-17

## Context

JWT verification was happening in two places:

1. **`JWTContextMiddleware`** — decodes and verifies the Bearer token for every request, storing `request.state.user_id` and `request.state.clerk_user_id`.
2. **`RateLimitMiddleware`** — also attempted to decode the token to identify the user for per-user rate limiting, duplicating verification logic.

Duplicate verification has two costs: wasted CPU (two RS256 verifications per request) and divergence risk (if one path is patched, the other may not be).

Additionally, `api/auth.py` contained `hash_password`, `verify_password`, `create_access_token`, and `create_refresh_token` — local password auth utilities that were never used (Clerk handles all authentication).

## Decision

- Keep `JWTContextMiddleware` as the **single** JWT verification point. It runs before `RateLimitMiddleware` in the middleware stack, so the rate limiter reads `request.state.user_id` (already set) without re-verifying.
- Remove unused local password auth functions from `api/auth.py`.
- When JWT verification fails in `JWTContextMiddleware`, emit `metrics.record_auth_failure(reason)` and log at WARNING with `request_id`. Do not silently fall through to IP-based rate limiting.

## Consequences

- **Positive:** One verification per request; no divergence risk; dead auth code removed.
- **Negative:** None — `RateLimitMiddleware` reading `request.state.user_id` is equivalent to re-verifying, with less overhead.
- **Auth provider lock-in:** All authentication flows through Clerk JWKS. Switching auth providers requires updating `JWTContextMiddleware` and the JWKS URL configuration only.
