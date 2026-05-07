"""
Tests for services/budget_guard.py — BudgetGuardService methods.

Redis is mocked via a MagicMock. The SQLite in-memory DB from conftest is used
for APIUsage persistence tests.
"""

import uuid
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest

from models.api_usage import APIOperation, APIProvider, UsageStatus
from services.budget_guard import (
    PRICING,
    APICallGuard,
    APIDisabledError,
    BudgetExceededError,
    BudgetGuardService,
    ConcurrencyLimitError,
    get_budget_guard,
)

# ---------------------------------------------------------------------------
# Fixture — BudgetGuardService with mock Redis and real test DB session
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_redis():
    r = MagicMock()
    r.incr.return_value = 1
    r.decr.return_value = 0
    r.sadd.return_value = 1
    r.expire.return_value = True
    r.srem.return_value = 1
    return r


@pytest.fixture
def budget_service(db_session, mock_redis):
    return BudgetGuardService(db=db_session, redis_client=mock_redis)


# ---------------------------------------------------------------------------
# estimate_tokens
# ---------------------------------------------------------------------------


def test_estimate_tokens_returns_at_least_one():
    svc = BudgetGuardService.__new__(BudgetGuardService)
    assert svc.estimate_tokens("") >= 1


def test_estimate_tokens_divides_by_four():
    svc = BudgetGuardService.__new__(BudgetGuardService)
    result = svc.estimate_tokens("a" * 400)
    assert result == 100


# ---------------------------------------------------------------------------
# estimate_cost
# ---------------------------------------------------------------------------


def test_estimate_cost_openai_gpt4(budget_service):
    cost = budget_service.estimate_cost(
        api_provider=APIProvider.OPENAI.value,
        api_operation=APIOperation.CHAT_COMPLETION.value,
        model="gpt-4",
        prompt_tokens=1000,
        completion_tokens=500,
    )
    expected = Decimal(str((1000 / 1000) * 0.03 + (500 / 1000) * 0.06))
    assert cost == expected


def test_estimate_cost_aws_textract(budget_service):
    cost = budget_service.estimate_cost(
        api_provider=APIProvider.AWS_TEXTRACT.value,
        api_operation=APIOperation.OCR.value,
        model="",
        pages=10,
    )
    expected = Decimal(str(10 * PRICING["aws_textract"]["per_page"]))
    assert cost == expected


def test_estimate_cost_aws_transcribe(budget_service):
    cost = budget_service.estimate_cost(
        api_provider=APIProvider.AWS_TRANSCRIBE.value,
        api_operation=APIOperation.TRANSCRIPTION.value,
        model="",
        minutes=5,
    )
    expected = Decimal(str(5 * PRICING["aws_transcribe"]["per_minute"]))
    assert cost == expected


def test_estimate_cost_unknown_provider_returns_default(budget_service):
    cost = budget_service.estimate_cost(
        api_provider="unknown_provider",
        api_operation="some_op",
        model="unknown",
    )
    assert cost == Decimal("0.01")


# ---------------------------------------------------------------------------
# check_kill_switch
# ---------------------------------------------------------------------------


def test_check_kill_switch_passes_when_enabled(budget_service):
    """Default config has api enabled — no exception raised."""
    budget_service.get_config = MagicMock(return_value=True)
    budget_service.check_kill_switch("ai_api")  # No exception


def test_check_kill_switch_raises_when_disabled(budget_service):
    budget_service.get_config = MagicMock(return_value=False)
    with pytest.raises(APIDisabledError):
        budget_service.check_kill_switch("ai_api")


# ---------------------------------------------------------------------------
# get_config
# ---------------------------------------------------------------------------


def test_get_config_returns_default_when_not_in_db(budget_service):
    result = budget_service.get_config("nonexistent_key", default="fallback")
    assert result == "fallback"


def test_get_config_uses_cache_after_first_access(budget_service):
    budget_service._config_cache = {"cached_key": "cached_value"}
    budget_service._config_cache_time = 9999999999  # far future

    result = budget_service.get_config("cached_key")
    assert result == "cached_value"


# ---------------------------------------------------------------------------
# check_budget
# ---------------------------------------------------------------------------


def test_check_budget_allows_when_all_within_limits(budget_service):
    uid = uuid.uuid4()
    # Default limits from config are high, cost is tiny
    allowed, reason = budget_service.check_budget(uid, Decimal("0.001"))
    assert allowed is True
    assert reason == "OK"


