"""Editor document CRUD endpoints."""

import logging
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, status
from sqlalchemy.orm import Session

from api.auth import get_current_user
from api.editor_documents.helpers import get_doc_with_access, serialize_doc, serialize_summary
from api.editor_documents.schemas import (
    EditorDocAckResponse,
    EditorDocCreate,
    EditorDocOut,
    EditorDocSummary,
    EditorDocUpdate,
)
from models.database import get_db
from models.editor_document import EditorDocument
from models.editor_document_collaborator import EditorDocumentCollaborator
from models.user import User
from services.editor_doc_indexer import index_editor_doc

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/", response_model=EditorDocOut, status_code=status.HTTP_201_CREATED)
async def create_editor_doc(
    body: EditorDocCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EditorDocOut:
    doc = EditorDocument(
        user_id=current_user.user_id,
        title=body.title or "Untitled",
        content_json={},
        content_text="",
        word_count=0,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    logger.info("Created editor doc %s for user %s", doc.doc_id, current_user.user_id)
    return serialize_doc(doc, "owner", db)


@router.get("/", response_model=list[EditorDocSummary])
async def list_editor_docs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[EditorDocSummary]:
    owned = (
        db.query(EditorDocument)
        .filter(EditorDocument.user_id == current_user.user_id, EditorDocument.deleted_at.is_(None))
        .all()
    )
    owned_ids = {d.doc_id for d in owned}

    shared_rows = (
        db.query(EditorDocumentCollaborator, EditorDocument)
        .join(EditorDocument, EditorDocumentCollaborator.doc_id == EditorDocument.doc_id)
        .filter(
            EditorDocumentCollaborator.user_id == current_user.user_id,
            EditorDocument.deleted_at.is_(None),
            EditorDocument.doc_id.notin_(owned_ids),
        )
        .all()
    )

    results: list[EditorDocSummary] = [serialize_summary(d, "owner") for d in owned]
    for collab, doc in shared_rows:
        results.append(serialize_summary(doc, collab.permission))
    results.sort(key=lambda s: s.updated_at, reverse=True)
    return results


@router.get("/{doc_id}", response_model=EditorDocOut)
async def get_editor_doc(
    doc_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EditorDocOut:
    doc, permission = get_doc_with_access(doc_id, current_user, db)
    return serialize_doc(doc, permission, db)


@router.patch("/{doc_id}", response_model=EditorDocOut)
async def save_editor_doc(
    doc_id: UUID,
    body: EditorDocUpdate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EditorDocOut:
    doc, permission = get_doc_with_access(doc_id, current_user, db, require_write=True)
    content_changed = body.content_text is not None and body.content_text != doc.content_text

    if body.title is not None:
        doc.title = body.title
    if body.content_json is not None:
        doc.content_json = body.content_json
    if body.content_text is not None:
        doc.content_text = body.content_text
    if body.word_count is not None:
        doc.word_count = body.word_count

    doc.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(doc)

    if content_changed and doc.content_text:
        background_tasks.add_task(
            index_editor_doc, str(doc.doc_id), str(doc.user_id), doc.content_text
        )

    return serialize_doc(doc, permission, db)


@router.delete(
    "/{doc_id}",
    response_model=EditorDocAckResponse,
    status_code=status.HTTP_200_OK,
)
async def delete_editor_doc(
    doc_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EditorDocAckResponse:
    from fastapi import HTTPException

    doc, permission = get_doc_with_access(doc_id, current_user, db)
    if permission != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Only the owner can delete this document"
        )
    doc.deleted_at = datetime.now(timezone.utc)
    db.commit()
    logger.info("Soft-deleted editor doc %s", doc_id)
    return EditorDocAckResponse(detail="Document deleted")
