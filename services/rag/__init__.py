"""RAG package — exports the public surface used by the rest of the app."""

from services.rag.engine import ChunkReference, RAGQueryEngine, RAGResponse
from services.rag.prompts import TutoringMode

_rag_engine_instance: RAGQueryEngine | None = None


def get_rag_engine() -> RAGQueryEngine:
    """Return the RAGQueryEngine singleton."""
    global _rag_engine_instance
    if _rag_engine_instance is None:
        _rag_engine_instance = RAGQueryEngine()
    return _rag_engine_instance


__all__ = ["RAGQueryEngine", "RAGResponse", "ChunkReference", "TutoringMode", "get_rag_engine"]
