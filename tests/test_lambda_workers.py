"""Tests for workers/lambda_handler.py and workers/due_card_notifier.py.

Both modules are AWS Lambda entry points that are never imported by the
conftest, so they can be imported directly without stub manipulation.
Heavy deps (sqlalchemy engine creation, email_service) are patched.
"""

import os
import sys
from unittest.mock import MagicMock, patch


# ---------------------------------------------------------------------------
# workers/lambda_handler.py
# ---------------------------------------------------------------------------


def test_handler_no_database_url():
    """Returns batchItemFailures for all records when DATABASE_URL is unset."""
    import workers.lambda_handler as lh

    event = {
        "Records": [
            {"messageId": "msg-1", "body": '{"document_id": "abc"}'},
            {"messageId": "msg-2", "body": '{"document_id": "def"}'},
        ]
    }
    with patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False):
        result = lh.handler(event, context=None)

    failures = result["batchItemFailures"]
    assert len(failures) == 2
    ids = {f["itemIdentifier"] for f in failures}
    assert "msg-1" in ids
    assert "msg-2" in ids


def test_handler_empty_records():
    """Returns empty batchItemFailures for an event with no records."""
    import workers.lambda_handler as lh

    with patch.dict(os.environ, {"DATABASE_URL": "postgresql://test/db"}):
        result = lh.handler({"Records": []}, context=None)

    assert result == {"batchItemFailures": []}


def test_handler_success_all_records():
    """Calls _process_record for each record; no failures when all succeed."""
    import workers.lambda_handler as lh

    event = {
        "Records": [
            {"messageId": "msg-1", "body": '{"document_id": "uuid-1", "user_id": "u1"}'},
            {"messageId": "msg-2", "body": '{"document_id": "uuid-2", "user_id": "u2"}'},
        ]
    }

    with patch.dict(os.environ, {"DATABASE_URL": "postgresql://test/db"}):
        with patch.object(lh, "_process_record", return_value=None) as mock_proc:
            result = lh.handler(event, context=None)

    assert result["batchItemFailures"] == []
    assert mock_proc.call_count == 2


def test_handler_partial_failure():
    """Failed records are reported; successful ones are not."""
    import workers.lambda_handler as lh

    event = {
        "Records": [
            {"messageId": "good", "body": '{"document_id": "ok"}'},
            {"messageId": "bad", "body": '{"document_id": "fail"}'},
        ]
    }

    def _proc_side_effect(msg, db_url):
        if msg["document_id"] == "fail":
            raise RuntimeError("processing failed")

    with patch.dict(os.environ, {"DATABASE_URL": "postgresql://test/db"}):
        with patch.object(lh, "_process_record", side_effect=_proc_side_effect):
            result = lh.handler(event, context=None)

    failures = [f["itemIdentifier"] for f in result["batchItemFailures"]]
    assert failures == ["bad"]


def test_handler_invalid_json_body():
    """Records with non-JSON bodies are treated as failures."""
    import workers.lambda_handler as lh

    event = {
        "Records": [
            {"messageId": "bad-json", "body": "NOT JSON {{{"},
        ]
    }

    with patch.dict(os.environ, {"DATABASE_URL": "postgresql://test/db"}):
        result = lh.handler(event, context=None)

    assert result["batchItemFailures"][0]["itemIdentifier"] == "bad-json"


def test_process_record_calls_processor():
    """_process_record creates a session and calls process_document_message."""
    import workers.lambda_handler as lh

    mock_session = MagicMock()
    mock_session_cls = MagicMock(return_value=mock_session)
    mock_engine = MagicMock()
    mock_result = {"status": "ok"}

    # process_document_message is imported lazily inside _process_record;
    # workers.document_processor is a conftest stub in sys.modules, so patch.object it directly.
    doc_processor_mod = sys.modules["workers.document_processor"]
    with (
        patch.object(
            doc_processor_mod, "process_document_message", return_value=mock_result
        ) as mock_proc,
        patch("sqlalchemy.create_engine", return_value=mock_engine),
        patch("sqlalchemy.orm.sessionmaker", return_value=mock_session_cls),
    ):
        lh._process_record({"document_id": "abc", "user_id": "u1"}, "postgresql://test/db")

    mock_proc.assert_called_once()
    mock_session.close.assert_called_once()


# ---------------------------------------------------------------------------
# workers/due_card_notifier.py
# ---------------------------------------------------------------------------


def test_due_card_notifier_skips_non_remove_events():
    """handler ignores records that are not REMOVE events."""
    import workers.due_card_notifier as dcn

    event = {
        "Records": [
            {"eventName": "INSERT", "dynamodb": {}},
            {"eventName": "MODIFY", "dynamodb": {}},
        ]
    }
    result = dcn.handler(event, context=None)
    assert result["processed"] == 0
    assert result["skipped"] == 2


