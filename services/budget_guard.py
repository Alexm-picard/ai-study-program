"""
Budget Guard Service for API cost protection.

This module provides hard-stop protections against runaway API costs through:
- Budget enforcement (daily/monthly limits per user and globally)
- Token estimation before API calls
- Concurrent request limiting
- Cost logging and tracking
- Kill switch functionality
"""

import time
import uuid
import logging
from datetime import datetime
from decimal import Decimal
from typing import Optional, Dict, Any, Tuple
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy.orm import Session
from sqlalchemy import func
from redis import Redis

from models.api_usage import (
    APIUsage,
    SystemConfig,
    APIProvider,
    APIOperation,
    UsageStatus,
)
from api.config import settings

logger = logging.getLogger(__name__)


# Pricing constants (USD per 1K tokens)
PRICING = {
    "gpt-4": {
        "input": 0.03,
        "output": 0.06,
    },
    "gpt-3.5-turbo": {
        "input": 0.0015,
        "output": 0.002,
    },
    "text-embedding-ada-002": {
        "input": 0.0001,
        "output": 0.0,
    },
    "aws_textract": {
        "per_page": 0.0015,  # $1.50 per 1000 pages
    },
    "aws_transcribe": {
        "per_minute": 0.024,  # $0.024 per minute
    },
}


class BudgetExceededError(Exception):
    """Raised when budget limit is exceeded."""

    pass


class APIDisabledError(Exception):
    """Raised when API is disabled via kill switch."""

    pass


class ConcurrencyLimitError(Exception):
    """Raised when concurrent request limit is exceeded."""

    pass


