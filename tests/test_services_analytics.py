"""
Tests for services/analytics.py — PostHog analytics wrapper.

conftest.py stubs out services.analytics as a whole-module mock, so we
remove the stub, import the real module, then restore.
"""

import sys
from unittest.mock import MagicMock, patch

# Remove conftest stub so we can import the real module
_analytics_stub = sys.modules.pop("services.analytics", None)

try:
    import services.analytics as _real_analytics
finally:
    if _analytics_stub is not None:
        sys.modules["services.analytics"] = _analytics_stub


# ---------------------------------------------------------------------------
# _get_client
# ---------------------------------------------------------------------------


def test_get_client_returns_none_when_no_api_key():
    from api.config import settings

    original = settings.posthog_api_key
    try:
        settings.posthog_api_key = ""
        _real_analytics._posthog_client = None  # reset singleton
        result = _real_analytics._get_client()
        assert result is None
    finally:
        settings.posthog_api_key = original
        _real_analytics._posthog_client = None


def test_get_client_returns_configured_client_when_api_key_set():
    from api.config import settings

    original = settings.posthog_api_key
    try:
        settings.posthog_api_key = "phc_test_key"
        _real_analytics._posthog_client = None

        mock_posthog = MagicMock()
        with patch.dict("sys.modules", {"posthog": mock_posthog}):
            result = _real_analytics._get_client()
            # Should return the mock posthog module after configuring it
            assert result is not None
    finally:
        settings.posthog_api_key = original
        _real_analytics._posthog_client = None


def test_get_client_returns_cached_instance_on_second_call():
    from api.config import settings

    original = settings.posthog_api_key
    try:
        settings.posthog_api_key = "phc_test_key"
        _real_analytics._posthog_client = None

        mock_posthog = MagicMock()
        with patch.dict("sys.modules", {"posthog": mock_posthog}):
            client1 = _real_analytics._get_client()
            client2 = _real_analytics._get_client()
            assert client1 is client2
    finally:
        settings.posthog_api_key = original
        _real_analytics._posthog_client = None


def test_get_client_returns_none_when_posthog_raises():
    from api.config import settings

    original = settings.posthog_api_key
    try:
        settings.posthog_api_key = "phc_test_key"
        _real_analytics._posthog_client = None

        # _get_client now does `from posthog import Posthog; Posthog(...)`, so
        # the constructor itself must raise to exercise the except branch.
        failing_posthog = MagicMock()
        failing_posthog.Posthog.side_effect = Exception("posthog broken")
        with patch.dict("sys.modules", {"posthog": failing_posthog}):
            result = _real_analytics._get_client()
            # Should return None — errors are swallowed
            assert result is None
    finally:
        settings.posthog_api_key = original
        _real_analytics._posthog_client = None


# ---------------------------------------------------------------------------
# _capture — fire-and-forget
# ---------------------------------------------------------------------------


def test_capture_does_nothing_when_no_client():
    _real_analytics._posthog_client = None
    from api.config import settings

    original = settings.posthog_api_key
    try:
        settings.posthog_api_key = ""
        # Should not raise
        _real_analytics._capture("user_1", "test_event", {"key": "val"})
    finally:
        settings.posthog_api_key = original


def test_capture_calls_client_capture_when_configured():
    mock_client = MagicMock()
    _real_analytics._posthog_client = mock_client
    try:
        _real_analytics._capture("user_2", "test_event", {"k": "v"})
        mock_client.capture.assert_called_once_with("user_2", "test_event", {"k": "v"})
    finally:
        _real_analytics._posthog_client = None


def test_capture_does_not_raise_when_client_raises():
    mock_client = MagicMock()
    mock_client.capture.side_effect = Exception("PostHog down")
    _real_analytics._posthog_client = mock_client
    try:
        _real_analytics._capture("user_3", "event", {})
        # No exception raised
    finally:
        _real_analytics._posthog_client = None


# ---------------------------------------------------------------------------
# Public helper functions
# ---------------------------------------------------------------------------


def test_track_document_uploaded_calls_capture():
    mock_client = MagicMock()
    _real_analytics._posthog_client = mock_client
    try:
        _real_analytics.track_document_uploaded("u1", "doc1", "PDF", 1024)
        assert mock_client.capture.called
        call_args = mock_client.capture.call_args
        assert call_args[0][1] == "document_uploaded"
    finally:
        _real_analytics._posthog_client = None


def test_track_query_made_calls_capture():
    mock_client = MagicMock()
    _real_analytics._posthog_client = mock_client
    try:
        _real_analytics.track_query_made("u1", "TUTOR", True, 0.9)
        assert mock_client.capture.called
        call_args = mock_client.capture.call_args
        assert call_args[0][1] == "query_made"
    finally:
        _real_analytics._posthog_client = None


def test_track_flashcard_reviewed_calls_capture():
    mock_client = MagicMock()
    _real_analytics._posthog_client = mock_client
    try:
        _real_analytics.track_flashcard_reviewed("u1", "card1", 5, 7)
        assert mock_client.capture.called
        call_args = mock_client.capture.call_args
        assert call_args[0][1] == "flashcard_reviewed"
    finally:
        _real_analytics._posthog_client = None


def test_track_subscription_changed_calls_capture():
    mock_client = MagicMock()
    _real_analytics._posthog_client = mock_client
    try:
        _real_analytics.track_subscription_changed("u1", "PREMIUM", "FREE")
        assert mock_client.capture.called
        call_args = mock_client.capture.call_args
        assert call_args[0][1] == "subscription_changed"
    finally:
        _real_analytics._posthog_client = None


def test_track_subscription_changed_accepts_none_previous_tier():
    mock_client = MagicMock()
    _real_analytics._posthog_client = mock_client
    try:
        _real_analytics.track_subscription_changed("u1", "PREMIUM")
        assert mock_client.capture.called
    finally:
        _real_analytics._posthog_client = None