def test_due_card_notifier_skips_missing_user_id():
    """handler skips records with missing user_id in OldImage."""
    import workers.due_card_notifier as dcn

    event = {
        "Records": [
            {
                "eventName": "REMOVE",
                "dynamodb": {
                    "OldImage": {
                        # user_id is absent
                        "card_id": {"S": "card-abc"},
                    }
                },
            }
        ]
    }
    result = dcn.handler(event, context=None)
    assert result["processed"] == 0
    assert result["skipped"] == 1


def test_due_card_notifier_skips_missing_card_id():
    """handler skips records with missing card_id in OldImage."""
    import workers.due_card_notifier as dcn

    event = {
        "Records": [
            {
                "eventName": "REMOVE",
                "dynamodb": {
                    "OldImage": {
                        "user_id": {"S": "user-abc"},
                        # card_id is absent
                    }
                },
            }
        ]
    }
    result = dcn.handler(event, context=None)
    assert result["processed"] == 0
    assert result["skipped"] == 1


def test_due_card_notifier_calls_notify_user():
    """handler calls _notify_user for valid REMOVE records."""
    import workers.due_card_notifier as dcn

    event = {
        "Records": [
            {
                "eventName": "REMOVE",
                "dynamodb": {
                    "OldImage": {
                        "user_id": {"S": "user-abc"},
                        "card_id": {"S": "card-xyz"},
                        "question_preview": {"S": "What is X?"},
                    }
                },
            }
        ]
    }

    with patch.object(dcn, "_notify_user", return_value=None) as mock_notify:
        result = dcn.handler(event, context=None)

    assert result["processed"] == 1
    assert result["skipped"] == 0
    mock_notify.assert_called_once_with("user-abc", "card-xyz", "What is X?")


def test_due_card_notifier_skips_on_notify_exception():
    """handler increments skipped when _notify_user raises."""
    import workers.due_card_notifier as dcn

    event = {
        "Records": [
            {
                "eventName": "REMOVE",
                "dynamodb": {
                    "OldImage": {
                        "user_id": {"S": "user-abc"},
                        "card_id": {"S": "card-xyz"},
                        "question_preview": {"S": "Q?"},
                    }
                },
            }
        ]
    }

    with patch.object(dcn, "_notify_user", side_effect=RuntimeError("db down")):
        result = dcn.handler(event, context=None)

    assert result["processed"] == 0
    assert result["skipped"] == 1


def test_notify_user_no_database_url():
    """_notify_user returns early when DATABASE_URL is not set."""
    import workers.due_card_notifier as dcn

    with patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False):
        # Should return without error
        dcn._notify_user("user-abc", "card-xyz", "What is X?")


def test_notify_user_sends_email(db_session, test_user):
    """_notify_user queries the DB and sends a review reminder email."""
    import workers.due_card_notifier as dcn

    mock_session = MagicMock()

    mock_user = MagicMock()
    mock_user.email = "student@example.com"
    # Both user lookup (.first()) and count query (.scalar()) go through .filter().return_value
    mock_filter = MagicMock()
    mock_filter.first.return_value = mock_user
    mock_filter.scalar.return_value = 3
    mock_session.query.return_value.filter.return_value = mock_filter

    mock_session_cls = MagicMock(return_value=mock_session)
    mock_engine = MagicMock()

    with (
        patch.dict(os.environ, {"DATABASE_URL": "postgresql://test/db"}),
        patch("sqlalchemy.create_engine", return_value=mock_engine),
        patch("sqlalchemy.orm.sessionmaker", return_value=mock_session_cls),
        patch("services.email_service.send_review_reminder_email") as mock_email,
    ):
        dcn._notify_user(str(test_user.user_id), "card-xyz", "What is photosynthesis?")

    mock_email.assert_called_once_with(
        user_email="student@example.com",
        due_card_count=3,
        card_question="What is photosynthesis?",
    )
    mock_session.close.assert_called_once()


def test_notify_user_skips_when_user_not_found():
    """_notify_user returns without sending email when user is not in DB."""
    import workers.due_card_notifier as dcn

    mock_session = MagicMock()
    mock_session.query.return_value.filter.return_value.first.return_value = None
    mock_session_cls = MagicMock(return_value=mock_session)

    with (
        patch.dict(os.environ, {"DATABASE_URL": "postgresql://test/db"}),
        patch("sqlalchemy.create_engine", return_value=MagicMock()),
        patch("sqlalchemy.orm.sessionmaker", return_value=mock_session_cls),
        patch("services.email_service.send_review_reminder_email") as mock_email,
    ):
        dcn._notify_user("user-nonexistent", "card-xyz", "Q?")

    mock_email.assert_not_called()


def test_notify_user_db_lookup_failure_does_not_raise():
    """_notify_user logs and returns when the DB connection fails."""
    import workers.due_card_notifier as dcn

    with (
        patch.dict(os.environ, {"DATABASE_URL": "postgresql://test/db"}),
        patch("sqlalchemy.create_engine", side_effect=Exception("connection refused")),
        patch("services.email_service.send_review_reminder_email") as mock_email,
    ):
        # Must not raise
        dcn._notify_user("user-abc", "card-xyz", "Q?")

    mock_email.assert_not_called()