def test_check_budget_blocks_when_per_request_cost_too_high(budget_service):
    uid = uuid.uuid4()
    budget_service.get_config = MagicMock(
        side_effect=lambda key, default=None: {
            "request_max_cost_usd": 0.01,
            "user_daily_budget_usd": 50.0,
            "app_monthly_budget_usd": 10000.0,
        }.get(key, default)
    )

    allowed, reason = budget_service.check_budget(uid, Decimal("0.05"))
    assert allowed is False
    assert "per-request limit" in reason


# ---------------------------------------------------------------------------
# log_api_usage
# ---------------------------------------------------------------------------


def test_log_api_usage_creates_record(db_session, mock_redis, test_user):
    svc = BudgetGuardService(db=db_session, redis_client=mock_redis)

    record = svc.log_api_usage(
        user_id=test_user.user_id,
        endpoint="/test",
        api_provider=APIProvider.OPENAI.value,
        api_operation=APIOperation.EMBEDDING.value,
        model_used="text-embedding-ada-002",
        prompt_tokens=100,
        completion_tokens=0,
        estimated_cost=Decimal("0.0001"),
        status=UsageStatus.SUCCESS.value,
    )

    assert record.usage_id is not None
    assert record.endpoint == "/test"
    assert record.prompt_tokens == 100


# ---------------------------------------------------------------------------
# track_concurrent_requests context manager
# ---------------------------------------------------------------------------


def test_track_concurrent_requests_yields_within_limit(budget_service, mock_redis):
    mock_redis.incr.return_value = 1  # within limit
    with budget_service.track_concurrent_requests(max_concurrent=10):
        pass  # should not raise

    mock_redis.decr.assert_called()


def test_track_concurrent_requests_raises_when_limit_exceeded(budget_service, mock_redis):
    mock_redis.incr.return_value = 100  # way over limit
    with pytest.raises(ConcurrencyLimitError):
        with budget_service.track_concurrent_requests(max_concurrent=5):
            pass


def test_track_concurrent_requests_decrements_on_exception(budget_service, mock_redis):
    mock_redis.incr.return_value = 1

    with pytest.raises(ValueError), budget_service.track_concurrent_requests(max_concurrent=10):
        raise ValueError("inner error")

    mock_redis.decr.assert_called()


# ---------------------------------------------------------------------------
# guard_api_call context manager
# ---------------------------------------------------------------------------


def test_guard_api_call_raises_budget_exceeded_when_over_limit(
    budget_service, mock_redis, test_user
):
    # Force a very low per-request limit
    budget_service.get_config = MagicMock(
        side_effect=lambda key, default=None: {
            "request_max_cost_usd": 0.00001,
            "user_daily_budget_usd": 50.0,
            "app_monthly_budget_usd": 10000.0,
            "ai_api_enabled": True,
            "max_concurrent_ai_requests": 20,
        }.get(key, default)
    )

    with (
        pytest.raises(BudgetExceededError),
        budget_service.guard_api_call(
            user_id=test_user.user_id,
            endpoint="/test",
            api_provider=APIProvider.OPENAI.value,
            api_operation=APIOperation.CHAT_COMPLETION.value,
            model="gpt-4",
            prompt_text="hello world",
            max_completion_tokens=1000,
        ),
    ):
        pass


def test_guard_api_call_raises_api_disabled_when_kill_switch_active(budget_service):
    uid = uuid.uuid4()
    budget_service.get_config = MagicMock(return_value=False)  # all APIs disabled

    with (
        pytest.raises(APIDisabledError),
        budget_service.guard_api_call(
            user_id=uid,
            endpoint="/test",
            api_provider=APIProvider.OPENAI.value,
            api_operation=APIOperation.EMBEDDING.value,
            model="text-embedding-ada-002",
        ),
    ):
        pass


# ---------------------------------------------------------------------------
# APICallGuard.set_actual_tokens and add_metadata
# ---------------------------------------------------------------------------


