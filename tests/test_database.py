"""
Tests for models/database.py — get_db, get_pool_stats.

The real production engine is SQLite in-memory for tests (patched in conftest).
We test the get_pool_stats structure and the get_db generator contract.
"""

from unittest.mock import MagicMock, patch


# ---------------------------------------------------------------------------
# get_pool_stats
# ---------------------------------------------------------------------------


def test_get_pool_stats_returns_expected_keys():
    from models.database import get_pool_stats

    stats = get_pool_stats()
    assert "pool_size" in stats
    assert "checked_out" in stats
    assert "overflow" in stats
    assert "total_connections" in stats
    assert "available" in stats


def test_get_pool_stats_total_connections_is_sum_of_size_and_overflow():
    from models.database import get_pool_stats

    stats = get_pool_stats()
    assert stats["total_connections"] == stats["pool_size"] + stats["overflow"]


def test_get_pool_stats_available_is_non_negative():
    from models.database import get_pool_stats

    stats = get_pool_stats()
    # available = pool_size - checked_out; could be 0 but not negative
    assert stats["available"] >= 0


# ---------------------------------------------------------------------------
# get_db generator
# ---------------------------------------------------------------------------


def test_get_db_yields_session_and_closes_it():
    """get_db must yield a session and close it in the finally block."""
    import models.database as db_mod

    mock_session = MagicMock()
    with patch.object(db_mod, "SessionLocal", return_value=mock_session):
        gen = db_mod.get_db()
        session = next(gen)
        assert session is mock_session

        # Exhaust the generator (triggers finally block)
        try:
            next(gen)
        except StopIteration:
            pass

        mock_session.close.assert_called_once()


def test_get_db_closes_session_even_when_exception_raised():
    """Session must be closed even if the caller raises inside the with block."""
    import models.database as db_mod

    mock_session = MagicMock()
    with patch.object(db_mod, "SessionLocal", return_value=mock_session):
        gen = db_mod.get_db()
        _ = next(gen)

        try:
            gen.throw(RuntimeError("caller error"))
        except RuntimeError:
            pass

        mock_session.close.assert_called_once()
