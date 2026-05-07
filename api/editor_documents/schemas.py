"""Pydantic schemas for editor documents."""

from pydantic import BaseModel, Field


class EditorDocAckResponse(BaseModel):
    """Plain ``{"detail": "..."}`` ack for delete/revoke actions."""

    detail: str


class ShareLinkResponse(BaseModel):
    """Response shape for ``POST /{doc_id}/share-link``."""

    share_token: str | None
    doc_id: str


class EditorDocCreate(BaseModel):
    title: str | None = Field(None, max_length=200)


class EditorDocUpdate(BaseModel):
    title: str | None = Field(None, max_length=200)
    content_json: dict | None = None
    content_text: str | None = None
    word_count: int | None = Field(None, ge=0)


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
    my_permission: str
    share_token: str | None
    collaborators: list[CollaboratorOut]


class EditorDocSummary(BaseModel):
    doc_id: str
    title: str
    word_count: int
    updated_at: str
    owner_user_id: str
    my_permission: str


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
    selection: str | None = None
    conversation_history: list[CoachTurn] | None = None


class CoachResponse(BaseModel):
    reply: str
    suggestions: list[str]