def test_api_call_guard_set_actual_tokens_updates_cost(budget_service):
    guard = APICallGuard(
        budget_guard=budget_service,
        user_id=uuid.uuid4(),
        endpoint="/test",
        api_provider=APIProvider.OPENAI.value,
        api_operation=APIOperation.CHAT_COMPLETION.value,
        model="gpt-4",
        estimated_prompt_tokens=100,
        estimated_completion_tokens=50,
        estimated_cost=Decimal("0.01"),
        start_time=0.0,
    )
    guard.set_actual_tokens(prompt_tokens=200, completion_tokens=100)
    assert guard.actual_prompt_tokens == 200
    assert guard.actual_completion_tokens == 100
    assert guard.actual_cost is not None


def test_api_call_guard_add_metadata_stores_value(budget_service):
    guard = APICallGuard(
        budget_guard=budget_service,
        user_id=uuid.uuid4(),
        endpoint="/test",
        api_provider="openai",
        api_operation="embedding",
        model="ada-002",
        estimated_prompt_tokens=0,
        estimated_completion_tokens=0,
        estimated_cost=Decimal("0"),
        start_time=0.0,
    )
    guard.add_metadata("model_version", "v2")
    assert guard.metadata["model_version"] == "v2"


# ---------------------------------------------------------------------------
# get_budget_guard factory
# ---------------------------------------------------------------------------


def test_get_budget_guard_returns_service_instance(db_session):
    with patch("services.budget_guard.Redis") as mock_redis_cls:
        mock_redis_cls.from_url.return_value = MagicMock()
        svc = get_budget_guard(db_session)
    assert isinstance(svc, BudgetGuardService)


# ---------------------------------------------------------------------------
# get_config — fetches real value from DB (lines 116-120)
# ---------------------------------------------------------------------------


def test_get_config_fetches_value_from_db_and_caches_it(db_session, mock_redis):
    """When cache is stale, query is run against DB; result cached afterwards."""
    from models.api_usage import ConfigType, SystemConfig

    svc = BudgetGuardService(db=db_session, redis_client=mock_redis)

    # Insert a real SystemConfig row
    cfg = SystemConfig(
        config_key="test_flag",
        config_value="42",
        config_type=ConfigType.NUMBER.value,
    )
    db_session.add(cfg)
    db_session.commit()

    # Expire the cache so DB is queried
    svc._config_cache_time = 0

    result = svc.get_config("test_flag", default=0)
    assert result == 42

    # Second call should hit cache (not DB again)
    db_session.query(SystemConfig).filter_by(config_key="test_flag").delete()
    db_session.commit()
    result2 = svc.get_config("test_flag", default=0)
    assert result2 == 42  # still from cache


# ---------------------------------------------------------------------------
# check_budget — user daily limit and monthly limit paths (lines 232-246)
# ---------------------------------------------------------------------------


def test_check_budget_blocks_when_user_daily_limit_exceeded(budget_service, test_user):
    budget_service.get_config = MagicMock(
        side_effect=lambda key, default=None: {
            "request_max_cost_usd": 100.0,
            "user_daily_budget_usd": 0.001,
            "app_monthly_budget_usd": 10000.0,
        }.get(key, default)
    )
    # Budget is $0.001, cost is $0.01 → exceeds daily limit
    allowed, reason = budget_service.check_budget(test_user.user_id, Decimal("0.01"))
    assert allowed is False
    assert "daily budget" in reason.lower()


def test_check_budget_blocks_when_monthly_limit_exceeded(budget_service, test_user):
    budget_service.get_config = MagicMock(
        side_effect=lambda key, default=None: {
            "request_max_cost_usd": 100.0,
            "user_daily_budget_usd": 50.0,
            "app_monthly_budget_usd": 0.001,
        }.get(key, default)
    )
    allowed, reason = budget_service.check_budget(test_user.user_id, Decimal("0.01"))
    assert allowed is False
    assert "monthly" in reason.lower()


# ---------------------------------------------------------------------------
# track_concurrent_requests — default max_concurrent from config (line 300)
# ---------------------------------------------------------------------------


def test_track_concurrent_requests_reads_limit_from_config(budget_service, mock_redis):
    """When max_concurrent is None, reads from get_config."""
    mock_redis.incr.return_value = 1
    budget_service.get_config = MagicMock(return_value=10)

    with budget_service.track_concurrent_requests():
        pass

    budget_service.get_config.assert_called_with("max_concurrent_ai_requests", 20)


# ---------------------------------------------------------------------------
# guard_api_call — embedding / llm kill switches (lines 441, 443)
# ---------------------------------------------------------------------------


