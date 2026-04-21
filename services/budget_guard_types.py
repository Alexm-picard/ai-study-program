"""Shared types for the budget-guard service."""

from decimal import Decimal
from typing import Any, Optional
from uuid import UUID

# Pricing constants (USD per 1K tokens)
PRICING = {
    "gpt-4": {"input": 0.03, "output": 0.06},
    "gpt-3.5-turbo": {"input": 0.0015, "output": 0.002},
    "text-embedding-ada-002": {"input": 0.0001, "output": 0.0},
    "aws_textract": {"per_page": 0.0015},
    "aws_transcribe": {"per_minute": 0.024},
}


class BudgetExceededError(Exception):
    pass


class APIDisabledError(Exception):
    pass


class ConcurrencyLimitError(Exception):
    pass


class APICallGuard:
    """Context object returned by BudgetGuardService.guard_api_call."""

    def __init__(
        self,
        budget_guard,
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
        self.metadata: dict[str, Any] = {}

    def set_actual_tokens(self, prompt_tokens: int, completion_tokens: int) -> None:
        self.actual_prompt_tokens = prompt_tokens
        self.actual_completion_tokens = completion_tokens
        self.actual_cost = self.budget_guard.estimate_cost(
            api_provider=self.api_provider,
            api_operation=self.api_operation,
            model=self.model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )

    def add_metadata(self, key: str, value: Any) -> None:
        self.metadata[key] = value
