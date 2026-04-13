"""Editor Documents API — StudyDocs in-app writing workspace."""

import logging
import secrets
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api.auth import get_current_user
from models.database import get_db
from models.editor_document import EditorDocument
from models.editor_document_collaborator import EditorDocumentCollaborator
from models.user import User
from services.editor_doc_indexer import index_editor_doc
from services.llm_service import get_llm_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/editor-docs", tags=["editor-docs"])

# ---------------------------------------------------------------------------
# Coach system prompt
# ---------------------------------------------------------------------------

_COACH_SYSTEM_PROMPT = """\
You are a writing COACH for a student using StudyForesight. Your role is to
support the student's thinking — NOT to write for them.

You CAN help with:
- Brainstorming ideas, angles, and themes
- Suggesting how to pivot or reframe an argument
- Recommending structure and outlines for essays, lab reports, research papers, etc.
- Explaining formatting and citation style conventions (APA, MLA, Chicago, etc.)
- Rendering chemical structures when asked — output SMILES notation in a fenced
  code block like:
  ```smiles
  CC(=O)OC1=CC=CC=C1C(=O)O
  ```
- Rendering math and chemistry equations as LaTeX, enclosed in $$...$$ for display
  math or $...$ for inline math

You MUST NOT:
- Write any portion of the student's paper, essay, or report for them
- Draft introductions, body paragraphs, conclusions, or abstracts
- Produce any prose that could be copied directly into an assignment

If asked to write anything for the student, politely decline and instead ask
2–3 Socratic questions that help them discover what they want to say themselves.
Keep your responses concise and encouraging.
"""

# ---------------------------------------------------------------------------
# Pydantic schemas
# ---------------------------------------------------------------------------


class EditorDocCreate(BaseModel):
    title: Optional[str] = Field(None, max_length=200)


class EditorDocUpdate(BaseModel):
    title: Optional[str] = Field(None, max_length=200)
    content_json: Optional[dict] = None
    content_text: Optional[str] = None
    word_count: Optional[int] = Field(None, ge=0)


class CollaboratorOut(BaseModel):
    collaborator_id: str
    user_id: str
    email: str
    permission: str
    created_at: str


class EditorDocOut(BaseModel):
    doc_id: str
    title: str
    content_json: dict
    content_text: str
    word_count: int
    created_at: str
    updated_at: str
    owner_user_id: str
    my_permission: str  # 'owner' | 'editor' | 'viewer'
    share_token: Optional[str]
    collaborators: list[CollaboratorOut]


class EditorDocSummary(BaseModel):
    doc_id: str
    title: str
    word_count: int
    updated_at: str
    owner_user_id: str
    my_permission: str  # 'owner' | 'editor' | 'viewer'


class InviteCollaboratorRequest(BaseModel):
    email: str
    permission: str = Field("editor", pattern="^(viewer|editor)$")


class UpdatePermissionRequest(BaseModel):
    permission: str = Field(..., pattern="^(viewer|editor)$")


class CoachTurn(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., max_length=4000)


class CoachRequest(BaseModel):
    message: str = Field(..., min_length=1)
    selection: Optional[str] = None
    conversation_history: Optional[list[CoachTurn]] = None


class CoachResponse(BaseModel):
    reply: str
    suggestions: list[str]


# ---------------------------------------------------------------------------
# Access helpers
# ---------------------------------------------------------------------------


def _get_doc_with_access(
    doc_id: UUID,
    current_user: User,
    db: Session,
    require_write: bool = False,
) -> tuple[EditorDocument, str]:
    """
    Fetch a doc and determine the current user's permission level.

    Returns (doc, permission) where permission is 'owner' | 'editor' | 'viewer'.
    Raises 404 if not found / soft-deleted, 403 if insufficient permission.
    """
    doc = (
        db.query(EditorDocument)
        .filter(
            EditorDocument.doc_id == doc_id,
            EditorDocument.deleted_at.is_(None),
        )
        .first()
    )
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    # Owner has full access
    if doc.user_id == current_user.user_id:
        return doc, "owner"

    # Check collaborator grant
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


def _serialize_collaborators(doc: EditorDocument, db: Session) -> list[CollaboratorOut]:
    collabs = (
        db.query(EditorDocumentCollaborator, User)
        .join(User, EditorDocumentCollaborator.user_id == User.user_id)
        .filter(EditorDocumentCollaborator.doc_id == doc.doc_id)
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


def _serialize(doc: EditorDocument, permission: str, db: Session) -> EditorDocOut:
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
        collaborators=_serialize_collaborators(doc, db),
    )


