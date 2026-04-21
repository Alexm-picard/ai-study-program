"""Shared utilities for pgvector column handling."""

from typing import Optional


def parse_embedding_text(text: Optional[str]) -> Optional[list[float]]:
    """Parse a pgvector text representation back to a list of floats.

    pgvector returns embeddings as ``[0.1,0.2,...]`` when cast to ``::text``.
    Returns None if the input is None, empty, or unparseable.
    """
    if not text:
        return None
    try:
        return [float(x) for x in text.strip("[]").split(",")]
    except (ValueError, AttributeError):
        return None
