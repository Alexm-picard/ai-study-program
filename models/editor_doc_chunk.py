"""EditorDocChunk model — pgvector chunks for editor documents (StudyDocs)."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import Column, DateTime, ForeignKey, Integer, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from models.database import Base


class EditorDocChunk(Base):
    """Stores embedded text chunks derived from EditorDocument content for RAG search."""

    __tablename__ = "editor_doc_chunks"

    chunk_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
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
    content = Column(Text, nullable=False)
    # embedding Vector(1024) — added via raw SQL migration (pgvector DDL not in SQLAlchemy column)
    chunk_index = Column(Integer, nullable=False)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    doc = relationship("EditorDocument", back_populates="chunks")
    user = relationship("User", back_populates="editor_doc_chunks")

    def __repr__(self) -> str:
        return f"<EditorDocChunk(chunk_id={self.chunk_id}, doc_id={self.doc_id}, index={self.chunk_index})>"
