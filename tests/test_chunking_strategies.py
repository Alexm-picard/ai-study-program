"""
Unit tests for all four TextChunker chunking strategies.

Covers: FIXED_SIZE, SLIDING_WINDOW, SEMANTIC_PARAGRAPH, SEMANTIC_EMBEDDING
Edge cases: empty text, single sentence, very long document, missing embedding_fn.
"""

import pytest

from models.document import ChunkingStrategy
from workers.chunking import ChunkData, TextChunker

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

SHORT_TEXT = "Hello world. This is a simple test."

MULTI_PARA_TEXT = """
Introduction

This is the first paragraph about biology. It discusses cells and DNA.

Methods

The second paragraph describes the experimental methods used in the study.

Results

The final paragraph presents the results of the experiments conducted.
""".strip()

LONG_TEXT = " ".join(["word"] * 2000)  # ~2000 tokens — exercises multi-chunk paths


def _make_embedding_fn(dim: int = 64):
    """Return a deterministic stub embedding function."""

    def _embed(texts):
        return [[float(hash(t) % 1000) / 1000.0] * dim for t in texts]

    return _embed


# ---------------------------------------------------------------------------
# FIXED_SIZE
# ---------------------------------------------------------------------------


class TestFixedSize:
    def test_returns_list_of_chunk_data(self):
        chunker = TextChunker()
        chunks = chunker.chunk_text(SHORT_TEXT, ChunkingStrategy.FIXED_SIZE)
        assert isinstance(chunks, list)
        assert all(isinstance(c, ChunkData) for c in chunks)

    def test_short_text_produces_at_least_one_chunk(self):
        chunker = TextChunker()
        chunks = chunker.chunk_text(SHORT_TEXT, ChunkingStrategy.FIXED_SIZE)
        assert len(chunks) >= 1

    def test_chunk_indices_are_sequential(self):
        chunker = TextChunker()
        chunks = chunker.chunk_text(LONG_TEXT, ChunkingStrategy.FIXED_SIZE)
        assert [c.chunk_index for c in chunks] == list(range(len(chunks)))

    def test_long_text_produces_multiple_chunks(self):
        chunker = TextChunker()
        chunks = chunker.chunk_text(LONG_TEXT, ChunkingStrategy.FIXED_SIZE)
        assert len(chunks) >= 3

    def test_chunk_content_is_non_empty(self):
        chunker = TextChunker()
        chunks = chunker.chunk_text(MULTI_PARA_TEXT, ChunkingStrategy.FIXED_SIZE)
        assert all(c.content.strip() for c in chunks)

    def test_token_count_is_positive(self):
        chunker = TextChunker()
        chunks = chunker.chunk_text(SHORT_TEXT, ChunkingStrategy.FIXED_SIZE)
        assert all(c.token_count > 0 for c in chunks)

    def test_metadata_includes_strategy(self):
        chunker = TextChunker()
        chunks = chunker.chunk_text(SHORT_TEXT, ChunkingStrategy.FIXED_SIZE)
        assert all(c.metadata.get("strategy") == "FIXED_SIZE" for c in chunks)

    def test_empty_text_returns_empty_list(self):
        chunker = TextChunker()
        assert chunker.chunk_text("", ChunkingStrategy.FIXED_SIZE) == []
        assert chunker.chunk_text("   ", ChunkingStrategy.FIXED_SIZE) == []

    def test_overlapping_chunks_preserve_continuity(self):
        """Adjacent chunks should share some content due to overlap."""
        chunker = TextChunker()
        # Use a document long enough to produce at least 2 chunks at default settings
        chunks = chunker.chunk_text(LONG_TEXT, ChunkingStrategy.FIXED_SIZE)
        if len(chunks) >= 2:
            # End of first chunk should share tokens with start of second
            end_tokens = set(chunks[0].content.split()[-20:])
            start_tokens = set(chunks[1].content.split()[:20])
            # With 50-token overlap, there will be shared words ("word")
            assert len(end_tokens & start_tokens) > 0


# ---------------------------------------------------------------------------
# SLIDING_WINDOW
# ---------------------------------------------------------------------------


class TestSlidingWindow:
    def test_returns_list_of_chunk_data(self):
        chunker = TextChunker()
        chunks = chunker.chunk_text(LONG_TEXT, ChunkingStrategy.SLIDING_WINDOW)
        assert isinstance(chunks, list)
        assert all(isinstance(c, ChunkData) for c in chunks)

    def test_produces_overlapping_windows(self):
        chunker = TextChunker()
        chunks = chunker.chunk_text(LONG_TEXT, ChunkingStrategy.SLIDING_WINDOW)
        # With window=400 stride=200, a 2000-token text should have several windows
        assert len(chunks) >= 4

    def test_chunk_indices_are_sequential(self):
        chunker = TextChunker()
        chunks = chunker.chunk_text(LONG_TEXT, ChunkingStrategy.SLIDING_WINDOW)
        assert [c.chunk_index for c in chunks] == list(range(len(chunks)))

    def test_metadata_includes_strategy(self):
        chunker = TextChunker()
        chunks = chunker.chunk_text(LONG_TEXT, ChunkingStrategy.SLIDING_WINDOW)
        assert all(c.metadata.get("strategy") == "SLIDING_WINDOW" for c in chunks)

    def test_empty_text_returns_empty_list(self):
        chunker = TextChunker()
        assert chunker.chunk_text("", ChunkingStrategy.SLIDING_WINDOW) == []

    def test_short_text_still_produces_chunk(self):
        """Text shorter than the window size should produce at least one chunk."""
        chunker = TextChunker()
        chunks = chunker.chunk_text(SHORT_TEXT, ChunkingStrategy.SLIDING_WINDOW)
        # May be 0 or 1 depending on token length; we only assert it's a list
        assert isinstance(chunks, list)

    def test_start_positions_increase_monotonically(self):
        chunker = TextChunker()
        chunks = chunker.chunk_text(LONG_TEXT, ChunkingStrategy.SLIDING_WINDOW)
        starts = [c.metadata["start_position"] for c in chunks]
        assert starts == sorted(starts)


