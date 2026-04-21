"""Repository for Document aggregate."""

from uuid import UUID

from sqlalchemy.orm import Session

from models.document import Document


class DocumentRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_id(self, document_id: UUID, user_id: UUID) -> Document | None:
        return (
            self._db.query(Document)
            .filter(Document.document_id == document_id, Document.user_id == user_id)
            .first()
        )

    def list_for_user(self, user_id: UUID, limit: int = 100, offset: int = 0) -> list[Document]:
        return (
            self._db.query(Document)
            .filter(Document.user_id == user_id)
            .order_by(Document.created_at.desc())
            .limit(limit)
            .offset(offset)
            .all()
        )

    def count_for_user(self, user_id: UUID) -> int:
        return self._db.query(Document).filter(Document.user_id == user_id).count()

    def save(self, document: Document) -> Document:
        self._db.add(document)
        self._db.flush()
        return document

    def delete(self, document: Document) -> None:
        self._db.delete(document)
        self._db.flush()
