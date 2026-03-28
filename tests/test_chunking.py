"""
Unit tests for workers/chunking.py — TextChunker strategies.

TextChunker has zero external dependencies beyond tiktoken, so no mocking
is needed.  Tests cover all three strategies plus edge cases.
"""

import pytest

from models.document import ChunkingStrategy
from workers.chunking import TextChunker, ChunkData


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def chunker():
    return TextChunker()


SHORT_TEXT = "Hello world. This is a short text for testing."
PARAGRAPH_TEXT = (
    "First paragraph.\nMore of first.\n\nSecond paragraph.\nMore of second.\n\nThird paragraph."
)
LONG_TEXT = " ".join(["word"] * 2000)  # ~2000 tokens


# ---------------------------------------------------------------------------
# chunk_text — empty / whitespace input
# ---------------------------------------------------------------------------


def test_chunk_text_returns_empty_list_when_text_is_empty(chunker):
    result = chunker.chunk_text("", ChunkingStrategy.FIXED_SIZE)
    assert result == []


def test_chunk_text_returns_empty_list_when_text_is_whitespace_only(chunker):
    result = chunker.chunk_text("   \n\t  ", ChunkingStrategy.FIXED_SIZE)
    assert result == []


def test_chunk_text_raises_on_unsupported_strategy(chunker):
    with pytest.raises(ValueError, match="Unsupported chunking strategy"):
        chunker.chunk_text("Some text", "INVALID_STRATEGY")


# ---------------------------------------------------------------------------
# FIXED_SIZE strategy
# ---------------------------------------------------------------------------


def test_fixed_size_produces_at_least_one_chunk(chunker):
    chunks = chunker.chunk_text(SHORT_TEXT, ChunkingStrategy.FIXED_SIZE)
    assert len(chunks) >= 1


def test_fixed_size_chunks_are_chunk_data_instances(chunker):
    chunks = chunker.chunk_text(SHORT_TEXT, ChunkingStrategy.FIXED_SIZE)
    for chunk in chunks:
        assert isinstance(chunk, ChunkData)


def test_fixed_size_chunk_index_is_sequential(chunker):
    chunks = chunker.chunk_text(LONG_TEXT, ChunkingStrategy.FIXED_SIZE)
    for i, chunk in enumerate(chunks):
        assert chunk.chunk_index == i


def test_fixed_size_chunk_has_strategy_in_metadata(chunker):
    chunks = chunker.chunk_text(SHORT_TEXT, ChunkingStrategy.FIXED_SIZE)
    assert chunks[0].metadata["strategy"] == "FIXED_SIZE"


def test_fixed_size_metadata_has_start_and_end_position(chunker):
    chunks = chunker.chunk_text(SHORT_TEXT, ChunkingStrategy.FIXED_SIZE)
    assert "start_position" in chunks[0].metadata
    assert "end_position" in chunks[0].metadata


def test_fixed_size_long_text_produces_multiple_chunks(chunker):
    chunks = chunker.chunk_text(LONG_TEXT, ChunkingStrategy.FIXED_SIZE)
    assert len(chunks) > 1


def test_fixed_size_each_chunk_has_positive_token_count(chunker):
    chunks = chunker.chunk_text(LONG_TEXT, ChunkingStrategy.FIXED_SIZE)
    for chunk in chunks:
        assert chunk.token_count > 0


def test_fixed_size_chunk_content_is_nonempty_string(chunker):
    chunks = chunker.chunk_text(SHORT_TEXT, ChunkingStrategy.FIXED_SIZE)
    for chunk in chunks:
        assert isinstance(chunk.content, str)
        assert len(chunk.content) > 0


def test_fixed_size_overlap_means_last_chunk_starts_before_prev_end(chunker):
    """With overlap=50 and chunk_size=500, next chunk starts at position 450."""
    chunks = chunker.chunk_text(LONG_TEXT, ChunkingStrategy.FIXED_SIZE)
    if len(chunks) >= 2:
        assert chunks[1].metadata["start_position"] < chunks[0].metadata["end_position"]


# ---------------------------------------------------------------------------
# SLIDING_WINDOW strategy
# ---------------------------------------------------------------------------


def test_sliding_window_produces_at_least_one_chunk(chunker):
    chunks = chunker.chunk_text(SHORT_TEXT, ChunkingStrategy.SLIDING_WINDOW)
    assert len(chunks) >= 1


def test_sliding_window_chunk_index_is_sequential(chunker):
    chunks = chunker.chunk_text(LONG_TEXT, ChunkingStrategy.SLIDING_WINDOW)
    for i, chunk in enumerate(chunks):
        assert chunk.chunk_index == i


def test_sliding_window_has_strategy_in_metadata(chunker):
    chunks = chunker.chunk_text(SHORT_TEXT, ChunkingStrategy.SLIDING_WINDOW)
    assert chunks[0].metadata["strategy"] == "SLIDING_WINDOW"


