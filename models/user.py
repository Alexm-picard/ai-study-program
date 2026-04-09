"""User model."""

from datetime import datetime
from enum import Enum as PyEnum
from uuid import uuid4

from sqlalchemy import Column, String, Integer, DateTime, Enum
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

    # FIX: Removed password_hash — column was dropped by migration
    # g9h0i1j2k3l4_remove_password_hash_clerk_auth.py. Clerk owns auth state.
    # Keeping it here caused SQLAlchemy to include it in INSERT statements,
    # which would raise ProgrammingError once migrations are applied.
    user_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    # FIX: Added clerk_user_id — Clerk user IDs (e.g. "user_2abc123") are opaque
    # strings and cannot be stored in the UUID user_id column. Auth lookups must
    # use this column. See migration k4l5m6n7o8p9_add_clerk_user_id_to_users.py.
    clerk_user_id = Column(String(255), nullable=True, unique=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    subscription_tier = Column(
        Enum(SubscriptionTier), nullable=False, default=SubscriptionTier.FREE
    )
    storage_used = Column(Integer, nullable=False, default=0)
    # FIX: Added default=104857600 (100 MB free tier limit) so rows can be
    # inserted without explicitly supplying storage_limit every time.
    storage_limit = Column(Integer, nullable=False, default=104857600)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    last_login_at = Column(DateTime, nullable=True)
    deleted_at = Column(DateTime, nullable=True, index=True)  # Soft delete timestamp
    permanent_delete_at = Column(DateTime, nullable=True)  # When to permanently delete

    # Relationships
    documents = relationship("Document", back_populates="user", cascade="all, delete-orphan")
    chunks = relationship("Chunk", back_populates="user", cascade="all, delete-orphan")
    study_sessions = relationship(
        "StudySession", back_populates="user", cascade="all, delete-orphan"
    )
    oauth_tokens = relationship("OAuthToken", back_populates="user", cascade="all, delete-orphan")
    api_usage = relationship("APIUsage", back_populates="user", cascade="all, delete-orphan")
    budget_limits = relationship("BudgetLimit", back_populates="user", cascade="all, delete-orphan")
    # Added when Flashcard.user_id was migrated to a proper UUID FK
    flashcards = relationship("Flashcard", back_populates="user", cascade="all, delete-orphan")
    chat_sessions = relationship("ChatSession", back_populates="user", cascade="all, delete-orphan")
    preferences = relationship(
        "UserPreferences", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    owned_study_packs = relationship(
        "StudyPack",
        foreign_keys="StudyPack.owner_user_id",
        back_populates="owner",
        cascade="all, delete-orphan",
    )
    pack_memberships = relationship(
        "PackMembership", back_populates="user", cascade="all, delete-orphan"
    )
    editor_documents = relationship(
        "EditorDocument", back_populates="user", cascade="all, delete-orphan"
    )
    editor_doc_collaborations = relationship(
        "EditorDocumentCollaborator",
        foreign_keys="EditorDocumentCollaborator.user_id",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    editor_doc_chunks = relationship(
        "EditorDocChunk", back_populates="user", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<User(user_id={self.user_id}, email={self.email}, tier={self.subscription_tier})>"
