"""CORS headers must survive unhandled exceptions.

Starlette's ServerErrorMiddleware wraps CORSMiddleware, so an uncaught
exception inside a handler produces a 500 response with no CORS headers —
which the browser reports as a CORS block and hides the real error.  The
``unhandled_exception_handler`` in api/main.py attaches the right Origin
echo so the frontend can actually read the error body.

These tests register a throwing route at runtime, fire a request, and check
the headers on the 500 response.
"""

from __future__ import annotations

from fastapi.testclient import TestClient


def _raise_boom() -> None:
    raise RuntimeError("boom")


def test_500_includes_cors_headers_for_allow_listed_origin(monkeypatch):
    from api import main as api_main
    from api.config import settings

    # Add a throwing route just for this test.
    api_main.app.add_api_route("/__test_boom", _raise_boom, methods=["GET"])

    # Force a known origin into the allow list without mutating prod config.
    allowed = "https://study.alexpicard.info"
    monkeypatch.setattr(settings, "allowed_origins", [allowed])

    with TestClient(api_main.app, raise_server_exceptions=False) as client:
        resp = client.get("/__test_boom", headers={"Origin": allowed})

    assert resp.status_code == 500
    assert resp.headers.get("access-control-allow-origin") == allowed
    assert resp.headers.get("access-control-allow-credentials") == "true"
    assert "Origin" in (resp.headers.get("vary") or "")
    body = resp.json()
    assert "detail" in body


def test_500_omits_cors_headers_for_unknown_origin(monkeypatch):
    from api import main as api_main
    from api.config import settings

    monkeypatch.setattr(settings, "allowed_origins", ["https://study.alexpicard.info"])

    with TestClient(api_main.app, raise_server_exceptions=False) as client:
        resp = client.get(
            "/__test_boom",
            headers={"Origin": "https://attacker.example.com"},
        )

    assert resp.status_code == 500
    assert resp.headers.get("access-control-allow-origin") is None


def test_500_omits_cors_headers_when_no_origin(monkeypatch):
    from api import main as api_main
    from api.config import settings

    monkeypatch.setattr(settings, "allowed_origins", ["https://study.alexpicard.info"])

    with TestClient(api_main.app, raise_server_exceptions=False) as client:
        resp = client.get("/__test_boom")

    assert resp.status_code == 500
    assert resp.headers.get("access-control-allow-origin") is None


def test_cors_helper_returns_empty_when_origin_not_allowed():
    from unittest.mock import MagicMock

    from api.main import _cors_headers_for

    request = MagicMock()
    request.headers = {"origin": "https://bad.example.com"}

    from api.config import settings

    prev = settings.allowed_origins
    try:
        settings.allowed_origins = ["https://ok.example.com"]
        headers = _cors_headers_for(request)
    finally:
        settings.allowed_origins = prev

    assert headers == {}


def test_cors_helper_echoes_allow_listed_origin():
    from unittest.mock import MagicMock

    from api.config import settings
    from api.main import _cors_headers_for

    request = MagicMock()
    request.headers = {"origin": "https://ok.example.com"}

    prev = settings.allowed_origins
    try:
        settings.allowed_origins = ["https://ok.example.com"]
        headers = _cors_headers_for(request)
    finally:
        settings.allowed_origins = prev

    assert headers["Access-Control-Allow-Origin"] == "https://ok.example.com"
    assert headers["Access-Control-Allow-Credentials"] == "true"
    assert headers["Vary"] == "Origin"