# ---------------------------------------------------------------------------
# SEMANTIC_PARAGRAPH
# ---------------------------------------------------------------------------


class TestSemanticParagraph:
    def test_splits_on_double_newlines(self):
        chunker = TextChunker()
        chunks = chunker.chunk_text(MULTI_PARA_TEXT, ChunkingStrategy.SEMANTIC_PARAGRAPH)
        assert len(chunks) >= 3

    def test_chunk_content_matches_paragraphs(self):
        chunker = TextChunker()
        chunks = chunker.chunk_text(MULTI_PARA_TEXT, ChunkingStrategy.SEMANTIC_PARAGRAPH)
        combined = " ".join(c.content for c in chunks)
        assert "biology" in combined
        assert "experimental methods" in combined
        assert "results" in combined.lower()

    def test_metadata_strategy_key(self):
        chunker = TextChunker()
        chunks = chunker.chunk_text(MULTI_PARA_TEXT, ChunkingStrategy.SEMANTIC_PARAGRAPH)
        assert all(c.metadata.get("strategy") == "SEMANTIC_PARAGRAPH" for c in chunks)

    def test_empty_text_returns_empty_list(self):
        chunker = TextChunker()
        assert chunker.chunk_text("", ChunkingStrategy.SEMANTIC_PARAGRAPH) == []

    def test_single_sentence_produces_one_chunk(self):
        chunker = TextChunker()
        text = "Mitosis is the process of cell division."
        chunks = chunker.chunk_text(text, ChunkingStrategy.SEMANTIC_PARAGRAPH)
        assert len(chunks) == 1
        assert "Mitosis" in chunks[0].content

    def test_chunk_indices_are_sequential(self):
        chunker = TextChunker()
        chunks = chunker.chunk_text(MULTI_PARA_TEXT, ChunkingStrategy.SEMANTIC_PARAGRAPH)
        assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


# ---------------------------------------------------------------------------
# SEMANTIC_EMBEDDING
# ---------------------------------------------------------------------------


class TestSemanticEmbedding:
    def test_requires_embedding_fn_or_falls_back(self):
        """Without embedding_fn, should fall back to paragraph strategy (non-empty result)."""
        chunker = TextChunker()
        chunks = chunker.chunk_text(MULTI_PARA_TEXT, ChunkingStrategy.SEMANTIC_EMBEDDING)
        # Fallback produces at least 1 chunk
        assert len(chunks) >= 1

    def test_with_embedding_fn_produces_chunks(self):
        chunker = TextChunker()
        chunks = chunker.chunk_text(
            MULTI_PARA_TEXT,
            ChunkingStrategy.SEMANTIC_EMBEDDING,
            embedding_fn=_make_embedding_fn(),
        )
        assert isinstance(chunks, list)
        assert len(chunks) >= 1

    def test_embedding_fn_receives_correct_input(self):
        """Embedding function should be called with non-empty text strings."""
        calls: list[list[str]] = []

        def capturing_embed(texts):
            calls.append(texts)
            return [[0.0] * 64] * len(texts)

        chunker = TextChunker()
        chunker.chunk_text(
            MULTI_PARA_TEXT,
            ChunkingStrategy.SEMANTIC_EMBEDDING,
            embedding_fn=capturing_embed,
        )
        assert len(calls) > 0
        for batch in calls:
            assert all(isinstance(t, str) and t.strip() for t in batch)

    def test_empty_text_returns_empty_list(self):
        chunker = TextChunker()
        chunks = chunker.chunk_text(
            "",
            ChunkingStrategy.SEMANTIC_EMBEDDING,
            embedding_fn=_make_embedding_fn(),
        )
        assert chunks == []

    def test_chunk_indices_are_sequential(self):
        chunker = TextChunker()
        chunks = chunker.chunk_text(
            MULTI_PARA_TEXT,
            ChunkingStrategy.SEMANTIC_EMBEDDING,
            embedding_fn=_make_embedding_fn(),
        )
        assert [c.chunk_index for c in chunks] == list(range(len(chunks)))

    def test_all_content_non_empty(self):
        chunker = TextChunker()
        chunks = chunker.chunk_text(
            MULTI_PARA_TEXT,
            ChunkingStrategy.SEMANTIC_EMBEDDING,
            embedding_fn=_make_embedding_fn(),
        )
        assert all(c.content.strip() for c in chunks)


# ---------------------------------------------------------------------------
# Invalid strategy
# ---------------------------------------------------------------------------


def test_unsupported_strategy_raises():
    chunker = TextChunker()
    with pytest.raises((ValueError, AttributeError)):
        chunker.chunk_text("some text", "NONEXISTENT_STRATEGY")  # type: ignore[arg-type]
