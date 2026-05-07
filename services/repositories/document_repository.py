"""Repository for the Document aggregate.

Wraps the SQLAlchemy queries used by document upload, list, and CRUD
endpoints so the route handlers can stay free of ORM specifics.
"""

from uuid import UUID

from sqlalchemy.orm import Session

from models.document import Document


class DocumentRepository:
    """Data-access boundary for Document rows."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_id(self, document_id: UUID, user_id: UUID) -> Document | None:
        """Return the user's document by id, or None if not found / not owned."""
        return (
            self._db.query(Document)
            .filter(Document.document_id == document_id, Document.user_id == user_id)
            .first()
        )

    def list_for_user(self, user_id: UUID, limit: int = 100, offset: int = 0) -> list[Document]:
        """Return up to ``limit`` of the user's documents, newest-first."""
        return (
            self._db.query(Document)
            .filter(Document.user_id == user_id)
            .order_by(Document.created_at.desc())
            .limit(limit)
            .offset(offset)
            .all()
        )

    def count_for_user(self, user_id: UUID) -> int:
        """Return the total document count for ``user_id`` (ignores soft-delete)."""
        return self._db.query(Document).filter(Document.user_id == user_id).count()

    def save(self, document: Document) -> Document:
        """Insert or update ``document`` in the current session and flush."""
        self._db.add(document)
        self._db.flush()
        return document

    def delete(self, document: Document) -> None:
        """Hard-delete ``document``. Soft-delete callers update ``deleted_at`` instead."""
        self._db.delete(document)
        self._db.flush()
