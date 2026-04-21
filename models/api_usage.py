"""API usage tracking models."""

from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum as PyEnum
from uuid import uuid4

from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from models.database import Base


class APIProvider(str, PyEnum):
    """API providers."""

    OPENAI = "openai"
    AWS_TEXTRACT = "aws_textract"
    AWS_TRANSCRIBE = "aws_transcribe"


class APIOperation(str, PyEnum):
    """API operations."""

    EMBEDDING = "embedding"
    CHAT_COMPLETION = "chat_completion"
    FLASHCARD_GENERATION = "flashcard_generation"
    OCR = "ocr"
    TRANSCRIPTION = "transcription"


class UsageStatus(str, PyEnum):
    """Usage status."""

    SUCCESS = "success"
    FAILED = "failed"
    BLOCKED = "blocked"


class APIUsage(Base):
    """API usage tracking for cost monitoring."""

    __tablename__ = "api_usage"

    usage_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.user_id"), nullable=False, index=True)
    request_id = Column(String(64), nullable=False, unique=True, index=True)
    endpoint = Column(String(255), nullable=False, index=True)
    api_provider = Column(String(50), nullable=False, index=True)
    api_operation = Column(String(100), nullable=False)
    model_used = Column(String(100), nullable=True)
    prompt_tokens = Column(Integer, nullable=True)
    completion_tokens = Column(Integer, nullable=True)
    total_tokens = Column(Integer, nullable=True)
    estimated_cost_usd = Column(Numeric(10, 6), nullable=False)
    actual_cost_usd = Column(Numeric(10, 6), nullable=True)
    request_metadata = Column(JSONB, nullable=True)
    created_at = Column(
        DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), index=True
    )
    response_time_ms = Column(Integer, nullable=True)
    status = Column(String(20), nullable=False, default=UsageStatus.SUCCESS.value)
    error_message = Column(Text, nullable=True)

    # Relationships
    user = relationship("User", back_populates="api_usage")

    # Indexes
    __table_args__ = (
        Index("idx_api_usage_user_date", "user_id", "created_at"),
        Index("idx_api_usage_provider_date", "api_provider", "created_at"),
    )

    def __repr__(self):
        return f"<APIUsage(usage_id={self.usage_id}, user_id={self.user_id}, provider={self.api_provider}, cost=${self.estimated_cost_usd})>"


class LimitType(str, PyEnum):
    """Budget limit types."""

    DAILY = "daily"
    MONTHLY = "monthly"
    PER_REQUEST = "per_request"


class LimitScope(str, PyEnum):
    """Budget limit scopes."""

    USER = "user"
    GLOBAL = "global"


class BudgetLimit(Base):
    """Budget limits for cost enforcement."""

    __tablename__ = "budget_limits"

    limit_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.user_id"), nullable=True, index=True)
    limit_type = Column(String(20), nullable=False)
    limit_scope = Column(String(20), nullable=False)
    limit_amount_usd = Column(Numeric(10, 2), nullable=False)
    current_usage_usd = Column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    reset_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # Relationships
    user = relationship("User", back_populates="budget_limits")

    # Indexes
    __table_args__ = (Index("idx_budget_limits_user_type", "user_id", "limit_type", unique=True),)

    def __repr__(self):
        return f"<BudgetLimit(limit_id={self.limit_id}, scope={self.limit_scope}, type={self.limit_type}, limit=${self.limit_amount_usd})>"


class ConfigType(str, PyEnum):
    """System config types."""

    BOOLEAN = "boolean"
    STRING = "string"
    NUMBER = "number"


class SystemConfig(Base):
    """System configuration for feature flags and kill switches."""

    __tablename__ = "system_config"

    config_key = Column(String(100), primary_key=True)
    config_value = Column(String(500), nullable=False)
    config_type = Column(String(20), nullable=False)
    description = Column(Text, nullable=True)
    updated_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
    updated_by = Column(String(100), nullable=True)

    def __repr__(self):
        return f"<SystemConfig(key={self.config_key}, value={self.config_value})>"

    def get_value(self):
        """Get typed value based on config_type."""
        if self.config_type == ConfigType.BOOLEAN.value:
            return self.config_value.lower() in ("true", "1", "yes")
        elif self.config_type == ConfigType.NUMBER.value:
            try:
                if "." in self.config_value:
                    return float(self.config_value)
                return int(self.config_value)
            except ValueError:
                return 0
        return self.config_value