def _serialize_summary(doc: EditorDocument, permission: str) -> EditorDocSummary:
    return EditorDocSummary(
        doc_id=str(doc.doc_id),
        title=doc.title,
        word_count=doc.word_count,
        updated_at=doc.updated_at.isoformat(),
        owner_user_id=str(doc.user_id),
        my_permission=permission,
    )


# ---------------------------------------------------------------------------
# CRUD endpoints
# ---------------------------------------------------------------------------


@router.post("/", response_model=EditorDocOut, status_code=status.HTTP_201_CREATED)
async def create_editor_doc(
    body: EditorDocCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EditorDocOut:
    """Create a new empty editable document."""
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
    return _serialize(doc, "owner", db)


@router.get("/", response_model=list[EditorDocSummary])
async def list_editor_docs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[EditorDocSummary]:
    """
    List all docs the current user can access — owned docs + shared docs.
    Returns newest-updated first.
    """
    # Owned docs
    owned = (
        db.query(EditorDocument)
        .filter(
            EditorDocument.user_id == current_user.user_id,
            EditorDocument.deleted_at.is_(None),
        )
        .all()
    )
    owned_ids = {d.doc_id for d in owned}

    # Shared docs (collaborator rows)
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

    results: list[EditorDocSummary] = [_serialize_summary(d, "owner") for d in owned]
    for collab, doc in shared_rows:
        results.append(_serialize_summary(doc, collab.permission))

    results.sort(key=lambda s: s.updated_at, reverse=True)
    return results


@router.get("/{doc_id}", response_model=EditorDocOut)
async def get_editor_doc(
    doc_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EditorDocOut:
    """Fetch a single document. Accessible to owners and collaborators."""
    doc, permission = _get_doc_with_access(doc_id, current_user, db)
    return _serialize(doc, permission, db)


@router.patch("/{doc_id}", response_model=EditorDocOut)
async def save_editor_doc(
    doc_id: UUID,
    body: EditorDocUpdate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EditorDocOut:
    """Auto-save endpoint. Requires editor or owner permission."""
    doc, permission = _get_doc_with_access(doc_id, current_user, db, require_write=True)

    content_changed = body.content_text is not None and body.content_text != doc.content_text

    if body.title is not None:
        doc.title = body.title
    if body.content_json is not None:
        doc.content_json = body.content_json
    if body.content_text is not None:
        doc.content_text = body.content_text
    if body.word_count is not None:
        doc.word_count = body.word_count

    doc.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(doc)

    # Re-index for RAG whenever prose changes (non-blocking)
    if content_changed and doc.content_text:
        background_tasks.add_task(
            index_editor_doc,
            str(doc.doc_id),
            str(doc.user_id),
            doc.content_text,
        )

    return _serialize(doc, permission, db)


@router.delete("/{doc_id}", status_code=status.HTTP_200_OK)
async def delete_editor_doc(
    doc_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Soft-delete a document. Owner only."""
    doc, permission = _get_doc_with_access(doc_id, current_user, db)
    if permission != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the owner can delete this document",
        )
    doc.deleted_at = datetime.utcnow()
    db.commit()
    logger.info("Soft-deleted editor doc %s", doc_id)
    return {"detail": "Document deleted"}


# ---------------------------------------------------------------------------
# Sharing endpoints
# ---------------------------------------------------------------------------


@router.post("/{doc_id}/invite", response_model=EditorDocOut)
async def invite_collaborator(
    doc_id: UUID,
    body: InviteCollaboratorRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EditorDocOut:
    """Invite a user by email to collaborate. Owner only."""
    doc, permission = _get_doc_with_access(doc_id, current_user, db)
    if permission != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the owner can invite collaborators",
        )

    # Look up the invitee
    invitee = db.query(User).filter(User.email == body.email.lower().strip()).first()
    if not invitee:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No user found with that email address",
        )
    if invitee.user_id == current_user.user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You already own this document",
        )

    # Upsert the collaborator row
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
    return _serialize(doc, "owner", db)


@router.delete("/{doc_id}/collaborators/{collaborator_user_id}", status_code=status.HTTP_200_OK)
async def remove_collaborator(
    doc_id: UUID,
    collaborator_user_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Remove a collaborator. Owner only (or the collaborator themselves leaving)."""
    doc, permission = _get_doc_with_access(doc_id, current_user, db)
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
    return {"detail": "Collaborator removed"}


@router.patch("/{doc_id}/collaborators/{collaborator_user_id}", response_model=EditorDocOut)
async def update_collaborator_permission(
    doc_id: UUID,
    collaborator_user_id: UUID,
    body: UpdatePermissionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EditorDocOut:
    """Change a collaborator's permission level. Owner only."""
    doc, permission = _get_doc_with_access(doc_id, current_user, db)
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
    return _serialize(doc, "owner", db)


@router.post("/{doc_id}/share-link", response_model=dict)
async def generate_share_link(
    doc_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """
    Generate (or return existing) a shareable link token.
    Anyone with the token can open the doc as a viewer.
    Owner only.
    """
    doc, permission = _get_doc_with_access(doc_id, current_user, db)
    if permission != "owner":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Owner only")

    if not doc.share_token:
        doc.share_token = secrets.token_urlsafe(32)
        db.commit()
        db.refresh(doc)

    return {"share_token": doc.share_token, "doc_id": str(doc.doc_id)}


@router.delete("/{doc_id}/share-link", status_code=status.HTTP_200_OK)
async def revoke_share_link(
    doc_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Revoke the shareable link. Owner only."""
    doc, permission = _get_doc_with_access(doc_id, current_user, db)
    if permission != "owner":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Owner only")

    doc.share_token = None
    db.commit()
    return {"detail": "Share link revoked"}


@router.get("/by-token/{share_token}", response_model=EditorDocOut)
async def get_doc_by_share_token(
    share_token: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EditorDocOut:
    """
    Open a document via its share link token.
    Automatically grants viewer access if the user doesn't already have a grant.
    """
    doc = (
        db.query(EditorDocument)
        .filter(
            EditorDocument.share_token == share_token,
            EditorDocument.deleted_at.is_(None),
        )
        .first()
    )
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invalid share link")

    # Owner
    if doc.user_id == current_user.user_id:
        return _serialize(doc, "owner", db)

    # Grant viewer access if not already a collaborator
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
                doc_id=doc.doc_id,
                user_id=current_user.user_id,
                permission="viewer",
            )
        )
        db.commit()

    permission = existing.permission if existing else "viewer"
    return _serialize(doc, permission, db)


# ---------------------------------------------------------------------------
# AI Coach endpoint
# ---------------------------------------------------------------------------


@router.post("/{doc_id}/coach", response_model=CoachResponse)
async def coach(
    doc_id: UUID,
    body: CoachRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CoachResponse:
    """AI writing coach — available to all collaborators."""
    _get_doc_with_access(doc_id, current_user, db)

    prompt = body.message
    if body.selection:
        prompt = (
            f"The student has selected this text from their document:\n"
            f'"""\n{body.selection[:1000]}\n"""\n\n'
            f"Their question/request: {body.message}"
        )

    history = None
    if body.conversation_history:
        history = [{"role": t.role, "content": t.content} for t in body.conversation_history]

    llm = get_llm_service()
    try:
        reply = await llm.generate_response(
            prompt=prompt,
            system_prompt=_COACH_SYSTEM_PROMPT,
            conversation_history=history,
        )
    except Exception as exc:
        logger.exception("Coach LLM call failed for doc %s: %s", doc_id, exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI coach is temporarily unavailable. Please try again.",
        )

    suggestions = []
    for line in reply.splitlines():
        stripped = line.strip().lstrip("-•*").strip()
        if stripped and line.strip().startswith(("-", "•", "*")):
            suggestions.append(stripped)

    return CoachResponse(reply=reply, suggestions=suggestions[:5])


@router.post("/{doc_id}/coach/stream")
async def coach_stream(
    doc_id: UUID,
    body: CoachRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """
    Streaming AI writing coach via SSE.

    Yields newline-delimited JSON chunks: {"token": "..."}
    Ends with a sentinel: {"done": true}

    The client should use fetch() with a ReadableStream reader and
    append tokens as they arrive.
    """
    _get_doc_with_access(doc_id, current_user, db)

    prompt = body.message
    if body.selection:
        prompt = (
            f"The student has selected this text from their document:\n"
            f'"""\n{body.selection[:1000]}\n"""\n\n'
            f"Their question/request: {body.message}"
        )

    history = None
    if body.conversation_history:
        history = [{"role": t.role, "content": t.content} for t in body.conversation_history]

    llm = get_llm_service()

    async def _token_stream() -> AsyncIterator[str]:
        import json

        try:
            async for token in llm.stream_response(
                prompt=prompt,
                system_prompt=_COACH_SYSTEM_PROMPT,
                conversation_history=history,
            ):
                yield json.dumps({"token": token}) + "\n"
        except Exception:
            logger.exception("Streaming coach failed for doc %s", doc_id)
            yield json.dumps({"error": "AI coach unavailable"}) + "\n"
        finally:
            yield json.dumps({"done": True}) + "\n"

    return StreamingResponse(
        _token_stream(),
        media_type="application/x-ndjson",
        headers={"X-Accel-Buffering": "no"},  # disable nginx buffering for SSE
    )
