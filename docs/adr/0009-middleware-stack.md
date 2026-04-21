# ADR 0009 — Middleware Stack

**Status**: Accepted
**Date**: 2026-04-17
**Author**: Platform Team

---

## Context

FastAPI (Starlette) executes middleware in LIFO (last-added, first-called) order. The order in which middleware is registered in `api/main.py` via `app.add_middleware()` therefore determines the layering of cross-cutting concerns — CORS headers, tracing, rate limiting, authentication, and security headers. Getting the order wrong produces subtle bugs: for example, rate-limiting before CORS causes preflight `OPTIONS` requests from browsers to hit the limiter and receive 429 responses before they ever reach the CORS layer.

This ADR records the agreed-upon order and the rationale for each layer.

---

## Decision

The middleware stack executes in the following order (outermost first, i.e., the request passes through each layer top-to-bottom on ingress and bottom-to-top on egress):

### 1. CORSMiddleware

**Registered**: `app.add_middleware(CORSMiddleware, ...)`

**Why outermost**: CORS preflight (`OPTIONS`) requests must be handled before any other middleware inspects authentication headers or applies rate limits. Placing CORS innermost would mean preflight requests are rate-limited, JWT-parsed, or blocked by security policy before the browser receives `Access-Control-Allow-Origin` — causing all cross-origin requests to fail silently.

`allow_origins` is read from `settings.allowed_origins` (env var `ALLOWED_ORIGINS`, comma-separated). Never hardcode `["*"]` when `allow_credentials=True`, as browsers will reject such responses.

### 2. CorrelationIDMiddleware

**Registered**: `app.add_middleware(CorrelationIDMiddleware)` (`api/correlation.py`)

**Responsibility**: Assigns a unique `request_id` (UUID v4) to every inbound request and attaches it to:
- `request.state.request_id`
- The `X-Request-ID` response header
- The root logger via `CorrelationIDFilter` so every log record carries `request_id`

Placing this early in the stack ensures all subsequent layers (logging, metrics, tracing) can include the same correlation ID in their output, making distributed log tracing possible.

### 3. MetricsMiddleware

**Registered**: `app.add_middleware(MetricsMiddleware)`

**Responsibility**: Records wall-clock latency (`time.time()` before and after `call_next`) and HTTP status codes for every request, regardless of authentication outcome. Storing metrics before the auth/rate-limit layers ensures that rejected requests (401, 429) are counted in error-rate dashboards, not silently dropped from the dataset.

Metrics are accumulated in-process by `services.monitoring.MetricsCollector` and exposed via the unauthenticated `GET /metrics` endpoint (Prometheus text format, scraper-friendly) and the authenticated `GET /metrics/json` endpoint.

### 4. JWTContextMiddleware

**Registered**: `app.add_middleware(JWTContextMiddleware)` (`api/middleware.py`)

**Responsibility**: Decodes the Clerk JWT from the `Authorization: Bearer <token>` header once per request and stores the validated payload in `request.state.jwt_payload`. Downstream middleware (RateLimitMiddleware) and route handlers read from `request.state` rather than re-decoding the token.

This avoids repeated JWKS lookups for a single request when both middleware and route handlers need user identity. The endpoint-level `Depends(get_current_user)` is retained as the authoritative source of truth; this middleware adds a read-only shortcut for earlier layers.

### 5. RateLimitMiddleware

**Registered**: `app.add_middleware(RateLimitMiddleware)`

**Responsibility**: Enforces 100 requests per minute per authenticated user (or per IP for unauthenticated callers) using a Redis sorted-set sliding window. Falls back to an in-process deque when Redis is unavailable.

Placed after JWT decoding so it can enforce per-user limits rather than per-IP (which would penalise users behind NAT or shared IPs). Returns `429 Too Many Requests` with a `Retry-After` header on violation.

Exempt paths: `/health`, `/`, `/docs`, `/openapi.json`.

### 6. TraceMiddleware

**Registered**: `app.add_middleware(TraceMiddleware)` (`api/middleware.py`)

**Responsibility**: Records per-stage timing breakdowns — time-in-queue, DB query time, LLM call duration — by injecting timestamps into `request.state` at key boundaries. These are emitted as structured log fields and as Sentry performance spans.

Placed inside RateLimitMiddleware so only requests that passed rate limiting generate trace data, avoiding trace noise from automated scanners.

### 7. SecurityHeadersMiddleware

**Registered**: `app.add_middleware(SecurityHeadersMiddleware)` (`api/security_headers.py`)

**Responsibility**: Injects OWASP-recommended security response headers on every outbound response:

| Header | Value |
|--------|-------|
| `Strict-Transport-Security` | `max-age=63072000; includeSubDomains; preload` |
| `X-Content-Type-Options` | `nosniff` |
| `X-Frame-Options` | `DENY` |
| `Referrer-Policy` | `strict-origin-when-cross-origin` |
| `Permissions-Policy` | `camera=(), microphone=(), geolocation=(), payment=()` |
| `Content-Security-Policy` | Strict (API routes) or relaxed (Swagger/ReDoc) |

Implemented at the application layer (not just the reverse proxy) so headers are present in local development, staging, and any environment where the proxy is not under our control. CSP varies by route: `/docs` and `/redoc` allow CDN inline scripts; all other routes enforce `default-src 'self'` with explicit allowlists for Clerk, PostHog, and Sentry.

---

## Consequences

**Positive**

- Explicit registration order removes ambiguity; any engineer can read `api/main.py` and know exactly which layer handles each concern.
- CORS is always outermost, preventing preflight failures.
- Rate limiting uses per-user identity rather than per-IP, which is fairer and more accurate for multi-user households and corporate networks.
- Metrics capture rejected requests (4xx/5xx), giving an accurate picture of error rates.

**Negative / Trade-offs**

- Starlette `BaseHTTPMiddleware` streams response bodies through Python, adding a small overhead per request compared to pure ASGI middleware. For the current traffic levels this is acceptable.
- All seven middleware layers are implemented. The stack ordering has been stable since the initial production deploy.
- The in-process MetricsCollector is not shared across Render instances if horizontal scaling is enabled. Migrating to a push-based exporter (Prometheus push gateway or Datadog) is tracked as a separate workstream.

---

## References

- [Starlette middleware documentation](https://www.starlette.io/middleware/)
- `api/main.py` — middleware registration
- `api/middleware.py` — `RateLimitMiddleware`, `MetricsMiddleware` implementations
- ADR 0006 — testcontainers migration (integration test strategy)