def test_guard_api_call_checks_embedding_kill_switch_for_embedding_op(
    budget_service, mock_redis, test_user
):
    """For OPENAI + EMBEDDING, check_kill_switch("embedding_api") is called."""
    kill_switch_calls = []

    def _mock_kill_switch(api_type: str) -> None:
        kill_switch_calls.append(api_type)
        # Allow all

    budget_service.check_kill_switch = _mock_kill_switch
    budget_service.get_config = MagicMock(
        side_effect=lambda key, default=None: {
            "request_max_cost_usd": 100.0,
            "user_daily_budget_usd": 50.0,
            "app_monthly_budget_usd": 10000.0,
            "max_concurrent_ai_requests": 20,
        }.get(key, default)
    )

    with budget_service.guard_api_call(
        user_id=test_user.user_id,
        endpoint="/embed",
        api_provider=APIProvider.OPENAI.value,
        api_operation=APIOperation.EMBEDDING.value,
        model="text-embedding-ada-002",
    ):
        pass

    assert "embedding_api" in kill_switch_calls


def test_guard_api_call_checks_llm_kill_switch_for_chat_op(budget_service, mock_redis, test_user):
    """For OPENAI + CHAT_COMPLETION, check_kill_switch("llm_api") is called."""
    kill_switch_calls = []

    def _mock_kill_switch(api_type: str) -> None:
        kill_switch_calls.append(api_type)

    budget_service.check_kill_switch = _mock_kill_switch
    budget_service.get_config = MagicMock(
        side_effect=lambda key, default=None: {
            "request_max_cost_usd": 100.0,
            "user_daily_budget_usd": 50.0,
            "app_monthly_budget_usd": 10000.0,
            "max_concurrent_ai_requests": 20,
        }.get(key, default)
    )

    with budget_service.guard_api_call(
        user_id=test_user.user_id,
        endpoint="/chat",
        api_provider=APIProvider.OPENAI.value,
        api_operation=APIOperation.CHAT_COMPLETION.value,
        model="gpt-4",
        prompt_text="Tell me something",
    ):
        pass

    assert "llm_api" in kill_switch_calls


# ---------------------------------------------------------------------------
# guard_api_call — exception logging path (lines 510-526)
# ---------------------------------------------------------------------------


def test_guard_api_call_logs_failed_usage_when_exception_raised(
    budget_service, mock_redis, test_user
):
    """When an exception is raised inside the context, FAILED usage is logged."""
    budget_service.get_config = MagicMock(
        side_effect=lambda key, default=None: {
            "request_max_cost_usd": 100.0,
            "user_daily_budget_usd": 50.0,
            "app_monthly_budget_usd": 10000.0,
            "ai_api_enabled": True,
            "max_concurrent_ai_requests": 20,
        }.get(key, default)
    )

    logged_statuses = []
    original_log = budget_service.log_api_usage

    def _capturing_log(*args, **kwargs):
        logged_statuses.append(kwargs.get("status"))
        return original_log(*args, **kwargs)

    budget_service.log_api_usage = _capturing_log

    with (
        pytest.raises(ValueError),
        budget_service.guard_api_call(
            user_id=test_user.user_id,
            endpoint="/test",
            api_provider=APIProvider.OPENAI.value,
            api_operation=APIOperation.CHAT_COMPLETION.value,
            model="gpt-4",
        ),
    ):
        raise ValueError("inner error")

    from models.api_usage import UsageStatus

    assert UsageStatus.FAILED.value in logged_statuses


def test_guard_api_call_logs_success_usage_on_clean_exit(budget_service, mock_redis, test_user):
    """When context exits cleanly, SUCCESS usage is logged."""
    budget_service.get_config = MagicMock(
        side_effect=lambda key, default=None: {
            "request_max_cost_usd": 100.0,
            "user_daily_budget_usd": 50.0,
            "app_monthly_budget_usd": 10000.0,
            "ai_api_enabled": True,
            "max_concurrent_ai_requests": 20,
        }.get(key, default)
    )

    logged_statuses = []
    original_log = budget_service.log_api_usage

    def _capturing_log(*args, **kwargs):
        logged_statuses.append(kwargs.get("status"))
        return original_log(*args, **kwargs)

    budget_service.log_api_usage = _capturing_log

    with budget_service.guard_api_call(
        user_id=test_user.user_id,
        endpoint="/test",
        api_provider=APIProvider.OPENAI.value,
        api_operation=APIOperation.CHAT_COMPLETION.value,
        model="gpt-4",
        prompt_text="hello",
    ):
        pass  # clean exit

    from models.api_usage import UsageStatus

    assert UsageStatus.SUCCESS.value in logged_statuses


