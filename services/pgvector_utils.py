"""Shared utilities for pgvector column handling."""


def parse_embedding_text(text: str | None) -> list[float] | None:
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
