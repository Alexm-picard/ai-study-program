"""LangChain BaseRetriever wrapper around the pgvector vector_search() function.

Wrapping the existing pgvector search in LangChain's retriever interface enables:
1. Drop-in use in any LCEL chain via the ``|`` operator.
2. Future swapping to other retrieval backends (Pinecone, Weaviate, etc.) without
   changing the chain definition.
3. Integration with LangChain's contextual compression, multi-query retrieval, and
   other retriever middleware.

Usage::

    from services.langchain_retriever import PgvectorRetriever
    retriever = PgvectorRetriever(user_id=uid, db=db)
    docs = retriever.invoke("What is gradient descent?")
"""

import logging
from typing import Any, List
from uuid import UUID

logger = logging.getLogger(__name__)

try:
    from langchain_core.documents import Document
    from langchain_core.retrievers import BaseRetriever
    from langchain_core.callbacks import CallbackManagerForRetrieverRun

    _LANGCHAIN_AVAILABLE = True
except ImportError:
    _LANGCHAIN_AVAILABLE = False
    BaseRetriever = object  # type: ignore[misc,assignment]


if _LANGCHAIN_AVAILABLE:

    class PgvectorRetriever(BaseRetriever):
        """LangChain retriever backed by pgvector cosine-similarity search.

        Wraps ``services.vector_search.vector_search()`` and converts the
        result rows into ``langchain_core.documents.Document`` objects so the
        retriever slots into LCEL chains transparently.

        Attributes:
            user_id: UUID of the authenticated user — enforces data isolation.
            db: Active SQLAlchemy session used for the pgvector query.
            top_k: Number of candidate chunks to retrieve (pre-rerank).
            similarity_threshold: Minimum cosine similarity (0.0–1.0).
            document_id: Optional document UUID to scope retrieval to one doc.
        """

        user_id: UUID
        db: Any  # Session — Any to avoid pydantic complaining about arbitrary types
        top_k: int = 10
        similarity_threshold: float = 0.7
        document_id: Any = None  # Optional[UUID]

        class Config:
            arbitrary_types_allowed = True

        def _get_relevant_documents(
            self,
            query: str,
            *,
            run_manager: CallbackManagerForRetrieverRun,
        ) -> List[Document]:
            """Embed query and retrieve relevant chunks from pgvector."""
            from workers.embeddings import get_embedding_generator

            embedding_generator = get_embedding_generator()
            query_embedding = embedding_generator.generate_single_embedding(query)

            return self._search(query_embedding)

        def _search(self, query_embedding: List[float]) -> List[Document]:
            """Run vector_search and convert results to LangChain Documents."""
            from services.vector_search import vector_search

            results = vector_search(
                query_embedding=query_embedding,
                user_id=self.user_id,
                db=self.db,
                top_k=self.top_k,
                similarity_threshold=self.similarity_threshold,
                document_id=self.document_id,
            )

            return [
                Document(
                    page_content=r.content,
                    metadata={
                        "chunk_id": str(r.chunk_id),
                        "document_id": str(r.document_id),
                        "chunk_index": r.chunk_index,
                        "similarity": r.similarity,
                        **(r.chunk_metadata or {}),
                    },
                )
                for r in results
            ]

        def search_with_embedding(self, query_embedding: List[float]) -> List[Document]:
            """Retrieve using a pre-computed embedding (skips re-embedding)."""
            return self._search(query_embedding)

else:

    class PgvectorRetriever:  # type: ignore[no-redef]
        """Stub when langchain-core is not installed."""

        def __init__(self, **kwargs: Any) -> None:
            raise ImportError(
                "langchain-core is required. Install it with: pip install langchain-core>=0.3.0"
            )
