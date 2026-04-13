"""Tests for services/dynamodb_scheduler.py — DynamoDBCardScheduler and singleton."""

import sys
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch


# ---------------------------------------------------------------------------
# DynamoDBCardScheduler._get_table
# ---------------------------------------------------------------------------


def test_get_table_lazy_creates_boto3_resource():
    """_get_table() calls boto3.resource and caches the table object."""
    from services.dynamodb_scheduler import DynamoDBCardScheduler

    mock_table = MagicMock()
    mock_dynamodb = MagicMock()
    mock_dynamodb.Table.return_value = mock_table

    mock_boto3 = MagicMock()
    mock_boto3.resource.return_value = mock_dynamodb

    scheduler = DynamoDBCardScheduler(table_name="my_table", region="eu-west-1")

    with patch.dict("sys.modules", {"boto3": mock_boto3}):
        table = scheduler._get_table()

    assert table is mock_table
    mock_boto3.resource.assert_called_once_with("dynamodb", region_name="eu-west-1")
    mock_dynamodb.Table.assert_called_once_with("my_table")


def test_get_table_returns_cached_table():
    """_get_table() returns the cached table without calling boto3 again."""
    from services.dynamodb_scheduler import DynamoDBCardScheduler

    cached = MagicMock()
    scheduler = DynamoDBCardScheduler()
    scheduler._table = cached

    # boto3 should never be called
    with patch.dict("sys.modules", {"boto3": MagicMock()}):
        result = scheduler._get_table()

    assert result is cached


# ---------------------------------------------------------------------------
# schedule_card — success path
# ---------------------------------------------------------------------------


def test_schedule_card_success_naive_datetime():
    """schedule_card with naive datetime returns True and calls put_item."""
    from services.dynamodb_scheduler import DynamoDBCardScheduler

    mock_table = MagicMock()
    scheduler = DynamoDBCardScheduler()
    scheduler._table = mock_table

    naive_dt = datetime(2026, 1, 1, 12, 0, 0)
    result = scheduler.schedule_card("user-1", "card-1", naive_dt, "What is X?")

    assert result is True
    mock_table.put_item.assert_called_once()
    item = mock_table.put_item.call_args[1]["Item"]
    assert item["user_id"] == "user-1"
    assert item["card_id"] == "card-1"
    assert item["question_preview"] == "What is X?"
    assert isinstance(item["due_at"], int)


def test_schedule_card_success_aware_datetime():
    """schedule_card with timezone-aware datetime returns True."""
    from services.dynamodb_scheduler import DynamoDBCardScheduler

    mock_table = MagicMock()
    scheduler = DynamoDBCardScheduler()
    scheduler._table = mock_table

    aware_dt = datetime(2026, 6, 1, 12, 0, 0, tzinfo=timezone.utc)
    result = scheduler.schedule_card("user-2", "card-2", aware_dt)

    assert result is True
    mock_table.put_item.assert_called_once()


def test_schedule_card_truncates_question_preview():
    """question_preview is truncated to 100 chars."""
    from services.dynamodb_scheduler import DynamoDBCardScheduler

    mock_table = MagicMock()
    scheduler = DynamoDBCardScheduler()
    scheduler._table = mock_table

    long_preview = "X" * 200
    scheduler.schedule_card("u", "c", datetime.utcnow(), long_preview)

    item = mock_table.put_item.call_args[1]["Item"]
    assert len(item["question_preview"]) == 100


# ---------------------------------------------------------------------------
# schedule_card — error paths
# ---------------------------------------------------------------------------


def test_schedule_card_returns_false_on_import_error():
    """Returns False when boto3 is not installed (ImportError)."""
    from services.dynamodb_scheduler import DynamoDBCardScheduler

    scheduler = DynamoDBCardScheduler()
    # Simulate missing boto3 by making _get_table raise ImportError
    scheduler._get_table = MagicMock(side_effect=ImportError("No module named 'boto3'"))

    result = scheduler.schedule_card("u", "c", datetime.utcnow())
    assert result is False


def test_schedule_card_returns_false_on_generic_exception():
    """Returns False on any unexpected exception from boto3."""
    from services.dynamodb_scheduler import DynamoDBCardScheduler

    mock_table = MagicMock()
    mock_table.put_item.side_effect = RuntimeError("DynamoDB unavailable")
    scheduler = DynamoDBCardScheduler()
    scheduler._table = mock_table

    result = scheduler.schedule_card("u", "c", datetime.utcnow())
    assert result is False


