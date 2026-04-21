"""
Secrets management module for the AI Study Platform.

This module provides secure access to secrets and environment variables.
All secrets are read from environment variables (set via .env locally,
or via Vercel / Render environment config in production).

AWS Secrets Manager has been removed as part of the migration to the
Supabase / Clerk / Pinecone / Upstash stack.
"""

import os
from functools import lru_cache
from typing import Optional

from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


class SecretsManager:
    """Manages application secrets from environment variables."""

    def __init__(self) -> None:
        self.environment = os.getenv("ENVIRONMENT", "development")
        self._secrets_cache: dict[str, Optional[str]] = {}

    def get_secret(self, secret_name: str, default: Optional[str] = None) -> Optional[str]:
        """
        Retrieve a secret from environment variables.

        Args:
            secret_name: Name of the environment variable
            default: Default value if not found

        Returns:
            Secret value or default if not found
        """
        if secret_name in self._secrets_cache:
            return self._secrets_cache[secret_name]

        value: Optional[str] = os.getenv(secret_name, default)
        self._secrets_cache[secret_name] = value
        return value

    def get_database_url(self) -> str:
        """Get database connection URL. Must be set via DATABASE_URL env var."""
        url = self.get_secret("DATABASE_URL", "")
        if not url and self.environment == "production":
            raise ValueError("DATABASE_URL must be set in production")
        return url or ""

    def get_redis_url(self) -> str:
        """Get Redis connection URL."""
        return (
            self.get_secret("REDIS_URL", "redis://localhost:6379/0") or "redis://localhost:6379/0"
        )

    def get_secret_key(self) -> str:
        """Get application secret key for JWT signing."""
        secret_key = self.get_secret("SECRET_KEY")
        if not secret_key or secret_key == "your-secret-key-here-change-in-production":
            if self.environment == "production":
                raise ValueError("SECRET_KEY must be set in production")
            # Generate a random key for development
            import secrets

            return secrets.token_urlsafe(32)
        return secret_key or ""

    def get_redis_config(self) -> dict:
        """Get Redis configuration."""
        use_cluster = (self.get_secret("REDIS_USE_CLUSTER", "false") or "false").lower() == "true"

        if use_cluster:
            cluster_nodes_str = self.get_secret(
                "REDIS_CLUSTER_NODES", "localhost:7001,localhost:7002,localhost:7003"
            )
            cluster_nodes = []
            for node in (cluster_nodes_str or "").split(","):
                host, port = node.strip().split(":")
                cluster_nodes.append({"host": host, "port": int(port)})
            return {
                "use_cluster": True,
                "cluster_nodes": cluster_nodes,
            }
        else:
            return {
                "use_cluster": False,
                "url": self.get_redis_url(),
            }


# Singleton instance
@lru_cache
def get_secrets_manager() -> SecretsManager:
    """Get singleton instance of SecretsManager."""
    return SecretsManager()
