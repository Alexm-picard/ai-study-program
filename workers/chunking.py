"""
Text chunking algorithms for document processing.

This module provides various chunking strategies to split text into
manageable segments for embedding generation and retrieval.

Strategies:
- FIXED_SIZE: Token-count windows with overlap.  Best for OCR / audio transcripts.
- SLIDING_WINDOW: Sliding token window with configurable stride.
- SEMANTIC_PARAGRAPH: Simple paragraph-boundary splitting (legacy).
- SEMANTIC_EMBEDDING: **True semantic chunking** — splits text into sentences,
  embeds each sentence, then detects topic boundaries where consecutive
  sentence embeddings diverge.  Produces chunks that respect topical coherence.
"""

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import tiktoken

from models.document import ChunkingStrategy

logger = logging.getLogger(__name__)

# Type alias for the embedding function injected into semantic chunking.
# Accepts a list of texts, returns a list of float-vectors.
EmbeddingFn = Callable[[list[str]], list[list[float]]]


@dataclass
class ChunkData:
    """Data class for a text chunk."""

    content: str
    chunk_index: int
    token_count: int
    metadata: dict[str, Any]


class TextChunker:
    """Service for chunking text using various strategies."""

    def __init__(self, encoding_name: str = "cl100k_base"):
        """
        Initialize the text chunker.

        Args:
            encoding_name: Tiktoken encoding name (default: cl100k_base for GPT-4)
        """
        self.encoding = tiktoken.get_encoding(encoding_name)

    def chunk_text(
        self,
        text: str,
        strategy: ChunkingStrategy,
        embedding_fn: EmbeddingFn | None = None,
    ) -> list[ChunkData]:
        """
        Chunk text using the specified strategy.

        Args:
            text: Text to chunk
            strategy: Chunking strategy to use
            embedding_fn: Required for SEMANTIC_EMBEDDING — callable that
                accepts a list of strings and returns a list of embedding
                vectors.  Ignored by other strategies.

        Returns:
            List of ChunkData objects
        """
        if not text or not text.strip():
            return []

        if strategy == ChunkingStrategy.FIXED_SIZE:
            return self._chunk_fixed_size(text)
        elif strategy == ChunkingStrategy.SLIDING_WINDOW:
            return self._chunk_sliding_window(text)
        elif strategy == ChunkingStrategy.SEMANTIC_PARAGRAPH:
            return self._chunk_semantic_paragraph(text)
        elif strategy == ChunkingStrategy.SEMANTIC_EMBEDDING:
            if embedding_fn is None:
                logger.warning(
                    "SEMANTIC_EMBEDDING requested without embedding_fn; "
                    "falling back to SEMANTIC_PARAGRAPH"
                )
                return self._chunk_semantic_paragraph(text)
            return self._chunk_semantic_embedding(text, embedding_fn)
        else:
            raise ValueError(f"Unsupported chunking strategy: {strategy}")

    def _chunk_fixed_size(
        self, text: str, chunk_size: int = 500, overlap: int = 50
    ) -> list[ChunkData]:
        """
        Chunk text using fixed-size strategy with overlap.

        Args:
            text: Text to chunk
            chunk_size: Number of tokens per chunk (default: 500)
            overlap: Number of overlapping tokens (default: 50)

        Returns:
            List of ChunkData objects
        """
        tokens = self.encoding.encode(text)
        chunks = []
        position = 0
        chunk_index = 0

        while position < len(tokens):
            # Get chunk tokens
            end_position = min(position + chunk_size, len(tokens))
            chunk_tokens = tokens[position:end_position]

            # Decode back to text
            chunk_content = self.encoding.decode(chunk_tokens)

            # Create chunk data
            chunk = ChunkData(
                content=chunk_content,
                chunk_index=chunk_index,
                token_count=len(chunk_tokens),
                metadata={
                    "start_position": position,
                    "end_position": end_position,
                    "strategy": "FIXED_SIZE",
                },
            )

            chunks.append(chunk)

            # Move position forward (with overlap)
            position += chunk_size - overlap
            chunk_index += 1

        return chunks

    def _chunk_sliding_window(
        self, text: str, window_size: int = 400, stride: int = 200
    ) -> list[ChunkData]:
        """
        Chunk text using sliding window strategy.

        Args:
            text: Text to chunk
            window_size: Size of the sliding window in tokens (default: 400)
            stride: Number of tokens to move the window (default: 200)

        Returns:
            List of ChunkData objects
        """
        tokens = self.encoding.encode(text)
        chunks = []
        position = 0
        chunk_index = 0

        while position + window_size <= len(tokens):
            # Get window tokens
            chunk_tokens = tokens[position : position + window_size]

            # Decode back to text
            chunk_content = self.encoding.decode(chunk_tokens)

            # Create chunk data
            chunk = ChunkData(
                content=chunk_content,
                chunk_index=chunk_index,
                token_count=len(chunk_tokens),
                metadata={
                    "start_position": position,
                    "end_position": position + window_size,
                    "strategy": "SLIDING_WINDOW",
                },
            )

            chunks.append(chunk)

            # Move window forward
            position += stride
            chunk_index += 1

        # Handle remaining tokens if any
        if position < len(tokens):
            remaining_tokens = tokens[position:]
            if len(remaining_tokens) > 0:
                chunk_content = self.encoding.decode(remaining_tokens)
                chunk = ChunkData(
                    content=chunk_content,
                    chunk_index=chunk_index,
                    token_count=len(remaining_tokens),
                    metadata={
                        "start_position": position,
                        "end_position": len(tokens),
                        "strategy": "SLIDING_WINDOW",
                    },
                )
                chunks.append(chunk)

        return chunks

    def _chunk_semantic_paragraph(self, text: str) -> list[ChunkData]:
        """
        Chunk text by paragraph boundaries.

        Args:
            text: Text to chunk

        Returns:
            List of ChunkData objects
        """
        # Split by paragraph boundaries (double newline or more)
        paragraphs = re.split(r"\n\s*\n", text)

        chunks = []
        chunk_index = 0

        for paragraph in paragraphs:
            paragraph = paragraph.strip()

            if not paragraph:
                continue

            # Count tokens
            tokens = self.encoding.encode(paragraph)

            # Extract section title if present (first line if it looks like a header)
            lines = paragraph.split("\n")
            section_title = None

            if lines and len(lines[0]) < 100 and not lines[0].endswith("."):
                # Likely a header
                section_title = lines[0].strip()

            # Create chunk data
            chunk = ChunkData(
                content=paragraph,
                chunk_index=chunk_index,
                token_count=len(tokens),
                metadata={
                    "strategy": "SEMANTIC_PARAGRAPH",
                    "section_title": section_title,
                },
            )

            chunks.append(chunk)
            chunk_index += 1

        return chunks

    # ------------------------------------------------------------------
    # SEMANTIC_EMBEDDING — true topic-boundary detection
    # ------------------------------------------------------------------

    @staticmethod
    def _split_sentences(text: str) -> list[str]:
        """Split text into sentences using regex boundary detection.

        Handles common abbreviations (Mr., Dr., etc.) and decimal numbers
        to avoid false splits.  Falls back to newline splitting for text
        that has no sentence-ending punctuation.
        """
        # Replace common abbreviations to avoid false splits
        cleaned = text
        for abbrev in (
            "Mr.",
            "Mrs.",
            "Ms.",
            "Dr.",
            "Prof.",
            "Inc.",
            "Ltd.",
            "Jr.",
            "Sr.",
            "vs.",
            "e.g.",
            "i.e.",
        ):
            cleaned = cleaned.replace(abbrev, abbrev.replace(".", "<DOT>"))

        # Split on sentence-ending punctuation followed by whitespace
        raw = re.split(r"(?<=[.!?])\s+", cleaned)

        # Restore abbreviation dots
        sentences = [s.replace("<DOT>", ".").strip() for s in raw if s.strip()]

        # If splitting produced only 1 sentence, try newline splitting
        if len(sentences) <= 1:
            sentences = [s.strip() for s in text.split("\n") if s.strip()]

        return sentences

    @staticmethod
    def _cosine_similarity(a: list[float], b: list[float]) -> float:
        """Compute cosine similarity between two vectors."""
        import math

        dot = sum(x * y for x, y in zip(a, b, strict=False))
        norm_a = math.sqrt(sum(x * x for x in a))
        norm_b = math.sqrt(sum(x * x for x in b))
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)

    def _chunk_semantic_embedding(
        self,
        text: str,
        embedding_fn: EmbeddingFn,
        min_chunk_tokens: int = 100,
        max_chunk_tokens: int = 500,
    ) -> list[ChunkData]:
        """Chunk text by detecting topic boundaries via embedding similarity.

        Algorithm:
        1. Split text into sentences.
        2. Embed every sentence using the injected ``embedding_fn``.
        3. Compute cosine similarity between consecutive sentence embeddings.
        4. Identify breakpoints where similarity drops below a dynamic
           threshold (mean - 1 std of all similarities).
        5. Group sentences between breakpoints into chunks.
        6. Enforce min/max token limits by merging small chunks and
           splitting oversized ones.

        Args:
            text: Full document text.
            embedding_fn: Callable that embeds a batch of strings.
            min_chunk_tokens: Merge chunks smaller than this.
            max_chunk_tokens: Split chunks larger than this.

        Returns:
            List of ChunkData with ``strategy: SEMANTIC_EMBEDDING``.
        """
        sentences = self._split_sentences(text)
        if not sentences:
            return []

        # Short-circuit: if <=3 sentences, return as single chunk
        if len(sentences) <= 3:
            content = " ".join(sentences)
            tokens = self.encoding.encode(content)
            return [
                ChunkData(
                    content=content,
                    chunk_index=0,
                    token_count=len(tokens),
                    metadata={"strategy": "SEMANTIC_EMBEDDING", "breakpoints": []},
                )
            ]

        # Step 2: Embed all sentences in one batch call
        embeddings = embedding_fn(sentences)

        # Step 3: Compute consecutive cosine similarities
        similarities: list[float] = []
        for i in range(len(embeddings) - 1):
            sim = self._cosine_similarity(embeddings[i], embeddings[i + 1])
            similarities.append(sim)

        # Step 4: Dynamic threshold — mean minus 1 std deviation
        if similarities:
            mean_sim = sum(similarities) / len(similarities)
            variance = sum((s - mean_sim) ** 2 for s in similarities) / len(similarities)
            std_sim = variance**0.5
            threshold = mean_sim - std_sim
        else:
            threshold = 0.5

        breakpoints = [i + 1 for i, sim in enumerate(similarities) if sim < threshold]

        logger.info(
            "Semantic chunking: %d sentences, %d breakpoints detected "
            "(threshold=%.3f, mean_sim=%.3f)",
            len(sentences),
            len(breakpoints),
            threshold,
            mean_sim if similarities else 0.0,
        )

        # Step 5: Group sentences into chunks at breakpoints
        raw_groups: list[list[str]] = []
        prev = 0
        for bp in breakpoints:
            group = sentences[prev:bp]
            if group:
                raw_groups.append(group)
            prev = bp
        # Last group
        if prev < len(sentences):
            raw_groups.append(sentences[prev:])

        # Step 6: Enforce size limits
        chunks: list[ChunkData] = []
        chunk_index = 0

        for group in raw_groups:
            content = " ".join(group)
            token_count = len(self.encoding.encode(content))

            if token_count > max_chunk_tokens:
                # Split oversized group using fixed-size fallback
                sub_chunks = self._chunk_fixed_size(
                    content, chunk_size=max_chunk_tokens, overlap=50
                )
                for sc in sub_chunks:
                    sc.chunk_index = chunk_index
                    sc.metadata["strategy"] = "SEMANTIC_EMBEDDING"
                    sc.metadata["split_reason"] = "oversized"
                    chunks.append(sc)
                    chunk_index += 1
            elif token_count < min_chunk_tokens and chunks:
                # Merge into previous chunk
                prev_chunk = chunks[-1]
                merged_content = prev_chunk.content + " " + content
                merged_tokens = len(self.encoding.encode(merged_content))
                if merged_tokens <= max_chunk_tokens:
                    prev_chunk.content = merged_content
                    prev_chunk.token_count = merged_tokens
                    prev_chunk.metadata["merge_count"] = (
                        prev_chunk.metadata.get("merge_count", 1) + 1
                    )
                else:
                    # Can't merge — emit as-is
                    chunks.append(
                        ChunkData(
                            content=content,
                            chunk_index=chunk_index,
                            token_count=token_count,
                            metadata={"strategy": "SEMANTIC_EMBEDDING"},
                        )
                    )
                    chunk_index += 1
            else:
                chunks.append(
                    ChunkData(
                        content=content,
                        chunk_index=chunk_index,
                        token_count=token_count,
                        metadata={"strategy": "SEMANTIC_EMBEDDING"},
                    )
                )
                chunk_index += 1

        # Re-index after merges
        for i, chunk in enumerate(chunks):
            chunk.chunk_index = i

        return chunks

    def count_tokens(self, text: str) -> int:
        """
        Count the number of tokens in text.

        Args:
            text: Text to count tokens for

        Returns:
            Number of tokens
        """
        return len(self.encoding.encode(text))
