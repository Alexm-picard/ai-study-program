"""Chunk model with pgvector embedding column for similarity search."""

from datetime import datetime
from uuid import uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import Column, Integer, DateTime, ForeignKey, Text, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from models.database import Base


class Chunk(Base):
    """Chunk model for document segments. Embeddings are stored in the embedding column (pgvector)."""

    __tablename__ = "chunks"

    chunk_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    document_id = Column(
        UUID(as_uuid=True), ForeignKey("documents.document_id"), nullable=False, index=True
    )
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.user_id"), nullable=False, index=True)
    content = Column(Text, nullable=False)
    embedding = Column(Vector(1024), nullable=True)
    chunk_index = Column(Integer, nullable=False)
    token_count = Column(Integer, nullable=False, default=0)
    chunk_metadata = Column(
        JSON, nullable=True
    )  # Stores ChunkMetadata as JSON (renamed to avoid SQLAlchemy conflict)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    # Relationships
    document = relationship("Document", back_populates="chunks")
    user = relationship("User", back_populates="chunks")

    def __repr__(self):
        return f"<Chunk(chunk_id={self.chunk_id}, document_id={self.document_id}, index={self.chunk_index})>"