class BudgetGuardService:
    """Service for enforcing API budget limits and cost tracking."""

    def __init__(self, db: Session, redis_client: Optional[Redis] = None):
        """
        Initialize budget guard service.

        Args:
            db: Database session
            redis_client: Redis client for concurrency tracking
        """
        self.db = db
        self.redis = redis_client or Redis.from_url(settings.redis_url, decode_responses=True)
        self._config_cache = {}
        self._config_cache_time = 0
        self._config_cache_ttl = 60  # Cache config for 60 seconds

    def get_config(self, key: str, default: Any = None) -> Any:
        """
        Get system configuration value with caching.

        Args:
            key: Configuration key
            default: Default value if not found

        Returns:
            Configuration value
        """
        current_time = time.time()

        # Check cache
        if (current_time - self._config_cache_time) < self._config_cache_ttl:
            if key in self._config_cache:
                return self._config_cache[key]

        # Fetch from database
        config = self.db.query(SystemConfig).filter(SystemConfig.config_key == key).first()

        if config:
            value = config.get_value()
            self._config_cache[key] = value
            self._config_cache_time = current_time
            return value

        return default

    def check_kill_switch(self, api_type: str = "ai_api") -> None:
        """
        Check if API is enabled via kill switch.

        Args:
            api_type: Type of API to check ('ai_api', 'embedding_api', 'llm_api', etc.)

        Raises:
            APIDisabledError: If API is disabled
        """
        enabled_key = f"{api_type}_enabled"
        is_enabled = self.get_config(enabled_key, True)

        if not is_enabled:
            logger.warning(f"API call blocked: {api_type} is disabled via kill switch")
            raise APIDisabledError(f"{api_type} is currently disabled")

    def estimate_tokens(self, text: str) -> int:
        """
        Estimate token count for text.

        Uses simple heuristic: ~4 characters per token for English text.
        For production, use tiktoken library for accurate counting.

        Args:
            text: Text to estimate tokens for

        Returns:
            Estimated token count
        """
        # Simple estimation: 4 characters per token
        # In production, use: import tiktoken; tiktoken.encoding_for_model("gpt-4")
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
        """
        Estimate cost for API call.

        Args:
            api_provider: API provider ('openai', 'aws_textract', 'aws_transcribe')
            api_operation: Operation type
            model: Model name
            prompt_tokens: Input token count
            completion_tokens: Output token count
            **kwargs: Additional parameters (pages, minutes, etc.)

        Returns:
            Estimated cost in USD
        """
        if api_provider == APIProvider.OPENAI.value:
            if model in PRICING:
                input_cost = (prompt_tokens / 1000) * PRICING[model]["input"]
                output_cost = (completion_tokens / 1000) * PRICING[model]["output"]
                return Decimal(str(input_cost + output_cost))

        elif api_provider == APIProvider.AWS_TEXTRACT.value:
            pages = kwargs.get("pages", 1)
            cost = pages * PRICING["aws_textract"]["per_page"]
            return Decimal(str(cost))

        elif api_provider == APIProvider.AWS_TRANSCRIBE.value:
            minutes = kwargs.get("minutes", 1)
            cost = minutes * PRICING["aws_transcribe"]["per_minute"]
            return Decimal(str(cost))

        # Default: assume $0.01 per call if pricing unknown
        return Decimal("0.01")

    def check_budget(
        self,
        user_id: UUID,
        estimated_cost: Decimal,
    ) -> Tuple[bool, str]:
        """
        Check if request is within budget limits.

        Checks:
        1. Per-request cost limit
        2. User daily budget
        3. Global monthly budget

        Args:
            user_id: User ID
            estimated_cost: Estimated cost for this request

        Returns:
            Tuple of (allowed: bool, reason: str)
        """
        # Check per-request limit
        max_request_cost = Decimal(str(self.get_config("request_max_cost_usd", 1.0)))
        if estimated_cost > max_request_cost:
            return (
                False,
                f"Request cost ${estimated_cost:.4f} exceeds per-request limit ${max_request_cost:.2f}",
            )

        # Check user daily budget
        user_daily_limit = Decimal(str(self.get_config("user_daily_budget_usd", 50.0)))
        user_daily_usage = self._get_user_daily_usage(user_id)

        if user_daily_usage + estimated_cost > user_daily_limit:
            return (
                False,
                f"User daily budget exceeded. Used: ${user_daily_usage:.2f}, Limit: ${user_daily_limit:.2f}",
            )

        # Check global monthly budget
        app_monthly_limit = Decimal(str(self.get_config("app_monthly_budget_usd", 10000.0)))
        app_monthly_usage = self._get_app_monthly_usage()

        if app_monthly_usage + estimated_cost > app_monthly_limit:
            return (
                False,
                f"Application monthly budget exceeded. Used: ${app_monthly_usage:.2f}, Limit: ${app_monthly_limit:.2f}",
            )

        return True, "OK"

    def _get_user_daily_usage(self, user_id: UUID) -> Decimal:
        """Get user's total spending today."""
        today = datetime.utcnow().date()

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
        """Get application's total spending this month."""
        first_day_of_month = datetime.utcnow().replace(
            day=1, hour=0, minute=0, second=0, microsecond=0
        )

        result = (
            self.db.query(func.sum(APIUsage.estimated_cost_usd))
            .filter(
                APIUsage.created_at >= first_day_of_month,
                APIUsage.status == UsageStatus.SUCCESS.value,
            )
            .scalar()
        )

        return Decimal(str(result or 0))

    @contextmanager
    def track_concurrent_requests(self, max_concurrent: Optional[int] = None):
        """
        Context manager for tracking concurrent API requests.

        Args:
            max_concurrent: Maximum concurrent requests (default from config)

        Raises:
            ConcurrencyLimitError: If limit exceeded

        Usage:
            with budget_guard.track_concurrent_requests():
                # Make API call
                pass
        """
        if max_concurrent is None:
            max_concurrent = self.get_config("max_concurrent_ai_requests", 20)

        key = "concurrent_ai_requests"
        request_id = str(uuid.uuid4())

        try:
            # Increment counter
            current = self.redis.incr(key)

            if current > max_concurrent:
                self.redis.decr(key)
                raise ConcurrencyLimitError(
                    f"Concurrent request limit exceeded: {current}/{max_concurrent}"
                )

            # Add to set with expiration (cleanup in case of crashes)
            self.redis.sadd(f"{key}:active", request_id)
            self.redis.expire(f"{key}:active", 300)  # 5 minute timeout

            yield

        finally:
            # Decrement counter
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
        metadata: Optional[Dict[str, Any]] = None,
    ) -> APIUsage:
        """
        Log API usage to database.

        Args:
            user_id: User ID
            endpoint: API endpoint called
            api_provider: API provider
            api_operation: Operation type
            model_used: Model name
            prompt_tokens: Input tokens
            completion_tokens: Output tokens
            estimated_cost: Estimated cost
            status: Usage status
            error_message: Error message if failed
            response_time_ms: Response time in milliseconds
            metadata: Additional metadata

        Returns:
            Created APIUsage record
        """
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
            f"API usage logged: user={user_id}, provider={api_provider}, "
            f"operation={api_operation}, cost=${estimated_cost:.6f}, status={status}"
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
        """
        Context manager for guarding API calls with budget enforcement.

        This is the main entry point for protecting API calls.

        Args:
            user_id: User ID
            endpoint: API endpoint
            api_provider: API provider
            api_operation: Operation type
            model: Model name
            prompt_text: Prompt text for token estimation
            max_completion_tokens: Maximum completion tokens
            **kwargs: Additional parameters for cost estimation

        Raises:
            APIDisabledError: If API is disabled
            BudgetExceededError: If budget limit exceeded
            ConcurrencyLimitError: If concurrent limit exceeded

        Usage:
            with budget_guard.guard_api_call(
                user_id=user_id,
                endpoint="/study/query",
                api_provider="openai",
                api_operation="chat_completion",
                model="gpt-4",
                prompt_text=prompt,
            ) as guard:
                response = openai.chat.completions.create(...)
                guard.set_actual_tokens(
                    prompt_tokens=response.usage.prompt_tokens,
                    completion_tokens=response.usage.completion_tokens
                )
        """
        start_time = time.time()

        # Check kill switch
        self.check_kill_switch("ai_api")
        if api_provider == APIProvider.OPENAI.value:
            if api_operation == APIOperation.EMBEDDING.value:
                self.check_kill_switch("embedding_api")
            else:
                self.check_kill_switch("llm_api")

        # Estimate tokens and cost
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

        # Check budget
        allowed, reason = self.check_budget(user_id, estimated_cost)
        if not allowed:
            # Log blocked request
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

        # Track concurrency
        with self.track_concurrent_requests():
            # Create guard context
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

                # Log successful usage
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
                # Log failed usage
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


