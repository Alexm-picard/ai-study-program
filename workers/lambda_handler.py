"""AWS Lambda entry point for SQS-triggered document processing.

This handler receives SQS events from the ``studyforesight-document-processing``
queue and delegates to the same ``process_document_message`` function used by
BackgroundTasks and QStash webhooks, ensuring identical processing logic across
all queue backends.

Event format (SQS trigger):
    {
      "Records": [
        {
          "messageId": "abc-123",
          "body": "{\"document_id\": \"...\", \"user_id\": \"...\", ...}",
          "messageAttributes": {
            "MessageType": {"stringValue": "document_processing", "dataType": "String"},
            "DocumentId":  {"stringValue": "<uuid>", "dataType": "String"}
          }
        }
      ]
    }

The handler uses SQS partial batch failure reporting
(``ReportBatchItemFailures``) so only genuinely failed messages are retried —
not the entire batch.  This is configured via the ``FunctionResponseTypes``
setting in cloudformation.yaml.

Environment variables required (set in CloudFormation parameters):
    DATABASE_URL — Supabase Postgres connection string
"""

import json
import logging
import os
from typing import Dict, List

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def handler(event: Dict, context) -> Dict:
    """Lambda entry point — processes one SQS document processing batch.

    Iterates over all records in the batch and calls
    ``process_document_message`` for each.  Failed items are reported back
    to SQS via the ``batchItemFailures`` response key so they are retried
    individually rather than re-processing the entire batch.

    Args:
        event: SQS trigger event with a ``Records`` list.
        context: Lambda context object (unused but required by signature).

    Returns:
        Dict with ``batchItemFailures`` list (empty on full success).
    """
    database_url = os.environ.get("DATABASE_URL", "")
    if not database_url:
        logger.error("DATABASE_URL not set in Lambda environment — cannot process messages")
        # Fail the entire batch so all messages return to the queue
        return {
            "batchItemFailures": [
                {"itemIdentifier": r["messageId"]} for r in event.get("Records", [])
            ]
        }

    failed_message_ids: List[str] = []

    for record in event.get("Records", []):
        message_id = record.get("messageId", "unknown")
        try:
            body = json.loads(record["body"])
            _process_record(body, database_url)
            logger.info(
                "Processed message %s (document_id=%s)", message_id, body.get("document_id")
            )
        except Exception as exc:
            logger.error(
                "Failed to process message %s (document_id=%s): %s",
                message_id,
                record.get("body", "{}")[:100],
                exc,
            )
            failed_message_ids.append(message_id)

    result = {"batchItemFailures": [{"itemIdentifier": mid} for mid in failed_message_ids]}
    logger.info(
        "Lambda batch complete: total=%d failed=%d",
        len(event.get("Records", [])),
        len(failed_message_ids),
    )
    return result


def _process_record(message: Dict, database_url: str) -> None:
    """Open a Postgres session and call the shared document processor.

    Args:
        message: Parsed message body dict.
        database_url: Supabase Postgres connection string.
    """
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from workers.document_processor import process_document_message

    engine = create_engine(database_url)
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        result = process_document_message(message, db)
        logger.info("process_document_message result: %s", result)
    finally:
        db.close()
