"""Budget Guard Service — hard-stop protection against runaway API costs."""

import logging
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Optional
from uuid import UUID

from redis import Redis
from sqlalchemy import func
from sqlalchemy.orm import Session

from api.config import settings
from models.api_usage import (
    APIOperation,
    APIProvider,
    APIUsage,
    SystemConfig,
    UsageStatus,
)
from services.budget_guard_types import (  # noqa: F401 — re-exported
    PRICING,
    APICallGuard,
    APIDisabledError,
    BudgetExceededError,
    ConcurrencyLimitError,
)

logger = logging.getLogger(__name__)


class BudgetGuardService:
    """Enforces API budget limits and tracks per-user and global API costs."""

    def __init__(self, db: Session, redis_client: Optional[Redis] = None):
        self.db = db
        self.redis = redis_client or Redis.from_url(settings.redis_url, decode_responses=True)
        self._config_cache: dict[str, Any] = {}
        self._config_cache_time = 0
        self._config_cache_ttl = 60

    def get_config(self, key: str, default: Any = None) -> Any:
        """Return a system config value, cached for 60 s."""
        current_time = time.time()
        if (current_time - self._config_cache_time) < self._config_cache_ttl:
            if key in self._config_cache:
                return self._config_cache[key]
        config = self.db.query(SystemConfig).filter(SystemConfig.config_key == key).first()
        if config:
            value = config.get_value()
            self._config_cache[key] = value
            self._config_cache_time = current_time
            return value
        return default

    def check_kill_switch(self, api_type: str = "ai_api") -> None:
        """Raise APIDisabledError if the given API type is toggled off."""
        if not self.get_config(f"{api_type}_enabled", True):
            logger.warning("API call blocked: %s is disabled via kill switch", api_type)
            raise APIDisabledError(f"{api_type} is currently disabled")

    def estimate_tokens(self, text: str) -> int:
        """Estimate token count (~4 chars/token)."""
        return max(1, len(text) // 4)

    def estimate_cost(
        self,
        api_provider: str,
        api_operation: str,
        model: str,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        **kwargs,
    ) -> Decimal:
        """Return estimated USD cost for an API call."""
        if api_provider == APIProvider.OPENAI.value:
            if model in PRICING:
                input_cost = (prompt_tokens / 1000) * PRICING[model]["input"]
                output_cost = (completion_tokens / 1000) * PRICING[model]["output"]
                return Decimal(str(input_cost + output_cost))
        elif api_provider == APIProvider.AWS_TEXTRACT.value:
            pages = kwargs.get("pages", 1)
            return Decimal(str(pages * PRICING["aws_textract"]["per_page"]))
        elif api_provider == APIProvider.AWS_TRANSCRIBE.value:
            minutes = kwargs.get("minutes", 1)
            return Decimal(str(minutes * PRICING["aws_transcribe"]["per_minute"]))
        return Decimal("0.01")

    def check_budget(self, user_id: UUID, estimated_cost: Decimal) -> tuple[bool, str]:
        """Check per-request, user-daily, and global-monthly limits."""
        max_request_cost = Decimal(str(self.get_config("request_max_cost_usd", 1.0)))
        if estimated_cost > max_request_cost:
            return False, (
                f"Request cost ${estimated_cost:.4f} exceeds per-request limit ${max_request_cost:.2f}"
            )

        user_daily_limit = Decimal(str(self.get_config("user_daily_budget_usd", 50.0)))
        user_daily_usage = self._get_user_daily_usage(user_id)
        if user_daily_usage + estimated_cost > user_daily_limit:
            return False, (
                f"User daily budget exceeded. Used: ${user_daily_usage:.2f}, Limit: ${user_daily_limit:.2f}"
            )

        app_monthly_limit = Decimal(str(self.get_config("app_monthly_budget_usd", 10000.0)))
        app_monthly_usage = self._get_app_monthly_usage()
        if app_monthly_usage + estimated_cost > app_monthly_limit:
            return False, (
                f"Application monthly budget exceeded. Used: ${app_monthly_usage:.2f}, Limit: ${app_monthly_limit:.2f}"
            )

        return True, "OK"

    def _get_user_daily_usage(self, user_id: UUID) -> Decimal:
        today = datetime.now(timezone.utc).date()
        result = (
            self.db.query(func.sum(APIUsage.estimated_cost_usd))
            .filter(
                APIUsage.user_id == user_id,
                func.date(APIUsage.created_at) == today,
                APIUsage.status == UsageStatus.SUCCESS.value,
            )
            .scalar()
        )
        return Decimal(str(result or 0))

    def _get_app_monthly_usage(self) -> Decimal:
        first_day = datetime.now(timezone.utc).replace(
            day=1, hour=0, minute=0, second=0, microsecond=0
        )
        result = (
            self.db.query(func.sum(APIUsage.estimated_cost_usd))
            .filter(
                APIUsage.created_at >= first_day,
                APIUsage.status == UsageStatus.SUCCESS.value,
            )
            .scalar()
        )
        return Decimal(str(result or 0))

    @contextmanager
    def track_concurrent_requests(self, max_concurrent: Optional[int] = None):
        """Context manager that raises ConcurrencyLimitError when the limit is hit."""
        if max_concurrent is None:
            max_concurrent = self.get_config("max_concurrent_ai_requests", 20)

        key = "concurrent_ai_requests"
        request_id = str(uuid.uuid4())
        try:
            current = self.redis.incr(key)
            if current > max_concurrent:
                self.redis.decr(key)
                raise ConcurrencyLimitError(
                    f"Concurrent request limit exceeded: {current}/{max_concurrent}"
                )
            self.redis.sadd(f"{key}:active", request_id)
            self.redis.expire(f"{key}:active", 300)
            yield
        finally:
            self.redis.decr(key)
            self.redis.srem(f"{key}:active", request_id)

    def log_api_usage(
        self,
        user_id: UUID,
        endpoint: str,
        api_provider: str,
        api_operation: str,
        model_used: Optional[str],
        prompt_tokens: int,
        completion_tokens: int,
        estimated_cost: Decimal,
        status: str = UsageStatus.SUCCESS.value,
        error_message: Optional[str] = None,
        response_time_ms: Optional[int] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> APIUsage:
        """Persist an API usage record."""
        usage = APIUsage(
            user_id=user_id,
            request_id=str(uuid.uuid4()),
            endpoint=endpoint,
            api_provider=api_provider,
            api_operation=api_operation,
            model_used=model_used,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            estimated_cost_usd=estimated_cost,
            status=status,
            error_message=error_message,
            response_time_ms=response_time_ms,
            request_metadata=metadata,
        )
        self.db.add(usage)
        self.db.commit()
        logger.info(
            "API usage logged: user=%s, provider=%s, operation=%s, cost=$%.6f, status=%s",
            user_id,
            api_provider,
            api_operation,
            estimated_cost,
            status,
        )
        return usage

    @contextmanager
    def guard_api_call(
        self,
        user_id: UUID,
        endpoint: str,
        api_provider: str,
        api_operation: str,
        model: str,
        prompt_text: str = "",
        max_completion_tokens: int = 500,
        **kwargs,
    ):
        """Context manager that enforces kill-switch, budget, and concurrency limits."""
        start_time = time.time()

        self.check_kill_switch("ai_api")
        if api_provider == APIProvider.OPENAI.value:
            if api_operation == APIOperation.EMBEDDING.value:
                self.check_kill_switch("embedding_api")
            else:
                self.check_kill_switch("llm_api")

        prompt_tokens = self.estimate_tokens(prompt_text) if prompt_text else 0
        completion_tokens = max_completion_tokens
        estimated_cost = self.estimate_cost(
            api_provider=api_provider,
            api_operation=api_operation,
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            **kwargs,
        )

        allowed, reason = self.check_budget(user_id, estimated_cost)
        if not allowed:
            self.log_api_usage(
                user_id=user_id,
                endpoint=endpoint,
                api_provider=api_provider,
                api_operation=api_operation,
                model_used=model,
                prompt_tokens=prompt_tokens,
                completion_tokens=0,
                estimated_cost=estimated_cost,
                status=UsageStatus.BLOCKED.value,
                error_message=reason,
            )
            raise BudgetExceededError(reason)

        with self.track_concurrent_requests():
            guard_context = APICallGuard(
                budget_guard=self,
                user_id=user_id,
                endpoint=endpoint,
                api_provider=api_provider,
                api_operation=api_operation,
                model=model,
                estimated_prompt_tokens=prompt_tokens,
                estimated_completion_tokens=completion_tokens,
                estimated_cost=estimated_cost,
                start_time=start_time,
            )
            try:
                yield guard_context
                response_time_ms = int((time.time() - start_time) * 1000)
                self.log_api_usage(
                    user_id=user_id,
                    endpoint=endpoint,
                    api_provider=api_provider,
                    api_operation=api_operation,
                    model_used=model,
                    prompt_tokens=guard_context.actual_prompt_tokens or prompt_tokens,
                    completion_tokens=guard_context.actual_completion_tokens or completion_tokens,
                    estimated_cost=guard_context.actual_cost or estimated_cost,
                    status=UsageStatus.SUCCESS.value,
                    response_time_ms=response_time_ms,
                    metadata=guard_context.metadata,
                )
            except Exception as e:
                response_time_ms = int((time.time() - start_time) * 1000)
                self.log_api_usage(
                    user_id=user_id,
                    endpoint=endpoint,
                    api_provider=api_provider,
                    api_operation=api_operation,
                    model_used=model,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=0,
                    estimated_cost=Decimal("0"),
                    status=UsageStatus.FAILED.value,
                    error_message=str(e),
                    response_time_ms=response_time_ms,
                )
                raise


def get_budget_guard(db: Session) -> BudgetGuardService:
    return BudgetGuardService(db=db)