class APICallGuard:
    """Context object for API call guard."""

    def __init__(
        self,
        budget_guard: BudgetGuardService,
        user_id: UUID,
        endpoint: str,
        api_provider: str,
        api_operation: str,
        model: str,
        estimated_prompt_tokens: int,
        estimated_completion_tokens: int,
        estimated_cost: Decimal,
        start_time: float,
    ):
        self.budget_guard = budget_guard
        self.user_id = user_id
        self.endpoint = endpoint
        self.api_provider = api_provider
        self.api_operation = api_operation
        self.model = model
        self.estimated_prompt_tokens = estimated_prompt_tokens
        self.estimated_completion_tokens = estimated_completion_tokens
        self.estimated_cost = estimated_cost
        self.start_time = start_time

        self.actual_prompt_tokens: Optional[int] = None
        self.actual_completion_tokens: Optional[int] = None
        self.actual_cost: Optional[Decimal] = None
        self.metadata: Dict[str, Any] = {}

    def set_actual_tokens(self, prompt_tokens: int, completion_tokens: int):
        """Set actual token counts from API response."""
        self.actual_prompt_tokens = prompt_tokens
        self.actual_completion_tokens = completion_tokens
        self.actual_cost = self.budget_guard.estimate_cost(
            api_provider=self.api_provider,
            api_operation=self.api_operation,
            model=self.model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )

    def add_metadata(self, key: str, value: Any):
        """Add metadata to the usage log."""
        self.metadata[key] = value


def get_budget_guard(db: Session) -> BudgetGuardService:
    """Get budget guard service instance."""
    return BudgetGuardService(db=db)
