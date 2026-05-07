"""Pin the middleware **dispatch** order in ``api/main.py``.

The middleware stack has implicit dependencies that aren't enforced by
the type system:

* ``CorrelationIDMiddleware`` must be near-outermost so every downstream
  middleware (and exception handler) can read ``request.state.request_id``.
* ``JWTContextMiddleware`` must run before ``RateLimitMiddleware`` —
  the rate limiter reads ``request.state.user_id`` (set by JWT decode)
  to bucket per-user. Reverse order silently degrades to IP-keyed
  bucketing and a single authenticated user can DOS the limiter for
  every other user behind the same NAT.
* ``SecurityHeadersMiddleware`` runs near-innermost so the headers it
  sets survive any earlier-registered middleware that wraps the
  response.

Starlette stores user-added middleware in ``app.user_middleware`` in
**reverse registration order** — index 0 is the most-recently-added
(innermost at runtime), index -1 is the first-added (outermost).
Reverse it once and the list reads outermost → innermost, which is the
order a request visits them. That's what this test pins.

Reference: ``api/main.py:104-132`` (six explicit ``add_middleware``
calls + one ``register_limiter`` slowapi attachment).
"""

from api.main import app

# Outermost → innermost. CORS is outermost so error responses still
# carry the correct CORS headers. SlowAPI is innermost (registered
# last by ``register_limiter``) so it sees the resolved request after
# every other transform.
EXPECTED_DISPATCH_ORDER: list[str] = [
    "CORSMiddleware",
    "CorrelationIDMiddleware",
    "JWTContextMiddleware",
    "RateLimitMiddleware",
    "TraceMiddleware",
    "SecurityHeadersMiddleware",
    "SlowAPIMiddleware",
]


def _dispatch_order() -> list[str]:
    """Return middleware class names in outermost → innermost order."""
    # ``user_middleware`` is registration-reversed; reverse it back so
    # index 0 == outermost (the order a request actually visits them).
    return [m.cls.__name__ for m in reversed(app.user_middleware)]


def test_middleware_dispatch_order_matches_expected() -> None:
    actual = _dispatch_order()
    assert actual == EXPECTED_DISPATCH_ORDER, (
        "Middleware order in api/main.py changed. "
        "If this is intentional, update EXPECTED_DISPATCH_ORDER above "
        "and document the new dependency contract in the module docstring.\n"
        f"  expected: {EXPECTED_DISPATCH_ORDER}\n"
        f"  actual:   {actual}"
    )


def test_correlation_id_runs_before_jwt() -> None:
    """``request.state.request_id`` must be set before any middleware that
    might raise (incl. JWT decode failures returning 401)."""
    order = _dispatch_order()
    assert order.index("CorrelationIDMiddleware") < order.index("JWTContextMiddleware")


def test_jwt_runs_before_rate_limit() -> None:
    """Per-user rate limit bucketing requires JWTContext to have run."""
    order = _dispatch_order()
    assert order.index("JWTContextMiddleware") < order.index("RateLimitMiddleware")


def test_cors_is_outermost() -> None:
    """CORS headers must be on every response, including 5xx — so it has
    to wrap every other middleware."""
    assert _dispatch_order()[0] == "CORSMiddleware"


def test_security_headers_late_in_chain() -> None:
    """Security headers get set close to the handler so they aren't
    overwritten by an outer wrapper."""
    order = _dispatch_order()
    sh = order.index("SecurityHeadersMiddleware")
    # Must be after CORS, CorrelationID, JWT, RateLimit, Trace.
    for outer in (
        "CORSMiddleware",
        "CorrelationIDMiddleware",
        "JWTContextMiddleware",
        "RateLimitMiddleware",
        "TraceMiddleware",
    ):
        assert order.index(outer) < sh
