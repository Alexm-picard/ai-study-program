"""Pydantic schemas for editor documents."""

from typing import Optional

from pydantic import BaseModel, Field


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
    my_permission: str
    share_token: Optional[str]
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
    selection: Optional[str] = None
    conversation_history: Optional[list[CoachTurn]] = None


class CoachResponse(BaseModel):
    reply: str
    suggestions: list[str]
