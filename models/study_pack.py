"""Study Pack models for shared group streak feature."""

import secrets
import string
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import Column, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from models.database import Base


class StudyPack(Base):
    """A named study group whose members must all study daily to maintain a shared streak."""

    __tablename__ = "study_packs"

    pack_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    invite_code = Column(String(12), unique=True, nullable=False, index=True)
    owner_user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    current_streak = Column(Integer, nullable=False, default=0)
    longest_streak = Column(Integer, nullable=False, default=0)
    # The last calendar date on which ALL members completed a study activity.
    # Used by the streak calculation job to determine whether to increment or reset.
    last_active_date = Column(Date, nullable=True)

    # Relationships
    owner = relationship("User", foreign_keys=[owner_user_id], back_populates="owned_study_packs")
    memberships = relationship(
        "PackMembership",
        back_populates="pack",
        cascade="all, delete-orphan",
    )

    @staticmethod
    def generate_invite_code() -> str:
        """Return a random 8-character uppercase alphanumeric invite code."""
        alphabet = string.ascii_uppercase + string.digits
        return "".join(secrets.choice(alphabet) for _ in range(8))

    def __repr__(self) -> str:
        return (
            f"<StudyPack(pack_id={self.pack_id}, name={self.name!r}, streak={self.current_streak})>"
        )


class PackMembership(Base):
    """Join table recording which users belong to which study packs."""

    __tablename__ = "pack_memberships"

    __table_args__ = (UniqueConstraint("pack_id", "user_id", name="uq_pack_memberships_pack_user"),)

    membership_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    pack_id = Column(
        UUID(as_uuid=True),
        ForeignKey("study_packs.pack_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # role values: 'owner' | 'member' — validated at application level (not a DB enum)
    role = Column(String(20), nullable=False, default="member")
    joined_at = Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    # Relationships
    pack = relationship("StudyPack", back_populates="memberships")
    user = relationship("User", back_populates="pack_memberships")

    def __repr__(self) -> str:
        return f"<PackMembership(membership_id={self.membership_id}, pack_id={self.pack_id}, user_id={self.user_id}, role={self.role!r})>"
