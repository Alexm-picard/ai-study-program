"""Pydantic request/response schemas for document endpoints."""

from datetime import datetime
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
    processed_at: datetime | None
    error_message: str | None
    drive_file_id: str | None = None

    model_config = ConfigDict(from_attributes=True)


class DocumentListResponse(BaseModel):
    """Document list response with dual-mode pagination.

    ``next_cursor`` is populated when the caller used keyset pagination
    (by supplying ``?cursor=...``). Clients on the legacy ``?page=``
    contract can ignore it. Clients that prefer keyset pagination pass the
    previous response's ``next_cursor`` back and eventually receive
    ``next_cursor=None`` when the end of the list is reached.
    """

    documents: list[DocumentStatusResponse]
    total: int
    page: int
    page_size: int
    next_cursor: str | None = None


class DocumentDeletionResponse(BaseModel):
    """Document deletion response."""

    message: str
    document_id: UUID
    deleted_at: datetime
    permanent_delete_at: datetime
    recovery_period_days: int


class ReprocessAckResponse(BaseModel):
    """Acknowledgment shape for the ``POST /{id}/reprocess`` endpoint."""

    message: str
    document_id: str


class DownloadUrlResponse(BaseModel):
    """Response shape for ``GET /{id}/download-url`` — short-lived signed URL."""

    signed_url: str
    file_type: str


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
