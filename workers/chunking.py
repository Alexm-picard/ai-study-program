"""
Text chunking algorithms for document processing.

This module provides various chunking strategies to split text into
manageable segments for embedding generation and retrieval.
"""

import re
from typing import List, Dict, Any
from dataclasses import dataclass
import tiktoken
from models.document import ChunkingStrategy


@dataclass
class ChunkData:
    """Data class for a text chunk."""

    content: str
    chunk_index: int
    token_count: int
    metadata: Dict[str, Any]


class TextChunker:
    """Service for chunking text using various strategies."""

    def __init__(self, encoding_name: str = "cl100k_base"):
        """
        Initialize the text chunker.

        Args:
            encoding_name: Tiktoken encoding name (default: cl100k_base for GPT-4)
        """
        self.encoding = tiktoken.get_encoding(encoding_name)

    def chunk_text(self, text: str, strategy: ChunkingStrategy) -> List[ChunkData]:
        """
        Chunk text using the specified strategy.

        Args:
            text: Text to chunk
            strategy: Chunking strategy to use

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
        else:
            raise ValueError(f"Unsupported chunking strategy: {strategy}")

    def _chunk_fixed_size(
        self, text: str, chunk_size: int = 500, overlap: int = 50
    ) -> List[ChunkData]:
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
    ) -> List[ChunkData]:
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

    def _chunk_semantic_paragraph(self, text: str) -> List[ChunkData]:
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

    def count_tokens(self, text: str) -> int:
        """
        Count the number of tokens in text.

        Args:
            text: Text to count tokens for

        Returns:
            Number of tokens
        """
        return len(self.encoding.encode(text))