# ---------------------------------------------------------------------------
# unschedule_card — success path
# ---------------------------------------------------------------------------


def test_unschedule_card_success():
    """unschedule_card calls delete_item and returns True."""
    from services.dynamodb_scheduler import DynamoDBCardScheduler

    mock_table = MagicMock()
    scheduler = DynamoDBCardScheduler()
    scheduler._table = mock_table

    result = scheduler.unschedule_card("user-3", "card-3")

    assert result is True
    mock_table.delete_item.assert_called_once_with(Key={"user_id": "user-3", "card_id": "card-3"})


# ---------------------------------------------------------------------------
# unschedule_card — error paths
# ---------------------------------------------------------------------------


def test_unschedule_card_returns_false_on_import_error():
    """Returns False when boto3 is not installed (ImportError)."""
    from services.dynamodb_scheduler import DynamoDBCardScheduler

    scheduler = DynamoDBCardScheduler()
    scheduler._get_table = MagicMock(side_effect=ImportError("No module named 'boto3'"))

    result = scheduler.unschedule_card("u", "c")
    assert result is False


def test_unschedule_card_returns_false_on_generic_exception():
    """Returns False on any unexpected exception."""
    from services.dynamodb_scheduler import DynamoDBCardScheduler

    mock_table = MagicMock()
    mock_table.delete_item.side_effect = Exception("connection timeout")
    scheduler = DynamoDBCardScheduler()
    scheduler._table = mock_table

    result = scheduler.unschedule_card("u", "c")
    assert result is False


# ---------------------------------------------------------------------------
# get_dynamodb_scheduler singleton
# ---------------------------------------------------------------------------


def test_get_dynamodb_scheduler_returns_singleton():
    """get_dynamodb_scheduler returns the same instance on repeated calls."""
    import services.dynamodb_scheduler as dyn_mod

    # Reset singleton
    dyn_mod._scheduler = None

    from services.dynamodb_scheduler import get_dynamodb_scheduler, DynamoDBCardScheduler

    s1 = get_dynamodb_scheduler()
    s2 = get_dynamodb_scheduler()
    assert s1 is s2
    assert isinstance(s1, DynamoDBCardScheduler)

    # Cleanup
    dyn_mod._scheduler = None


def test_get_dynamodb_scheduler_uses_settings():
    """get_dynamodb_scheduler uses settings when available."""
    import services.dynamodb_scheduler as dyn_mod

    dyn_mod._scheduler = None

    mock_settings = MagicMock()
    mock_settings.dynamodb_table_name = "custom_table"
    mock_settings.dynamodb_region = "ap-southeast-1"

    mock_config = MagicMock()
    mock_config.settings = mock_settings

    with patch.dict("sys.modules", {"api.config": mock_config}):
        from services.dynamodb_scheduler import get_dynamodb_scheduler

        scheduler = get_dynamodb_scheduler()

    assert scheduler.table_name == "custom_table"
    assert scheduler.region == "ap-southeast-1"

    dyn_mod._scheduler = None


def test_get_dynamodb_scheduler_falls_back_on_import_error():
    """Falls back to defaults when api.config raises an exception."""
    import services.dynamodb_scheduler as dyn_mod

    dyn_mod._scheduler = None

    broken_config = MagicMock()
    broken_config.settings = MagicMock(side_effect=Exception("config broken"))

    # Make the import of api.config fail inside the function
    original = sys.modules.get("api.config")
    # Patch the attribute access to raise
    with patch("services.dynamodb_scheduler.get_dynamodb_scheduler") as mock_get:
        mock_get.side_effect = None  # avoid recursion

    # Re-test by manually resetting and calling with a broken import path
    dyn_mod._scheduler = None

    class _BrokenConfig:
        @property
        def settings(self):
            raise ImportError("no config")

    with patch.dict("sys.modules", {"api.config": _BrokenConfig()}):
        scheduler = dyn_mod.get_dynamodb_scheduler()

    # Should default table / region
    assert scheduler.table_name == "flashcard_due_schedule"
    assert scheduler.region == "us-east-1"

    dyn_mod._scheduler = None
