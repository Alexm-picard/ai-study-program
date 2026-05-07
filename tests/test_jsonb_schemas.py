"""Unit tests for ``models.jsonb_schemas`` validators.

These run on every JSONB write — so the test set is small but
covers every public helper plus one regression per known-bad shape.
"""

import pytest
from pydantic import ValidationError

from models.jsonb_schemas import (
    ChatGeneratedFlashcard,
    ChatMessageSourceChunk,
    PreviewData,
    validate_follow_up_questions,
    validate_generated_flashcards,
    validate_preview_data,
    validate_source_chunks,
)


# ---------------------------------------------------------------------------
# ChatMessageSourceChunk
# ---------------------------------------------------------------------------


def test_source_chunk_canonical_shape_validates() -> None:
    obj = ChatMessageSourceChunk.model_validate(
        {
            "chunk_id": "c1",
            "document_id": "d1",
            "content": "...",
            "chunk_index": 0,
            "similarity": 0.91,
        }
    )
    assert obj.chunk_id == "c1"


def test_source_chunk_missing_required_field_raises() -> None:
    with pytest.raises(ValidationError):
        ChatMessageSourceChunk.model_validate({"chunk_id": "c1"})


def test_source_chunk_allows_unknown_extra_fields() -> None:
    """Forward-compat: a future field added by RAG must not break old writes."""
    obj = ChatMessageSourceChunk.model_validate(
        {
            "chunk_id": "c1",
            "document_id": "d1",
            "content": "...",
            "chunk_index": 0,
            "future_field": "ignore me",
        }
    )
    assert obj.chunk_id == "c1"


# ---------------------------------------------------------------------------
# ChatGeneratedFlashcard
# ---------------------------------------------------------------------------


def test_flashcard_min_length_enforced() -> None:
    with pytest.raises(ValidationError):
        ChatGeneratedFlashcard.model_validate({"question": "", "answer": "ok"})


def test_flashcard_max_length_enforced() -> None:
    with pytest.raises(ValidationError):
        ChatGeneratedFlashcard.model_validate({"question": "x" * 2001, "answer": "ok"})


def test_flashcard_canonical_shape() -> None:
    obj = ChatGeneratedFlashcard.model_validate(
        {"question": "What is RLS?", "answer": "Row-level security."}
    )
    assert obj.source_chunk_id is None


# ---------------------------------------------------------------------------
# Bulk helpers
# ---------------------------------------------------------------------------


def test_validate_source_chunks_passes_through_none() -> None:
    assert validate_source_chunks(None) is None


def test_validate_source_chunks_passes_through_empty_list() -> None:
    assert validate_source_chunks([]) == []


def test_validate_source_chunks_round_trip() -> None:
    src = [
        {"chunk_id": "c1", "document_id": "d1", "content": "x", "chunk_index": 0},
    ]
    out = validate_source_chunks(src)
    assert out is not None
    assert out[0]["chunk_id"] == "c1"


def test_validate_follow_up_questions_strips_empty_strings() -> None:
    assert validate_follow_up_questions(["one", "  ", "two"]) == ["one", "two"]


def test_validate_follow_up_questions_rejects_non_string() -> None:
    with pytest.raises(ValueError):
        validate_follow_up_questions(["ok", 42])  # type: ignore[list-item]


def test_validate_follow_up_questions_rejects_overlong() -> None:
    with pytest.raises(ValueError):
        validate_follow_up_questions(["x" * 2001])


def test_validate_generated_flashcards_round_trip() -> None:
    out = validate_generated_flashcards([{"question": "Q", "answer": "A"}])
    assert out is not None
    assert out[0]["question"] == "Q"


# ---------------------------------------------------------------------------
# PreviewData
# ---------------------------------------------------------------------------


def test_preview_data_unknown_type_rejected() -> None:
    with pytest.raises(ValidationError):
        PreviewData.model_validate({"type": "exe", "content": {}})


def test_preview_data_canonical_shape() -> None:
    obj = PreviewData.model_validate({"type": "pdf", "content": {"pages": 5}})
    assert obj.type == "pdf"


def test_validate_preview_data_passes_through_none() -> None:
    assert validate_preview_data(None) is None
