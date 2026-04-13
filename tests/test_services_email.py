"""
Tests for services/email_service.py — send_welcome_email,
send_document_processed_email, send_subscription_confirmation_email.

resend is already stubbed in conftest.py via sys.modules, so Emails.send
is a MagicMock and never contacts the network.
"""

import resend  # The MagicMock stub installed by conftest


# ---------------------------------------------------------------------------
# send_welcome_email
# ---------------------------------------------------------------------------


def test_send_welcome_email_does_nothing_when_no_api_key():
    from api.config import settings
    from services.email_service import send_welcome_email

    original = settings.resend_api_key
    try:
        settings.resend_api_key = ""
        # Should not raise and should not call Emails.send
        resend.Emails.send.reset_mock()
        send_welcome_email("user@example.com", "Alice")
        resend.Emails.send.assert_not_called()
    finally:
        settings.resend_api_key = original


def test_send_welcome_email_calls_resend_when_configured():
    from api.config import settings
    from services.email_service import send_welcome_email

    original = settings.resend_api_key
    try:
        settings.resend_api_key = "re_test_key"
        resend.Emails.send.reset_mock()
        send_welcome_email("user@example.com", "Bob")
        resend.Emails.send.assert_called_once()
        call_kwargs = resend.Emails.send.call_args[0][0]
        assert call_kwargs["to"] == "user@example.com"
        assert "Welcome" in call_kwargs["subject"]
        assert "Bob" in call_kwargs["html"]
    finally:
        settings.resend_api_key = original


def test_send_welcome_email_does_not_raise_when_resend_fails():
    from api.config import settings
    from services.email_service import send_welcome_email

    original = settings.resend_api_key
    try:
        settings.resend_api_key = "re_test_key"
        resend.Emails.send.side_effect = Exception("Resend down")
        send_welcome_email("user@example.com", "Charlie")
        # Must not propagate the exception
    finally:
        settings.resend_api_key = original
        resend.Emails.send.side_effect = None


# ---------------------------------------------------------------------------
# send_document_processed_email
# ---------------------------------------------------------------------------


def test_send_document_processed_email_does_nothing_when_no_api_key():
    from api.config import settings
    from services.email_service import send_document_processed_email

    original = settings.resend_api_key
    try:
        settings.resend_api_key = ""
        resend.Emails.send.reset_mock()
        send_document_processed_email("u@e.com", "My Doc", "COMPLETED")
        resend.Emails.send.assert_not_called()
    finally:
        settings.resend_api_key = original


def test_send_document_processed_email_success_variant():
    from api.config import settings
    from services.email_service import send_document_processed_email

    original = settings.resend_api_key
    try:
        settings.resend_api_key = "re_test_key"
        resend.Emails.send.reset_mock()
        send_document_processed_email("u@e.com", "Lecture Notes", "COMPLETED")
        resend.Emails.send.assert_called_once()
        call_kwargs = resend.Emails.send.call_args[0][0]
        assert "ready" in call_kwargs["subject"]
        assert "Lecture Notes" in call_kwargs["html"]
    finally:
        settings.resend_api_key = original


def test_send_document_processed_email_failure_variant():
    from api.config import settings
    from services.email_service import send_document_processed_email

    original = settings.resend_api_key
    try:
        settings.resend_api_key = "re_test_key"
        resend.Emails.send.reset_mock()
        send_document_processed_email(
            "u@e.com", "Bad Doc", "FAILED", error_message="Unsupported format"
        )
        call_kwargs = resend.Emails.send.call_args[0][0]
        assert "failed" in call_kwargs["subject"].lower()
        assert "Unsupported format" in call_kwargs["html"]
    finally:
        settings.resend_api_key = original


def test_send_document_processed_email_failure_without_error_message():
    from api.config import settings
    from services.email_service import send_document_processed_email

    original = settings.resend_api_key
    try:
        settings.resend_api_key = "re_test_key"
        resend.Emails.send.reset_mock()
        send_document_processed_email("u@e.com", "Bad Doc", "FAILED")
        resend.Emails.send.assert_called_once()
    finally:
        settings.resend_api_key = original


