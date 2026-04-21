"""User model."""

from datetime import datetime, timezone
from enum import Enum as PyEnum
from uuid import uuid4

from sqlalchemy import Column, DateTime, Enum, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from models.database import Base


class SubscriptionTier(str, PyEnum):
    """User subscription tiers."""

    FREE = "FREE"
    PREMIUM = "PREMIUM"
    ENTERPRISE = "ENTERPRISE"


class User(Base):
    """User model for authentication and subscription management."""

    __tablename__ = "users"

    user_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    # Clerk user IDs (e.g. "user_2abc123") are opaque strings — auth lookups use this column.
    clerk_user_id = Column(String(255), nullable=True, unique=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    subscription_tier = Column(
        Enum(SubscriptionTier), nullable=False, default=SubscriptionTier.FREE
    )
    storage_used = Column(Integer, nullable=False, default=0)
    storage_limit = Column(Integer, nullable=False, default=104857600)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    last_login_at = Column(DateTime, nullable=True)
    deleted_at = Column(DateTime, nullable=True, index=True)  # Soft delete timestamp
    permanent_delete_at = Column(DateTime, nullable=True)  # When to permanently delete

    # Relationships — lazy="raise" on large collections catches accidental N+1 at dev time.
    # Any handler that needs these must use joinedload() / selectinload() explicitly.
    documents = relationship(
        "Document", back_populates="user", cascade="all, delete-orphan", lazy="raise"
    )
    chunks = relationship(
        "Chunk", back_populates="user", cascade="all, delete-orphan", lazy="raise"
    )
    study_sessions = relationship(
        "StudySession", back_populates="user", cascade="all, delete-orphan", lazy="raise"
    )
    oauth_tokens = relationship(
        "OAuthToken", back_populates="user", cascade="all, delete-orphan", lazy="raise"
    )
    api_usage = relationship(
        "APIUsage", back_populates="user", cascade="all, delete-orphan", lazy="raise"
    )
    budget_limits = relationship(
        "BudgetLimit", back_populates="user", cascade="all, delete-orphan", lazy="raise"
    )
    flashcards = relationship(
        "Flashcard", back_populates="user", cascade="all, delete-orphan", lazy="raise"
    )
    chat_sessions = relationship(
        "ChatSession", back_populates="user", cascade="all, delete-orphan", lazy="raise"
    )
    preferences = relationship(
        "UserPreferences", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    owned_study_packs = relationship(
        "StudyPack",
        foreign_keys="StudyPack.owner_user_id",
        back_populates="owner",
        cascade="all, delete-orphan",
        lazy="raise",
    )
    pack_memberships = relationship(
        "PackMembership", back_populates="user", cascade="all, delete-orphan", lazy="raise"
    )
    editor_documents = relationship(
        "EditorDocument", back_populates="user", cascade="all, delete-orphan", lazy="raise"
    )
    editor_doc_collaborations = relationship(
        "EditorDocumentCollaborator",
        foreign_keys="EditorDocumentCollaborator.user_id",
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="raise",
    )
    editor_doc_chunks = relationship(
        "EditorDocChunk", back_populates="user", cascade="all, delete-orphan", lazy="raise"
    )

    def __repr__(self):
        return f"<User(user_id={self.user_id}, email={self.email}, tier={self.subscription_tier})>"
