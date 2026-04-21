"""Repository for Chunk aggregate."""

from uuid import UUID

from sqlalchemy.orm import Session

from models.chunk import Chunk


class ChunkRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def list_for_document(self, document_id: UUID) -> list[Chunk]:
        return (
            self._db.query(Chunk)
            .filter(Chunk.document_id == document_id)
            .order_by(Chunk.chunk_index.asc())
            .all()
        )

    def delete_for_document(self, document_id: UUID) -> int:
        deleted = (
            self._db.query(Chunk)
            .filter(Chunk.document_id == document_id)
            .delete(synchronize_session=False)
        )
        self._db.flush()
        return deleted

    def save(self, chunk: Chunk) -> Chunk:
        self._db.add(chunk)
        self._db.flush()
        return chunk
