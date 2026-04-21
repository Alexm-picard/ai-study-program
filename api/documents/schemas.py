"""Pydantic request/response schemas for document endpoints."""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from models.document import FileType, ProcessingStatus


class DocumentUploadResponse(BaseModel):
    """Document upload response."""

    document_id: UUID
    status: ProcessingStatus
    storage_uri: str
    estimated_processing_time: int  # seconds


class DocumentStatusResponse(BaseModel):
    """Document status response."""

    document_id: UUID
    title: str
    file_type: FileType
    file_size: int
    processing_status: ProcessingStatus
    total_chunks: int
    created_at: datetime
    processed_at: Optional[datetime]
    error_message: Optional[str]
    drive_file_id: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class DocumentListResponse(BaseModel):
    """Document list response with pagination."""

    documents: list[DocumentStatusResponse]
    total: int
    page: int
    page_size: int


class DocumentDeletionResponse(BaseModel):
    """Document deletion response."""

    message: str
    document_id: UUID
    deleted_at: datetime
    permanent_delete_at: datetime
    recovery_period_days: int


class DocumentRecoveryResponse(BaseModel):
    """Document recovery response."""

    message: str
    document_id: UUID
    title: str
    chunks_restored: int


class ChunkItem(BaseModel):
    chunk_id: str
    content: str
    chunk_index: int


class DocumentChunksResponse(BaseModel):
    document_id: str
    document_title: str
    chunks: list[ChunkItem]
