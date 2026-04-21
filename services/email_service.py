"""Transactional email service using Resend.

Provides helper functions for sending transactional emails.
All functions handle errors gracefully — a failure to send an email
will be logged but will NOT raise an exception so the calling operation
can continue unaffected.
"""

import logging

import resend

from api.config import settings

logger = logging.getLogger(__name__)

# Initialise the Resend API key once at import time.
resend.api_key = settings.resend_api_key


def send_welcome_email(user_email: str, user_name: str) -> None:
    """Send a welcome email to a newly registered user.

    Args:
        user_email: Recipient email address.
        user_name: Display name of the new user.
    """
    if not settings.resend_api_key:
        # nosemgrep: python.lang.security.audit.logging.logger-credential-leak.python-logger-credential-disclosure
        # Message names the env var but never logs its value.
        logger.warning("Resend provider not configured; skipping welcome email to %s", user_email)
        return

    try:
        resend.Emails.send(
            {
                "from": settings.resend_from_email,
                "to": user_email,
                "subject": "Welcome to AI Study Platform!",
                "html": f"""
<h1>Welcome, {user_name}!</h1>
<p>Thanks for joining the AI Study Platform. You can now upload your study
materials and start learning smarter with AI-powered tutoring and spaced
repetition.</p>
<p>Get started by uploading your first document.</p>
<p>Happy studying!</p>
""",
            }
        )
        logger.info("Welcome email sent to %s", user_email)
    except Exception as exc:
        logger.error("Failed to send welcome email to %s: %s", user_email, exc)


def send_document_processed_email(
    user_email: str,
    document_title: str,
    status: str,
    error_message: str | None = None,
) -> None:
    """Send a notification email when document processing completes or fails.

    Args:
        user_email: Recipient email address.
        document_title: Title of the processed document.
        status: Processing status string, e.g. "COMPLETED" or "FAILED".
        error_message: Optional error detail when status is "FAILED".
    """
    if not settings.resend_api_key:
        # nosemgrep: python.lang.security.audit.logging.logger-credential-leak.python-logger-credential-disclosure
        # Message names the env var but never logs its value.
        logger.warning(
            "Resend provider not configured; skipping document processed email to %s",
            user_email,
        )
        return

    is_success = status.upper() == "COMPLETED"

    subject = (
        f'Your document "{document_title}" is ready'
        if is_success
        else f'Processing failed for "{document_title}"'
    )

    if is_success:
        body = f"""
<h2>Document ready: {document_title}</h2>
<p>Your document has been processed successfully and is now available for
study sessions. Head over to the platform to start asking questions!</p>
"""
    else:
        error_detail = f"<p><strong>Error:</strong> {error_message}</p>" if error_message else ""
        body = f"""
<h2>Processing failed: {document_title}</h2>
<p>Unfortunately we were unable to process your document.</p>
{error_detail}
<p>Please try uploading the document again. If the problem persists,
contact support.</p>
"""

    try:
        resend.Emails.send(
            {
                "from": settings.resend_from_email,
                "to": user_email,
                "subject": subject,
                "html": body,
            }
        )
        logger.info(
            "Document processed email sent to %s (document=%s, status=%s)",
            user_email,
            document_title,
            status,
        )
    except Exception as exc:
        logger.error("Failed to send document processed email to %s: %s", user_email, exc)


def send_review_reminder_email(
    user_email: str,
    due_card_count: int,
    card_question: str = "",
) -> None:
    """Send a spaced-repetition review reminder when cards become due.

    Triggered by the DynamoDB TTL-based notifier when a scheduled card's
    due timestamp fires.

    Args:
        user_email: Recipient email address.
        due_card_count: Number of cards currently due for review.
        card_question: Optional preview of one due card's question.
    """
    if not settings.resend_api_key:
        # nosemgrep: python.lang.security.audit.logging.logger-credential-leak.python-logger-credential-disclosure
        # Message names the env var but never logs its value.
        logger.warning(
            "Resend provider not configured; skipping review reminder email to %s",
            user_email,
        )
        return

    preview = (
        f"<p>Here's one question waiting for you:</p>" f"<blockquote>{card_question}</blockquote>"
        if card_question
        else ""
    )

    try:
        resend.Emails.send(
            {
                "from": settings.resend_from_email,
                "to": user_email,
                "subject": f"You have {due_card_count} flashcard(s) ready for review",
                "html": f"""
<h2>Time to review!</h2>
<p>You have <strong>{due_card_count}</strong> flashcard(s) due for review today.
Keeping up with spaced repetition is the most effective way to retain what you've learned.</p>
{preview}
<p><a href="https://studyforesight.app/flashcards">Start reviewing now →</a></p>
""",
            }
        )
        logger.info("Review reminder email sent to %s (%d cards due)", user_email, due_card_count)
    except Exception as exc:
        logger.error("Failed to send review reminder email to %s: %s", user_email, exc)


def send_subscription_confirmation_email(user_email: str, subscription_tier: str) -> None:
    """Send a confirmation email when a user's subscription changes.

    Args:
        user_email: Recipient email address.
        subscription_tier: New subscription tier name, e.g. "PREMIUM".
    """
    if not settings.resend_api_key:
        # nosemgrep: python.lang.security.audit.logging.logger-credential-leak.python-logger-credential-disclosure
        # Message names the env var but never logs its value.
        logger.warning(
            "Resend provider not configured; skipping subscription confirmation email to %s",
            user_email,
        )
        return

    tier_display = subscription_tier.capitalize()

    try:
        resend.Emails.send(
            {
                "from": settings.resend_from_email,
                "to": user_email,
                "subject": f"Your subscription has been updated to {tier_display}",
                "html": f"""
<h2>Subscription updated: {tier_display}</h2>
<p>Your AI Study Platform subscription has been successfully updated to the
<strong>{tier_display}</strong> plan.</p>
<p>You now have access to all {tier_display} features. Enjoy your enhanced
study experience!</p>
""",
            }
        )
        logger.info(
            "Subscription confirmation email sent to %s (tier=%s)",
            user_email,
            subscription_tier,
        )
    except Exception as exc:
        logger.error("Failed to send subscription confirmation email to %s: %s", user_email, exc)
