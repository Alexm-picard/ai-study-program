"""Editor document sharing and collaboration endpoints."""

import logging
import secrets
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from api.auth import get_current_user
from api.editor_documents.helpers import get_doc_with_access, serialize_doc
from api.editor_documents.schemas import (
    EditorDocAckResponse,
    EditorDocOut,
    InviteCollaboratorRequest,
    ShareLinkResponse,
    UpdatePermissionRequest,
)
from models.database import get_db, rls_bypass
from models.editor_document_collaborator import EditorDocumentCollaborator
from models.user import User

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/{doc_id}/invite", response_model=EditorDocOut)
async def invite_collaborator(
    doc_id: UUID,
    body: InviteCollaboratorRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EditorDocOut:
    doc, permission = get_doc_with_access(doc_id, current_user, db)
    if permission != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Only the owner can invite collaborators"
        )

    with rls_bypass(db):
        invitee = db.query(User).filter(User.email == body.email.lower().strip()).first()
    if not invitee:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No user found with that email address"
        )
    if invitee.user_id == current_user.user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="You already own this document"
        )

    existing = (
        db.query(EditorDocumentCollaborator)
        .filter(
            EditorDocumentCollaborator.doc_id == doc_id,
            EditorDocumentCollaborator.user_id == invitee.user_id,
        )
        .first()
    )
    if existing:
        existing.permission = body.permission
    else:
        db.add(
            EditorDocumentCollaborator(
                doc_id=doc_id,
                user_id=invitee.user_id,
                permission=body.permission,
                invited_by_user_id=current_user.user_id,
            )
        )
    db.commit()
    db.refresh(doc)
    return serialize_doc(doc, "owner", db)


@router.delete(
    "/{doc_id}/collaborators/{collaborator_user_id}",
    response_model=EditorDocAckResponse,
    status_code=status.HTTP_200_OK,
)
async def remove_collaborator(
    doc_id: UUID,
    collaborator_user_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EditorDocAckResponse:
    doc, permission = get_doc_with_access(doc_id, current_user, db)
    is_owner = permission == "owner"
    is_self = collaborator_user_id == current_user.user_id
    if not is_owner and not is_self:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the owner or the collaborator themselves can remove access",
        )

    collab = (
        db.query(EditorDocumentCollaborator)
        .filter(
            EditorDocumentCollaborator.doc_id == doc_id,
            EditorDocumentCollaborator.user_id == collaborator_user_id,
        )
        .first()
    )
    if not collab:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Collaborator not found")
    db.delete(collab)
    db.commit()
    return EditorDocAckResponse(detail="Collaborator removed")


@router.patch("/{doc_id}/collaborators/{collaborator_user_id}", response_model=EditorDocOut)
async def update_collaborator_permission(
    doc_id: UUID,
    collaborator_user_id: UUID,
    body: UpdatePermissionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EditorDocOut:
    doc, permission = get_doc_with_access(doc_id, current_user, db)
    if permission != "owner":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Owner only")

    collab = (
        db.query(EditorDocumentCollaborator)
        .filter(
            EditorDocumentCollaborator.doc_id == doc_id,
            EditorDocumentCollaborator.user_id == collaborator_user_id,
        )
        .first()
    )
    if not collab:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Collaborator not found")

    collab.permission = body.permission
    db.commit()
    db.refresh(doc)
    return serialize_doc(doc, "owner", db)


@router.post("/{doc_id}/share-link", response_model=ShareLinkResponse)
async def generate_share_link(
    doc_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ShareLinkResponse:
    doc, permission = get_doc_with_access(doc_id, current_user, db)
    if permission != "owner":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Owner only")
    if not doc.share_token:
        doc.share_token = secrets.token_urlsafe(32)
        db.commit()
        db.refresh(doc)
    return ShareLinkResponse(share_token=doc.share_token, doc_id=str(doc.doc_id))


@router.delete(
    "/{doc_id}/share-link",
    response_model=EditorDocAckResponse,
    status_code=status.HTTP_200_OK,
)
async def revoke_share_link(
    doc_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EditorDocAckResponse:
    doc, permission = get_doc_with_access(doc_id, current_user, db)
    if permission != "owner":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Owner only")
    doc.share_token = None
    db.commit()
    return EditorDocAckResponse(detail="Share link revoked")


@router.get("/by-token/{share_token}", response_model=EditorDocOut)
async def get_doc_by_share_token(
    share_token: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EditorDocOut:
    from models.editor_document import EditorDocument

    # The token is the authorisation: whoever holds it may open the document.
    with rls_bypass(db):
        doc = (
            db.query(EditorDocument)
            .filter(EditorDocument.share_token == share_token, EditorDocument.deleted_at.is_(None))
            .first()
        )
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invalid share link")

    if doc.user_id == current_user.user_id:
        return serialize_doc(doc, "owner", db)

    existing = (
        db.query(EditorDocumentCollaborator)
        .filter(
            EditorDocumentCollaborator.doc_id == doc.doc_id,
            EditorDocumentCollaborator.user_id == current_user.user_id,
        )
        .first()
    )
    if not existing:
        db.add(
            EditorDocumentCollaborator(
                doc_id=doc.doc_id, user_id=current_user.user_id, permission="viewer"
            )
        )
        db.commit()

    permission = existing.permission if existing else "viewer"
    return serialize_doc(doc, permission, db)
