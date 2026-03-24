"""
QStash client for Upstash queue integration.

Replaces the AWS SQS client for document processing job enqueueing.
"""

from functools import lru_cache
import logging
from urllib.parse import urlparse

from qstash import QStash

from api.config import settings

logger = logging.getLogger(__name__)


def _qstash_base_url(raw: str) -> str | None:
    """
    Return just scheme+host from the configured QStash URL.

    The Upstash dashboard shows QSTASH_URL as the full publish endpoint
    (https://qstash.upstash.io/v2/publish/), but the Python SDK needs only
    the base host (https://qstash.upstash.io) — it appends /v2/publish/
    itself. Passing the full URL causes a doubled /v2/publish/v2/publish/
    path and 404 errors.
    """
    if not raw:
        return None
    p = urlparse(raw)
    if p.scheme and p.netloc:
        return f"{p.scheme}://{p.netloc}"
    return None


class QStashClient:
    """Client for publishing messages to Upstash QStash."""

    def __init__(self, token: str):
        base_url = _qstash_base_url(settings.qstash_url)
        self._client = QStash(token, base_url=base_url)

    def publish_document_processing(
        self,
        message_body: dict,
        destination_url: str,
    ) -> str:
        """
        Publish a document processing job to QStash.

        Args:
            message_body: Dict with keys: document_id, user_id, storage_path,
                          file_type, processing_id (all snake_case).
            destination_url: The Supabase Edge Function URL that will receive
                             the webhook callback from QStash.

        Returns:
            The QStash message ID string.
        """

        response = self._client.message.publish_json(
            url=destination_url,
            body=message_body,
            headers={
                "Content-Type": "application/json",
            },
        )

        message_id: str = response.message_id
        logger.info(
            "Published document processing job to QStash: message_id=%s destination=%s",
            message_id,
            destination_url,
        )
        return message_id


@lru_cache()
def get_qstash_client() -> QStashClient:
    """Return a singleton QStashClient instance."""
    return QStashClient(token=settings.qstash_token)
