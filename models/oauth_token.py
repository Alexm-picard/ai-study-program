"""OAuth token model — generic scaffold for storing encrypted third-party
OAuth access/refresh tokens. No active provider as of 2026-05-08; kept for
future integrations (e.g. Notion, Dropbox) so a new provider can reuse the
encrypted-at-rest token storage and the User.oauth_tokens relationship.
"""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import Column, DateTime, ForeignKey, LargeBinary, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from models.database import Base


class OAuthToken(Base):
    """OAuth token model for storing encrypted access and refresh tokens."""

    __tablename__ = "oauth_tokens"

    token_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.user_id"), nullable=False, index=True)
    provider = Column(String(50), nullable=False)  # e.g., "notion", "dropbox"
    encrypted_access_token = Column(LargeBinary, nullable=False)
    encrypted_refresh_token = Column(LargeBinary, nullable=True)
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # Relationships
    user = relationship("User", back_populates="oauth_tokens")

    def __repr__(self):
        return f"<OAuthToken(token_id={self.token_id}, user_id={self.user_id}, provider={self.provider})>"