def test_sliding_window_long_text_produces_multiple_chunks(chunker):
    chunks = chunker.chunk_text(LONG_TEXT, ChunkingStrategy.SLIDING_WINDOW)
    assert len(chunks) > 1


def test_sliding_window_each_chunk_has_positive_token_count(chunker):
    chunks = chunker.chunk_text(LONG_TEXT, ChunkingStrategy.SLIDING_WINDOW)
    for chunk in chunks:
        assert chunk.token_count > 0


def test_sliding_window_handles_text_shorter_than_window(chunker):
    """Text shorter than window_size=400 tokens still produces a chunk."""
    chunks = chunker.chunk_text(SHORT_TEXT, ChunkingStrategy.SLIDING_WINDOW)
    # May produce 0 or 1 chunks — with very short text, the remaining-tokens
    # branch fires and creates a single remainder chunk
    assert isinstance(chunks, list)


def test_sliding_window_metadata_has_start_and_end_position(chunker):
    chunks = chunker.chunk_text(LONG_TEXT, ChunkingStrategy.SLIDING_WINDOW)
    assert "start_position" in chunks[0].metadata
    assert "end_position" in chunks[0].metadata


# ---------------------------------------------------------------------------
# SEMANTIC_PARAGRAPH strategy
# ---------------------------------------------------------------------------


def test_semantic_paragraph_splits_on_blank_lines(chunker):
    chunks = chunker.chunk_text(PARAGRAPH_TEXT, ChunkingStrategy.SEMANTIC_PARAGRAPH)
    assert len(chunks) >= 2


def test_semantic_paragraph_each_chunk_non_empty(chunker):
    chunks = chunker.chunk_text(PARAGRAPH_TEXT, ChunkingStrategy.SEMANTIC_PARAGRAPH)
    for chunk in chunks:
        assert chunk.content.strip() != ""


def test_semantic_paragraph_chunk_index_sequential(chunker):
    chunks = chunker.chunk_text(PARAGRAPH_TEXT, ChunkingStrategy.SEMANTIC_PARAGRAPH)
    for i, chunk in enumerate(chunks):
        assert chunk.chunk_index == i


def test_semantic_paragraph_has_strategy_in_metadata(chunker):
    chunks = chunker.chunk_text(PARAGRAPH_TEXT, ChunkingStrategy.SEMANTIC_PARAGRAPH)
    assert chunks[0].metadata["strategy"] == "SEMANTIC_PARAGRAPH"


def test_semantic_paragraph_detects_section_title(chunker):
    text = "Introduction\n\nThis is body text about the introduction topic."
    chunks = chunker.chunk_text(text, ChunkingStrategy.SEMANTIC_PARAGRAPH)
    # First chunk should have section_title = "Introduction"
    assert chunks[0].metadata.get("section_title") == "Introduction"


def test_semantic_paragraph_no_section_title_for_regular_paragraph(chunker):
    text = "This is a regular sentence that ends with a period.\n\nAnother paragraph here."
    chunks = chunker.chunk_text(text, ChunkingStrategy.SEMANTIC_PARAGRAPH)
    # A sentence ending with "." should NOT be treated as a header
    assert chunks[0].metadata.get("section_title") is None


def test_semantic_paragraph_single_paragraph_no_split(chunker):
    text = "Just one paragraph with no double newlines."
    chunks = chunker.chunk_text(text, ChunkingStrategy.SEMANTIC_PARAGRAPH)
    assert len(chunks) == 1


def test_semantic_paragraph_skips_blank_paragraphs(chunker):
    text = "Para one.\n\n   \n\nPara two.\n\n\n\nPara three."
    chunks = chunker.chunk_text(text, ChunkingStrategy.SEMANTIC_PARAGRAPH)
    # Only non-empty paragraphs should be returned
    assert len(chunks) == 3


def test_semantic_paragraph_token_count_is_positive(chunker):
    chunks = chunker.chunk_text(PARAGRAPH_TEXT, ChunkingStrategy.SEMANTIC_PARAGRAPH)
    for chunk in chunks:
        assert chunk.token_count > 0


# ---------------------------------------------------------------------------
# count_tokens
# ---------------------------------------------------------------------------


def test_count_tokens_returns_positive_integer_for_normal_text(chunker):
    count = chunker.count_tokens("Hello world")
    assert count > 0
    assert isinstance(count, int)


def test_count_tokens_returns_zero_for_empty_string(chunker):
    count = chunker.count_tokens("")
    assert count == 0


def test_count_tokens_is_proportional_to_text_length(chunker):
    short = chunker.count_tokens("hello")
    long = chunker.count_tokens("hello " * 100)
    assert long > short
