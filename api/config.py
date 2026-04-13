"""Application configuration."""

import json

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEFAULT_SECRET_KEY = "change-this-in-production"


class Settings(BaseSettings):
    """Application settings."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"  # Ignore extra fields from .env
    )

    # Database (Supabase Postgres)
    # Use the pooler URL for the application (edge functions / serverless).
    # Must be set via DATABASE_URL env var — no hardcoded default to prevent
    # accidental credential exposure in source control.
    database_url: str = ""
    # Direct connection required for Alembic migrations (pooler doesn't support
    # the SET commands that Alembic uses during schema migrations).
    direct_database_url: str = ""
    database_read_replica_url: str = ""  # Optional read replica

    # Supabase
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_storage_bucket: str = "documents"

    # Redis (Upstash)
    redis_url: str = "redis://localhost:6379/0"

    # Clerk Authentication
    clerk_secret_key: str = ""
    clerk_publishable_key: str = ""
    clerk_jwks_url: str = ""  # e.g. https://your-app.clerk.accounts.dev/.well-known/jwks.json
    # Expected `iss` claim in Clerk JWTs — typically the Clerk Frontend API URL,
    # e.g. "https://your-app.clerk.accounts.dev".  Leave empty to skip issuer check.
    clerk_issuer: str = ""
    clerk_webhook_secret: str = ""
    # Optional: restrict token acceptance to a specific audience claim.
    # Set to your Clerk Frontend API URL (e.g. "https://your-app.clerk.accounts.dev")
    # when using a custom JWT template that includes an `aud` claim.
    clerk_jwt_audience: str = ""

    # Pinecone Vector DB
    pinecone_api_key: str = ""
    pinecone_index_name: str = "study-platform"
    pinecone_environment: str = ""  # e.g. us-east-1-aws

    # Upstash QStash (Queue)
    qstash_token: str = ""
    qstash_current_signing_key: str = ""
    qstash_next_signing_key: str = ""
    # Base host only — the SDK appends /v2/publish/ itself.
    # The Upstash dashboard shows the full path URL; strip it to avoid doubling.
    qstash_url: str = "https://qstash.upstash.io"

    # Resend Email
    resend_api_key: str = ""
    resend_from_email: str = "noreply@yourdomain.com"

    # PostHog Analytics
    posthog_api_key: str = ""
    posthog_host: str = "https://app.posthog.com"

    # Sentry Error Tracking
    sentry_dsn: str = Field("", alias="SENTRY_DSN_BACKEND", validation_alias="SENTRY_DSN_BACKEND")

    # Cloudflare Workers AI
    cloudflare_account_id: str = ""
    cloudflare_api_token: str = ""
    cloudflare_workers_ai_endpoint: str = (
        "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run"
    )

    # GitHub (support tickets)
    github_token: str = ""
    github_repo: str = ""  # e.g. "username/repo-name"

    # AWS (DynamoDB scheduler + SQS queue — free tier)
    aws_region: str = "us-east-1"
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    dynamodb_table_name: str = "flashcard_due_schedule"
    dynamodb_region: str = "us-east-1"
    sqs_queue_url: str = ""
    # "sqs" | "qstash" | "background"
    queue_backend: str = "background"

    # Google OAuth
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/oauth/google/callback"

    # Application
    environment: str = "development"
    secret_key: str = _DEFAULT_SECRET_KEY
    # Separate secret for the /internal/* endpoints — must not be the same
    # value as secret_key (which signs JWTs).  Set INTERNAL_API_SECRET in env.
    internal_api_secret: str = ""
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 30

    # Storage Limits
    free_tier_storage_limit: int = 104857600  # 100MB
    premium_tier_storage_limit: int = 10737418240  # 10GB

    # Rate Limiting
    rate_limit_per_minute: int = 100
    upload_rate_limit_per_hour: int = 10

    # CORS — accepts a comma-separated string or a JSON array string.
    # Example (comma-separated): ALLOWED_ORIGINS="https://app.example.com,https://www.example.com"
    # Example (JSON array):      ALLOWED_ORIGINS='["https://app.example.com"]'
    allowed_origins: list[str] = Field(default=["http://localhost:5173", "http://localhost:3000"])

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def parse_allowed_origins(cls, v: object) -> list[str]:
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("["):
                return json.loads(v)
            return [o.strip() for o in v.split(",") if o.strip()]
        return v  # type: ignore[return-value]

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        """Block startup with insecure defaults in non-development environments."""
        if self.environment == "development":
            return self
        if self.secret_key == _DEFAULT_SECRET_KEY:
            raise ValueError(
                "SECRET_KEY must be set to a secure random value in production. "
                'Generate one with: python -c "import secrets; print(secrets.token_hex(32))"'
            )
        if not self.internal_api_secret:
            raise ValueError(
                "INTERNAL_API_SECRET must be set in production. "
                'Generate one with: python -c "import secrets; print(secrets.token_hex(32))"'
            )
        if self.internal_api_secret == self.secret_key:
            raise ValueError("INTERNAL_API_SECRET must be different from SECRET_KEY.")
        if not self.database_url:
            raise ValueError("DATABASE_URL must be set in production")
        return self


settings = Settings()
