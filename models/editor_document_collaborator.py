"""EditorDocumentCollaborator model for Google Docs-style sharing on StudyDocs."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import Column, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from models.database import Base


class EditorDocumentCollaborator(Base):
    """
    Per-user permission grant on an editor document.

    Supports 'viewer' and 'editor' permission levels, validated at the application
    level (not a DB enum — easier to migrate). The unique constraint on (doc_id,
    user_id) prevents duplicate grants for the same user on the same document.
    invited_by_user_id is SET NULL on user deletion so the audit record is kept.
    """

    __tablename__ = "editor_document_collaborators"

    __table_args__ = (
        UniqueConstraint("doc_id", "user_id", name="uq_editor_doc_collaborators_doc_user"),
    )

    collaborator_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    doc_id = Column(
        UUID(as_uuid=True),
        ForeignKey("editor_documents.doc_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # permission values: 'viewer' | 'editor' — validated at application level (not a DB enum)
    permission = Column(String(20), nullable=False, default="editor")
    invited_by_user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.user_id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    # Relationships
    doc = relationship("EditorDocument", back_populates="collaborators")
    user = relationship(
        "User",
        foreign_keys=[user_id],
        back_populates="editor_doc_collaborations",
    )
    invited_by = relationship(
        "User",
        foreign_keys=[invited_by_user_id],
        overlaps="editor_doc_collaborations",
    )

    def __repr__(self) -> str:
        return (
            f"<EditorDocumentCollaborator(collaborator_id={self.collaborator_id}, "
            f"doc_id={self.doc_id}, user_id={self.user_id}, "
            f"permission={self.permission!r})>"
        )