# ---------------------------------------------------------------------------
# Per-user advisory lock (race fix for concurrent check-then-charge)
# ---------------------------------------------------------------------------


def test_budget_lock_key_is_deterministic_for_same_user():
    svc = BudgetGuardService.__new__(BudgetGuardService)
    uid = uuid.uuid4()
    assert svc._budget_lock_key(uid) == svc._budget_lock_key(uid)


def test_budget_lock_key_differs_between_users():
    svc = BudgetGuardService.__new__(BudgetGuardService)
    a = svc._budget_lock_key(uuid.uuid4())
    b = svc._budget_lock_key(uuid.uuid4())
    assert a != b


def test_budget_lock_key_fits_int32_range():
    # pg_advisory_lock(int4, int4) requires signed int32.
    svc = BudgetGuardService.__new__(BudgetGuardService)
    key = svc._budget_lock_key(uuid.uuid4())
    assert -(2**31) <= key <= 2**31 - 1


def test_acquire_budget_lock_is_noop_on_sqlite(budget_service):
    """SQLite has no advisory locks — the helper returns False without raising."""
    assert budget_service._acquire_budget_lock(uuid.uuid4()) is False
    # Paired release must also be a silent no-op.
    budget_service._release_budget_lock(uuid.uuid4())


def test_guard_api_call_acquires_and_releases_lock_around_charge(
    budget_service, mock_redis, test_user
):
    """Under guard_api_call the lock must be acquired before check_budget and
    released after the final log — regardless of whether the wrapped call
    succeeded or raised."""
    acquired: list[uuid.UUID] = []
    released: list[uuid.UUID] = []

    def _fake_acquire(user_id: uuid.UUID) -> bool:
        acquired.append(user_id)
        return True  # simulate Postgres success

    def _fake_release(user_id: uuid.UUID) -> None:
        released.append(user_id)

    budget_service._acquire_budget_lock = _fake_acquire  # type: ignore[method-assign]
    budget_service._release_budget_lock = _fake_release  # type: ignore[method-assign]

    # Clean-exit path
    with budget_service.guard_api_call(
        user_id=test_user.user_id,
        endpoint="/study/query",
        api_provider=APIProvider.OPENAI.value,
        api_operation=APIOperation.CHAT_COMPLETION.value,
        model="gpt-4",
        prompt_text="hi",
    ):
        assert acquired == [test_user.user_id]
        assert released == []  # not released mid-yield
    assert released == [test_user.user_id]

    # Failure path still releases
    with pytest.raises(RuntimeError):
        with budget_service.guard_api_call(
            user_id=test_user.user_id,
            endpoint="/study/query",
            api_provider=APIProvider.OPENAI.value,
            api_operation=APIOperation.CHAT_COMPLETION.value,
            model="gpt-4",
            prompt_text="hi",
        ):
            raise RuntimeError("boom")
    assert released.count(test_user.user_id) == 2


def test_guard_api_call_releases_lock_even_when_blocked_by_budget(
    budget_service, mock_redis, test_user, monkeypatch
):
    """BudgetExceededError is raised from inside the lock; the finally must
    still release so the user isn't permanently stuck."""
    released: list[uuid.UUID] = []
    budget_service._acquire_budget_lock = lambda uid: True  # type: ignore[method-assign]
    budget_service._release_budget_lock = lambda uid: released.append(uid)  # type: ignore[method-assign]
    monkeypatch.setattr(budget_service, "check_budget", lambda *_, **__: (False, "cap reached"))

    with pytest.raises(BudgetExceededError):
        with budget_service.guard_api_call(
            user_id=test_user.user_id,
            endpoint="/study/query",
            api_provider=APIProvider.OPENAI.value,
            api_operation=APIOperation.CHAT_COMPLETION.value,
            model="gpt-4",
            prompt_text="hi",
        ):
            pass
    assert released == [test_user.user_id]
