"""EditorDocument model for the StudyDocs in-app writing workspace."""

from datetime import datetime
from uuid import uuid4

from sqlalchemy import Column, String, Integer, DateTime, Text, ForeignKey, LargeBinary
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from models.database import Base


class EditorDocument(Base):
    """
    A native editable document created inside StudyForesight.

    Distinct from the Document model (which represents uploaded files).
    content_json stores the Tiptap ProseMirror JSON document tree.
    content_text is a plain-text projection used for search and RAG indexing.
    """

    __tablename__ = "editor_documents"

    doc_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title = Column(String(200), nullable=False, default="Untitled")
    # Tiptap ProseMirror JSON document state
    content_json = Column(JSONB, nullable=False, default=dict)
    # Plain-text projection of the document (for search and RAG)
    content_text = Column(Text, nullable=False, default="")
    word_count = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    # Soft delete — mirrors Document model pattern
    deleted_at = Column(DateTime, nullable=True)
    # Binary Yjs document state for re-hydrating collaboration rooms
    yjs_state = Column(LargeBinary, nullable=True)
    # Shareable "anyone with link" access token
    share_token = Column(String(64), unique=True, nullable=True, index=True)

    # Relationships
    user = relationship("User", back_populates="editor_documents")
    collaborators = relationship(
        "EditorDocumentCollaborator",
        back_populates="doc",
        cascade="all, delete-orphan",
    )
    chunks = relationship(
        "EditorDocChunk",
        back_populates="doc",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return (
            f"<EditorDocument(doc_id={self.doc_id}, title={self.title!r}, "
            f"user_id={self.user_id})>"
        )