def test_send_document_processed_email_does_not_raise_on_failure():
    from api.config import settings
    from services.email_service import send_document_processed_email

    original = settings.resend_api_key
    try:
        settings.resend_api_key = "re_test_key"
        resend.Emails.send.side_effect = Exception("Resend down")
        send_document_processed_email("u@e.com", "Doc", "COMPLETED")
    finally:
        settings.resend_api_key = original
        resend.Emails.send.side_effect = None


# ---------------------------------------------------------------------------
# send_subscription_confirmation_email
# ---------------------------------------------------------------------------


def test_send_subscription_confirmation_email_does_nothing_when_no_api_key():
    from api.config import settings
    from services.email_service import send_subscription_confirmation_email

    original = settings.resend_api_key
    try:
        settings.resend_api_key = ""
        resend.Emails.send.reset_mock()
        send_subscription_confirmation_email("u@e.com", "PREMIUM")
        resend.Emails.send.assert_not_called()
    finally:
        settings.resend_api_key = original


def test_send_subscription_confirmation_email_calls_resend_with_tier():
    from api.config import settings
    from services.email_service import send_subscription_confirmation_email

    original = settings.resend_api_key
    try:
        settings.resend_api_key = "re_test_key"
        resend.Emails.send.reset_mock()
        send_subscription_confirmation_email("u@e.com", "ENTERPRISE")
        resend.Emails.send.assert_called_once()
        call_kwargs = resend.Emails.send.call_args[0][0]
        assert "Enterprise" in call_kwargs["subject"]
        assert "Enterprise" in call_kwargs["html"]
    finally:
        settings.resend_api_key = original


def test_send_subscription_confirmation_email_does_not_raise_on_failure():
    from api.config import settings
    from services.email_service import send_subscription_confirmation_email

    original = settings.resend_api_key
    try:
        settings.resend_api_key = "re_test_key"
        resend.Emails.send.side_effect = Exception("Resend down")
        send_subscription_confirmation_email("u@e.com", "PREMIUM")
    finally:
        settings.resend_api_key = original
        resend.Emails.send.side_effect = None


# ---------------------------------------------------------------------------
# send_review_reminder_email
# ---------------------------------------------------------------------------


def test_send_review_reminder_email_does_nothing_when_no_api_key():
    from api.config import settings
    from services.email_service import send_review_reminder_email

    original = settings.resend_api_key
    try:
        settings.resend_api_key = ""
        resend.Emails.send.reset_mock()
        send_review_reminder_email("u@e.com", 5, "What is photosynthesis?")
        resend.Emails.send.assert_not_called()
    finally:
        settings.resend_api_key = original


def test_send_review_reminder_email_sends_with_question():
    from api.config import settings
    from services.email_service import send_review_reminder_email

    original = settings.resend_api_key
    try:
        settings.resend_api_key = "re_test_key"
        resend.Emails.send.reset_mock()
        send_review_reminder_email("student@example.com", 3, "What is mitosis?")
        resend.Emails.send.assert_called_once()
        call_kwargs = resend.Emails.send.call_args[0][0]
        assert call_kwargs["to"] == "student@example.com"
        assert "3" in call_kwargs["subject"]
        assert "What is mitosis?" in call_kwargs["html"]
    finally:
        settings.resend_api_key = original


def test_send_review_reminder_email_sends_without_question():
    from api.config import settings
    from services.email_service import send_review_reminder_email

    original = settings.resend_api_key
    try:
        settings.resend_api_key = "re_test_key"
        resend.Emails.send.reset_mock()
        send_review_reminder_email("student@example.com", 7, card_question=None)
        resend.Emails.send.assert_called_once()
        call_kwargs = resend.Emails.send.call_args[0][0]
        assert "7" in call_kwargs["subject"]
    finally:
        settings.resend_api_key = original


def test_send_review_reminder_email_does_not_raise_on_failure():
    from api.config import settings
    from services.email_service import send_review_reminder_email

    original = settings.resend_api_key
    try:
        settings.resend_api_key = "re_test_key"
        resend.Emails.send.side_effect = Exception("Resend down")
        send_review_reminder_email("u@e.com", 2, "Q?")
    finally:
        settings.resend_api_key = original
        resend.Emails.send.side_effect = None
