"""Tests for services/sqs_client.py — SQSClient and get_sqs_client singleton."""

from unittest.mock import MagicMock, patch


# ---------------------------------------------------------------------------
# SQSClient._get_client
# ---------------------------------------------------------------------------


def test_get_client_creates_boto3_sqs_client():
    """_get_client() calls boto3.client and caches the result."""
    from services.sqs_client import SQSClient

    mock_boto3_client = MagicMock()
    mock_boto3 = MagicMock()
    mock_boto3.client.return_value = mock_boto3_client

    sqs = SQSClient(queue_url="https://sqs.us-east-1.amazonaws.com/123/queue", region="us-east-1")

    with patch.dict("sys.modules", {"boto3": mock_boto3}):
        client = sqs._get_client()

    assert client is mock_boto3_client
    mock_boto3.client.assert_called_once_with("sqs", region_name="us-east-1")


def test_get_client_returns_cached_client():
    """_get_client() returns the cached client without calling boto3 again."""
    from services.sqs_client import SQSClient

    cached = MagicMock()
    sqs = SQSClient(queue_url="https://example.com/queue")
    sqs._client = cached

    with patch.dict("sys.modules", {"boto3": MagicMock()}):
        result = sqs._get_client()

    assert result is cached


# ---------------------------------------------------------------------------
# publish_document_processing — no queue URL
# ---------------------------------------------------------------------------


def test_publish_returns_none_when_no_queue_url():
    """Returns None immediately if queue_url is empty."""
    from services.sqs_client import SQSClient

    sqs = SQSClient(queue_url="")
    result = sqs.publish_document_processing({"document_id": "doc-1"})
    assert result is None


# ---------------------------------------------------------------------------
# publish_document_processing — success path
# ---------------------------------------------------------------------------


def test_publish_document_processing_success():
    """Returns the MessageId string on a successful SQS send_message call."""
    from services.sqs_client import SQSClient

    mock_sqs_client = MagicMock()
    mock_sqs_client.send_message.return_value = {"MessageId": "msg-abc-123"}

    sqs = SQSClient(queue_url="https://sqs.us-east-1.amazonaws.com/123/queue")
    sqs._client = mock_sqs_client

    message = {
        "document_id": "doc-1",
        "user_id": "user-1",
        "storage_path": "docs/doc-1.pdf",
        "file_type": "PDF",
        "processing_id": "proc-1",
    }
    result = sqs.publish_document_processing(message)

    assert result == "msg-abc-123"
    mock_sqs_client.send_message.assert_called_once()
    call_kwargs = mock_sqs_client.send_message.call_args[1]
    assert call_kwargs["QueueUrl"] == "https://sqs.us-east-1.amazonaws.com/123/queue"
    assert "document_processing" in call_kwargs["MessageAttributes"]["MessageType"]["StringValue"]


def test_publish_document_processing_with_delay():
    """DelaySeconds is forwarded to send_message."""
    from services.sqs_client import SQSClient

    mock_sqs_client = MagicMock()
    mock_sqs_client.send_message.return_value = {"MessageId": "msg-delayed"}

    sqs = SQSClient(queue_url="https://sqs.us-east-1.amazonaws.com/123/queue")
    sqs._client = mock_sqs_client

    result = sqs.publish_document_processing({"document_id": "doc-2"}, delay_seconds=30)

    assert result == "msg-delayed"
    call_kwargs = mock_sqs_client.send_message.call_args[1]
    assert call_kwargs["DelaySeconds"] == 30


def test_publish_document_processing_missing_message_id():
    """Returns empty string when response has no MessageId key."""
    from services.sqs_client import SQSClient

    mock_sqs_client = MagicMock()
    mock_sqs_client.send_message.return_value = {}  # no MessageId

    sqs = SQSClient(queue_url="https://sqs.us-east-1.amazonaws.com/123/queue")
    sqs._client = mock_sqs_client

    result = sqs.publish_document_processing({"document_id": "doc-3"})
    assert result == ""


# ---------------------------------------------------------------------------
# publish_document_processing — error paths
# ---------------------------------------------------------------------------


def test_publish_returns_none_on_import_error():
    """Returns None when boto3 is not installed (ImportError from _get_client)."""
    from services.sqs_client import SQSClient

    sqs = SQSClient(queue_url="https://sqs.us-east-1.amazonaws.com/123/queue")
    sqs._get_client = MagicMock(side_effect=ImportError("No module named 'boto3'"))

    result = sqs.publish_document_processing({"document_id": "doc-4"})
    assert result is None


def test_publish_returns_none_on_generic_exception():
    """Returns None on any exception from send_message."""
    from services.sqs_client import SQSClient

    mock_sqs_client = MagicMock()
    mock_sqs_client.send_message.side_effect = Exception("SQS throttled")

    sqs = SQSClient(queue_url="https://sqs.us-east-1.amazonaws.com/123/queue")
    sqs._client = mock_sqs_client

    result = sqs.publish_document_processing({"document_id": "doc-5"})
    assert result is None


# ---------------------------------------------------------------------------
# get_sqs_client singleton
# ---------------------------------------------------------------------------


def test_get_sqs_client_returns_singleton():
    """get_sqs_client returns the same instance on repeated calls."""
    import services.sqs_client as sqs_mod

    sqs_mod._sqs_client = None

    from services.sqs_client import get_sqs_client, SQSClient

    c1 = get_sqs_client()
    c2 = get_sqs_client()
    assert c1 is c2
    assert isinstance(c1, SQSClient)

    sqs_mod._sqs_client = None


def test_get_sqs_client_uses_settings():
    """get_sqs_client reads queue_url and region from settings."""
    import services.sqs_client as sqs_mod

    sqs_mod._sqs_client = None

    mock_settings = MagicMock()
    mock_settings.sqs_queue_url = "https://sqs.eu-west-1.amazonaws.com/999/my-queue"
    mock_settings.aws_region = "eu-west-1"

    mock_config = MagicMock()
    mock_config.settings = mock_settings

    with patch.dict("sys.modules", {"api.config": mock_config}):
        from services.sqs_client import get_sqs_client

        client = get_sqs_client()

    assert client.queue_url == "https://sqs.eu-west-1.amazonaws.com/999/my-queue"
    assert client.region == "eu-west-1"

    sqs_mod._sqs_client = None


def test_get_sqs_client_falls_back_on_exception():
    """Falls back to an empty-URL SQSClient when settings raises."""
    import services.sqs_client as sqs_mod

    sqs_mod._sqs_client = None

    class _BrokenConfig:
        @property
        def settings(self):
            raise RuntimeError("settings broken")

    with patch.dict("sys.modules", {"api.config": _BrokenConfig()}):
        client = sqs_mod.get_sqs_client()

    assert client.queue_url == ""
    assert client.region == "us-east-1"

    sqs_mod._sqs_client = None
