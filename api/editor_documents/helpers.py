"""Shared access helpers for editor documents."""

from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from api.editor_documents.schemas import CollaboratorOut, EditorDocOut, EditorDocSummary
from models.database import rls_bypass
from models.editor_document import EditorDocument
from models.editor_document_collaborator import EditorDocumentCollaborator
from models.user import User


def get_doc_with_access(
    doc_id: UUID,
    current_user: User,
    db: Session,
    require_write: bool = False,
) -> tuple[EditorDocument, str]:
    doc = (
        db.query(EditorDocument)
        .filter(EditorDocument.doc_id == doc_id, EditorDocument.deleted_at.is_(None))
        .first()
    )
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    if doc.user_id == current_user.user_id:
        return doc, "owner"

    collab = (
        db.query(EditorDocumentCollaborator)
        .filter(
            EditorDocumentCollaborator.doc_id == doc_id,
            EditorDocumentCollaborator.user_id == current_user.user_id,
        )
        .first()
    )
    if not collab:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    if require_write and collab.permission == "viewer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You have viewer access — editing is not allowed",
        )
    return doc, collab.permission


def serialize_collaborators(doc: EditorDocument, db: Session) -> list[CollaboratorOut]:
    doc_id = doc.doc_id
    # Reads other users' emails; callers have already checked document access.
    with rls_bypass(db):
        collabs = (
            db.query(EditorDocumentCollaborator, User)
            .join(User, EditorDocumentCollaborator.user_id == User.user_id)
            .filter(EditorDocumentCollaborator.doc_id == doc_id)
            .all()
        )
    return [
        CollaboratorOut(
            collaborator_id=str(c.collaborator_id),
            user_id=str(c.user_id),
            email=u.email,
            permission=c.permission,
            created_at=c.created_at.isoformat(),
        )
        for c, u in collabs
    ]


def serialize_doc(doc: EditorDocument, permission: str, db: Session) -> EditorDocOut:
    return EditorDocOut(
        doc_id=str(doc.doc_id),
        title=doc.title,
        content_json=doc.content_json or {},
        content_text=doc.content_text or "",
        word_count=doc.word_count,
        created_at=doc.created_at.isoformat(),
        updated_at=doc.updated_at.isoformat(),
        owner_user_id=str(doc.user_id),
        my_permission=permission,
        share_token=doc.share_token,
        collaborators=serialize_collaborators(doc, db),
    )


def serialize_summary(doc: EditorDocument, permission: str) -> EditorDocSummary:
    return EditorDocSummary(
        doc_id=str(doc.doc_id),
        title=doc.title,
        word_count=doc.word_count,
        updated_at=doc.updated_at.isoformat(),
        owner_user_id=str(doc.user_id),
        my_permission=permission,
    )
