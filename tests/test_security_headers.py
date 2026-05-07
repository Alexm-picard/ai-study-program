"""Smoke tests for SecurityHeadersMiddleware.

The middleware is a simple attach-per-response pattern; the test uses the
existing ``client`` fixture so every assertion runs against the fully-wired
app. If a header is dropped or mangled in a future refactor these fail
immediately.
"""

import pytest


_STRICT_HEADERS = {
    "Strict-Transport-Security",
    "X-Content-Type-Options",
    "X-Frame-Options",
    "Referrer-Policy",
    "Permissions-Policy",
    "Cross-Origin-Opener-Policy",
    "Cross-Origin-Resource-Policy",
    "Content-Security-Policy",
}


@pytest.fixture
def open_client(client):
    # ``client`` already overrides get_current_user and DB — use it as-is.
    return client


def test_all_expected_security_headers_present_on_public_route(open_client):
    resp = open_client.get("/health")
    # httpx normalises header names to lowercase — compare case-insensitively.
    actual = {k.lower() for k in resp.headers.keys()}
    expected = {h.lower() for h in _STRICT_HEADERS}
    missing = expected - actual
    assert not missing, f"Security headers missing from /health response: {sorted(missing)}"


def test_hsts_includes_subdomains_and_preload_and_two_years(open_client):
    # 63072000 = 2 years in seconds — Chrome preload list requirement.
    resp = open_client.get("/health")
    hsts = resp.headers.get("Strict-Transport-Security", "")
    assert "max-age=63072000" in hsts
    assert "includeSubDomains" in hsts
    assert "preload" in hsts


def test_x_frame_options_denies_framing(open_client):
    resp = open_client.get("/health")
    assert resp.headers.get("X-Frame-Options") == "DENY"


def test_content_type_nosniff(open_client):
    resp = open_client.get("/health")
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"


def test_permissions_policy_disables_powerful_features(open_client):
    resp = open_client.get("/health")
    pp = resp.headers.get("Permissions-Policy", "")
    # Each powerful feature should be explicitly disabled (empty allowlist).
    for feature in ("camera", "microphone", "geolocation", "payment"):
        assert f"{feature}=()" in pp, f"Permissions-Policy missing {feature}=()"


def test_coop_and_corp_same_origin(open_client):
    resp = open_client.get("/health")
    assert resp.headers.get("Cross-Origin-Opener-Policy") == "same-origin"
    assert resp.headers.get("Cross-Origin-Resource-Policy") == "same-origin"


def test_api_routes_get_strict_csp(open_client):
    resp = open_client.get("/health")
    csp = resp.headers.get("Content-Security-Policy", "")
    # Strict CSP: frame-ancestors denied, no script-src unsafe-inline.
    assert "frame-ancestors 'none'" in csp
    assert "object-src 'none'" in csp
    assert "default-src 'self'" in csp
    # The API CSP must NOT allow unsafe-inline scripts (that's only for /docs).
    assert "'unsafe-inline'" not in csp.split("script-src", 1)[-1].split(";", 1)[0]


def test_docs_route_gets_relaxed_csp(open_client):
    resp = open_client.get("/docs")
    csp = resp.headers.get("Content-Security-Policy", "")
    # Swagger needs inline scripts + styles — accepted trade-off documented
    # in security_headers.py. Verify the relaxation is limited to /docs.
    assert "'unsafe-inline'" in csp
    assert "cdn.jsdelivr.net" in csp


def test_referrer_policy_is_strict_origin_when_cross_origin(open_client):
    resp = open_client.get("/health")
    assert resp.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
