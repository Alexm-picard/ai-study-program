"""AWS SQS document processing queue client.

Publishes document processing messages to an SQS queue so the Lambda-based
processor can pick them up asynchronously.  This replaces QStash in production
AWS deployments while keeping QStash and BackgroundTasks as fallbacks.

The ``publish_document_processing`` function is intentionally fire-and-forget —
BackgroundTasks already handles the immediate processing path; SQS adds
distributed durability and retry semantics (up to 3 attempts via the DLQ
policy defined in cloudformation.yaml).

Usage::

    from services.sqs_client import get_sqs_client
    client = get_sqs_client()
    message_id = client.publish_document_processing(message_body)
"""

import json
import logging
from typing import Dict, Optional

logger = logging.getLogger(__name__)


class SQSClient:
    """Thin boto3 wrapper for publishing to the document processing SQS queue.

    Instantiation is cheap — boto3 is lazy-loaded on first use.  If boto3 is
    not installed or AWS credentials are missing, all methods return ``None``
    and log a warning so the caller can fall back gracefully.
    """

    def __init__(self, queue_url: str, region: str = "us-east-1") -> None:
        self.queue_url = queue_url
        self.region = region
        self._client = None

    def _get_client(self):
        """Return the boto3 SQS client, creating it lazily."""
        if self._client is not None:
            return self._client

        import boto3

        self._client = boto3.client("sqs", region_name=self.region)
        return self._client

    def publish_document_processing(
        self,
        message: Dict,
        delay_seconds: int = 0,
    ) -> Optional[str]:
        """Publish a document processing job to the SQS queue.

        The message body is JSON-encoded and sent with a ``document_processing``
        message group attribute for observability.

        Args:
            message: Document processing message dict containing at minimum
                     ``document_id``, ``user_id``, ``storage_path``,
                     ``file_type``, and ``processing_id`` keys.
            delay_seconds: Optional delivery delay (0–900 seconds).

        Returns:
            SQS MessageId string on success, None on failure.
        """
        if not self.queue_url:
            logger.warning("SQS queue URL not configured — message not sent")
            return None

        try:
            client = self._get_client()
            response = client.send_message(
                QueueUrl=self.queue_url,
                MessageBody=json.dumps(message),
                DelaySeconds=delay_seconds,
                MessageAttributes={
                    "MessageType": {
                        "StringValue": "document_processing",
                        "DataType": "String",
                    },
                    "DocumentId": {
                        "StringValue": str(message.get("document_id", "")),
                        "DataType": "String",
                    },
                },
            )
            message_id = response.get("MessageId", "")
            logger.info(
                "Published document processing job to SQS: message_id=%s document_id=%s",
                message_id,
                message.get("document_id"),
            )
            return message_id
        except ImportError:
            logger.warning("boto3 not installed — SQS publish skipped")
            return None
        except Exception as exc:
            logger.warning(
                "SQS publish failed for document_id=%s: %s",
                message.get("document_id"),
                exc,
            )
            return None


_sqs_client: Optional[SQSClient] = None


def get_sqs_client() -> SQSClient:
    """Return the module-level SQSClient singleton.

    Queue URL and region are read from ``api.config.settings`` on first call.
    """
    global _sqs_client
    if _sqs_client is None:
        try:
            from api.config import settings

            _sqs_client = SQSClient(
                queue_url=settings.sqs_queue_url,
                region=settings.aws_region,
            )
        except Exception as exc:
            logger.warning("SQSClient initialisation failed: %s", exc)
            _sqs_client = SQSClient(queue_url="", region="us-east-1")
    return _sqs_client
