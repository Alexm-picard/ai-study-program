"""Document model."""

from datetime import datetime, timezone
from enum import Enum as PyEnum
from uuid import uuid4

from sqlalchemy import Column, DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from models.database import Base


class FileType(str, PyEnum):
    """Supported file types."""

    PDF = "PDF"
    IMAGE = "IMAGE"
    AUDIO = "AUDIO"
    TEXT = "TEXT"
    DOCX = "DOCX"


class ProcessingStatus(str, PyEnum):
    """Document processing status."""

    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class ChunkingStrategy(str, PyEnum):
    """Text chunking strategies."""

    FIXED_SIZE = "FIXED_SIZE"
    SLIDING_WINDOW = "SLIDING_WINDOW"
    SEMANTIC_PARAGRAPH = "SEMANTIC_PARAGRAPH"
    SEMANTIC_EMBEDDING = "SEMANTIC_EMBEDDING"


class Document(Base):
    """Document model for uploaded study materials."""

    __tablename__ = "documents"

    document_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.user_id"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    file_type = Column(Enum(FileType), nullable=False)
    storage_uri = Column(String(512), nullable=False)
    file_size = Column(Integer, nullable=False)
    processing_status = Column(
        Enum(ProcessingStatus), nullable=False, default=ProcessingStatus.PENDING, index=True
    )
    chunking_strategy = Column(
        Enum(ChunkingStrategy), nullable=False, default=ChunkingStrategy.FIXED_SIZE
    )
    total_chunks = Column(Integer, nullable=False, default=0)
    retry_count = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    processed_at = Column(DateTime, nullable=True)
    error_message = Column(Text, nullable=True)
    deleted_at = Column(DateTime, nullable=True, index=True)  # Soft delete timestamp
    permanent_delete_at = Column(DateTime, nullable=True)  # When to permanently delete
    file_hash = Column(
        String(64), nullable=True, index=True
    )  # SHA-256 hex digest for duplicate detection

    # Google Drive import source (set when imported from Drive; None for device uploads)
    drive_file_id = Column(String(256), nullable=True, index=True)

    # Preview generation fields
    preview_status = Column(String(20), nullable=False, default="pending", server_default="pending")
    preview_type = Column(String(20), nullable=True)  # "image" | "html" | "text" | "audio"
    preview_data = Column(JSONB, nullable=True)  # Full preview result as JSON

    # Relationships
    user = relationship("User", back_populates="documents")
    chunks = relationship("Chunk", back_populates="document", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Document(document_id={self.document_id}, title={self.title}, status={self.processing_status})>"
