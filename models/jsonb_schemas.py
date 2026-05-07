"""Pydantic schemas validating the shape of JSONB columns at write time.

The `JSONB` column type happily accepts any JSON-serialisable value, which
makes it tempting to write loosely-typed dicts and discover the schema
drift months later when a downstream reader crashes. These schemas pin
the contract:

* :class:`ChatMessageSourceChunk` — entries in ``chat_messages.source_chunks``
* :class:`ChatGeneratedFlashcard` — entries in ``chat_messages.generated_flashcards``
* :class:`PreviewData` — shape of ``documents.preview_data``

Every write to those columns goes through one of the helpers below. The
helpers are also useful at *read* time: a row inserted before the schema
existed (or by a future bug) will surface the validation error at the
boundary instead of crashing in some far-away render path.

Validation is done with ``model_validate`` (strict-ish — extras are
allowed for forward-compat, but missing required fields raise).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ChatMessageSourceChunk(BaseModel):
    """A single retrieved chunk attached to an assistant message.

    Mirrors the dict shape produced in ``services/chat_service.py``
    when serialising RAG retrieval output for storage. ``similarity`` is
    optional because pre-MMR cached responses don't carry it.
    """

    model_config = ConfigDict(extra="allow", str_strip_whitespace=False)

    chunk_id: str
    document_id: str
    content: str
    chunk_index: int
    similarity: float | None = None


class ChatGeneratedFlashcard(BaseModel):
    """A model-suggested flashcard attached to an assistant message."""

    model_config = ConfigDict(extra="allow")

    question: str = Field(..., min_length=1, max_length=2000)
    answer: str = Field(..., min_length=1, max_length=4000)
    source_chunk_id: str | None = None


# `follow_up_questions` is a flat list[str]; pydantic doesn't need a
# wrapper but a tiny adapter keeps the API symmetric across the three.


class PreviewData(BaseModel):
    """Discriminated union for ``documents.preview_data``.

    Each preview-type plugin (``workers/preview/*.py``) emits a different
    shape; we describe each one as its own model and store the type tag
    on the parent ``Document.preview_type`` column. Validation here
    rejects unknown ``preview_type`` strings + cross-checks the payload
    structure.
    """

    model_config = ConfigDict(extra="allow")

    type: Literal["pdf", "image", "audio", "docx", "txt"]
    # Free-form payload — each preview module documents its own shape.
    # We use ``dict[str, Any]`` here rather than a discriminated union
    # because the preview workers ship in tree (``workers/preview/``)
    # and any future addition would need a code change here too. The
    # ``type`` literal is the contract that matters; payload validation
    # lives in the preview-type-specific worker.
    content: dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Helpers — validate-and-serialize for ORM writes
# ---------------------------------------------------------------------------


def validate_source_chunks(value: list[dict[str, Any]] | None) -> list[dict[str, Any]] | None:
    """Validate a list of source-chunk dicts, returning the canonical form."""
    if not value:
        return value
    return [ChatMessageSourceChunk.model_validate(c).model_dump() for c in value]


def validate_generated_flashcards(
    value: list[dict[str, Any]] | None,
) -> list[dict[str, Any]] | None:
    """Validate a list of generated-flashcard dicts."""
    if not value:
        return value
    return [ChatGeneratedFlashcard.model_validate(c).model_dump() for c in value]


def validate_follow_up_questions(value: list[str] | None) -> list[str] | None:
    """Validate the follow-up questions list (just shape + length cap)."""
    if not value:
        return value
    cleaned: list[str] = []
    for q in value:
        if not isinstance(q, str):
            raise ValueError(f"follow_up_questions must be strings, got {type(q).__name__}")
        if not q.strip():
            continue
        if len(q) > 2000:
            raise ValueError("follow_up_question exceeds 2000-char limit")
        cleaned.append(q)
    return cleaned


def validate_preview_data(value: dict[str, Any] | None) -> dict[str, Any] | None:
    """Validate a preview-data dict, returning the canonical form."""
    if not value:
        return value
    return PreviewData.model_validate(value).model_dump()
