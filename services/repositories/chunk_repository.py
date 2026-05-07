"""Repository for the Chunk aggregate (pgvector-backed RAG chunks)."""

from uuid import UUID

from sqlalchemy.orm import Session

from models.chunk import Chunk


class ChunkRepository:
    """Data-access boundary for Chunk rows. Vector search lives in
    ``services/vector_search.py``; this repo is for plain CRUD."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def list_for_document(self, document_id: UUID) -> list[Chunk]:
        """Return all chunks of a document in original order."""
        return (
            self._db.query(Chunk)
            .filter(Chunk.document_id == document_id)
            .order_by(Chunk.chunk_index.asc())
            .all()
        )

    def delete_for_document(self, document_id: UUID) -> int:
        """Delete every chunk for ``document_id``. Returns the number deleted."""
        deleted = (
            self._db.query(Chunk)
            .filter(Chunk.document_id == document_id)
            .delete(synchronize_session=False)
        )
        self._db.flush()
        return deleted

    def save(self, chunk: Chunk) -> Chunk:
        """Insert or update ``chunk`` and flush."""
        self._db.add(chunk)
        self._db.flush()
        return chunk
