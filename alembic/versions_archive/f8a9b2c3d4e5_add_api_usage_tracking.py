"""add api usage tracking

Revision ID: f8a9b2c3d4e5
Revises: e7f3c991b53f
Create Date: 2026-03-12 00:00:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

from alembic import op

# revision identifiers, used by Alembic.
revision = "f8a9b2c3d4e5"
down_revision = "d957ece0d55f"
branch_labels = None
depends_on = None


def upgrade():
    # Create api_usage table for tracking all API calls and costs
    op.create_table(
        "api_usage",
        sa.Column("usage_id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            UUID(as_uuid=True),
            sa.ForeignKey("users.user_id"),
            nullable=False,
            index=True,
        ),
        sa.Column("request_id", sa.String(64), nullable=False, unique=True, index=True),
        sa.Column("endpoint", sa.String(255), nullable=False, index=True),
        sa.Column(
            "api_provider", sa.String(50), nullable=False, index=True
        ),  # 'openai', 'aws_textract', 'aws_transcribe'
        sa.Column(
            "api_operation", sa.String(100), nullable=False
        ),  # 'embedding', 'chat_completion', 'ocr', 'transcription'
        sa.Column(
            "model_used", sa.String(100), nullable=True
        ),  # 'gpt-4', 'text-embedding-ada-002', etc.
        sa.Column("prompt_tokens", sa.Integer, nullable=True),
        sa.Column("completion_tokens", sa.Integer, nullable=True),
        sa.Column("total_tokens", sa.Integer, nullable=True),
        sa.Column("estimated_cost_usd", sa.Numeric(10, 6), nullable=False),  # Cost in USD
        sa.Column("actual_cost_usd", sa.Numeric(10, 6), nullable=True),  # Actual cost if available
        sa.Column("request_metadata", JSONB, nullable=True),  # Additional metadata
        sa.Column(
            "created_at", sa.DateTime, nullable=False, server_default=sa.text("NOW()"), index=True
        ),
        sa.Column("response_time_ms", sa.Integer, nullable=True),  # Response time in milliseconds
        sa.Column(
            "status", sa.String(20), nullable=False, default="success"
        ),  # 'success', 'failed', 'blocked'
        sa.Column("error_message", sa.Text, nullable=True),
    )

    # Create index for date-based queries (daily/monthly aggregations)
    op.create_index(
        "idx_api_usage_user_date", "api_usage", ["user_id", sa.text("DATE(created_at)")]
    )

    # Create index for cost aggregations
    op.create_index(
        "idx_api_usage_provider_date", "api_usage", ["api_provider", sa.text("DATE(created_at)")]
    )

    # Create budget_limits table for per-user and global budget enforcement
    op.create_table(
        "budget_limits",
        sa.Column("limit_id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id", UUID(as_uuid=True), sa.ForeignKey("users.user_id"), nullable=True, index=True
        ),  # NULL for global limits
        sa.Column("limit_type", sa.String(20), nullable=False),  # 'daily', 'monthly', 'per_request'
        sa.Column("limit_scope", sa.String(20), nullable=False),  # 'user', 'global'
        sa.Column("limit_amount_usd", sa.Numeric(10, 2), nullable=False),
        sa.Column("current_usage_usd", sa.Numeric(10, 2), nullable=False, default=0),
        sa.Column("reset_at", sa.DateTime, nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.text("NOW()")),
        sa.Column("updated_at", sa.DateTime, nullable=False, server_default=sa.text("NOW()")),
    )

    # Create unique constraint for user + limit_type
    op.create_index(
        "idx_budget_limits_user_type", "budget_limits", ["user_id", "limit_type"], unique=True
    )

    # Create system_config table for kill switch and feature flags
    op.create_table(
        "system_config",
        sa.Column("config_key", sa.String(100), primary_key=True),
        sa.Column("config_value", sa.String(500), nullable=False),
        sa.Column("config_type", sa.String(20), nullable=False),  # 'boolean', 'string', 'number'
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("updated_at", sa.DateTime, nullable=False, server_default=sa.text("NOW()")),
        sa.Column("updated_by", sa.String(100), nullable=True),
    )

    # Insert default system config values
    op.execute(
        """
        INSERT INTO system_config (config_key, config_value, config_type, description) VALUES
        ('ai_api_enabled', 'true', 'boolean', 'Global kill switch for all AI API calls'),
        ('embedding_api_enabled', 'true', 'boolean', 'Enable/disable embedding API calls'),
        ('llm_api_enabled', 'true', 'boolean', 'Enable/disable LLM API calls'),
        ('aws_textract_enabled', 'true', 'boolean', 'Enable/disable AWS Textract'),
        ('aws_transcribe_enabled', 'true', 'boolean', 'Enable/disable AWS Transcribe'),
        ('flashcard_generation_enabled', 'true', 'boolean', 'Enable/disable automatic flashcard generation'),
        ('max_concurrent_ai_requests', '20', 'number', 'Maximum concurrent AI API requests'),
        ('app_monthly_budget_usd', '10000', 'number', 'Monthly budget limit for entire application'),
        ('user_daily_budget_usd', '50', 'number', 'Daily budget limit per user'),
        ('request_max_cost_usd', '1.0', 'number', 'Maximum cost per single request')
    """
    )


def downgrade():
    op.drop_table("system_config")
    op.drop_table("budget_limits")
    op.drop_index("idx_api_usage_provider_date")
    op.drop_index("idx_api_usage_user_date")
    op.drop_table("api_usage")
