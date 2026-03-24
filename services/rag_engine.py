"""
RAG (Retrieval-Augmented Generation) query engine.

Changes from previous version:
- `query()` is now `async` — it awaits LLM calls so the asyncio event loop
  is never blocked during the 1–5 second Cloudflare round-trip.
- `_rerank_chunks` replaced by real MMR (Maximal Marginal Relevance) reranking
  using Jaccard token overlap as the inter-chunk similarity metric.  The old
  implementation was a no-op slice; MMR actively selects diverse chunks that
  collectively cover more of the query's information needs.
- `construct_prompt` returns a (system_prompt, user_prompt) tuple so the LLM
  receives them as separate roles.
- Optional `document_id` filter for per-document Q&A.
"""

from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from enum import Enum

from workers.embeddings import get_embedding_generator
from services.semantic_cache import get_semantic_cache_manager, CacheHit
from services.pinecone_client import get_pinecone_index
from services.llm_service import get_llm_service


class TutoringMode(str, Enum):
    """Tutoring mode for RAG responses."""

    SOCRATIC_QUESTIONING = "socratic_questioning"
    DIRECT_EXPLANATION = "direct_explanation"
    ACTIVE_RECALL = "active_recall"
    FLASHCARD_GENERATION = "flashcard_generation"


@dataclass
class ChunkReference:
    """Reference to a source chunk."""

    chunk_id: str
    document_id: str
    content: str
    chunk_index: int
    similarity: float
    metadata: Dict[str, Any]


@dataclass
class RAGResponse:
    """Response from RAG query."""

    answer: str
    source_chunks: List[ChunkReference]
    follow_up_questions: List[str]
    generated_flashcards: List[Dict[str, str]]
    confidence: float
    cached: bool = False


class RAGQueryEngine:
    """
    Async RAG query engine with semantic caching, MMR reranking, and multiple
    tutoring modes.  Uses Pinecone for vector storage and retrieval.
    """

    def __init__(
        self,
        cache_ttl: int = 3600,
        similarity_threshold: float = 0.7,
        top_k: int = 10,
        rerank_top_k: int = 5,
    ):
        self.embedding_generator = get_embedding_generator()
        self.cache_manager = get_semantic_cache_manager(ttl=cache_ttl)
        self.llm_service = get_llm_service()
        self.pinecone_index = get_pinecone_index()
        self.similarity_threshold = similarity_threshold
        self.top_k = top_k
        self.rerank_top_k = rerank_top_k

    async def query(
        self,
        question: str,
        user_id: str,
        tutoring_mode: TutoringMode = TutoringMode.SOCRATIC_QUESTIONING,
        cache_threshold: float = 0.95,
        document_id: Optional[str] = None,
        conversation_history: Optional[List[Dict[str, str]]] = None,
    ) -> RAGResponse:
        """
        Process a RAG query end-to-end.

        Args:
            question: User's question (max 1000 chars).
            user_id: User ID — used as Pinecone metadata filter for data isolation.
            tutoring_mode: Controls response style.
            cache_threshold: Cosine similarity threshold for semantic cache hit.
            document_id: Optional — restrict retrieval to a single document.
            conversation_history: Optional list of prior turns as
                ``{"role": "user"|"assistant", "content": str}`` dicts.
                When provided, cache lookups are skipped — the same question
                asked in a different conversation context deserves a fresh answer.

        Returns:
            RAGResponse with answer, source chunks, follow-ups, and flashcards.
        """
        if not question or len(question) > 1000:
            raise ValueError("Question must be non-empty and at most 1000 characters")

        user_id_str = str(user_id)

        # Cache is bypassed when conversation history is present — the same
        # question in a different conversational context deserves a fresh answer.
        use_cache = not conversation_history

        if use_cache:
            # Step 1: Exact-match cache (fastest path)
            exact = self.cache_manager.check_exact_match_cache(
                query_text=question, user_id=user_id_str
            )
            if isinstance(exact, CacheHit):
                return self._build_response_from_cache(exact.response)

        # Step 2: Generate query embedding
        query_embedding = self.embedding_generator.generate_single_embedding(question)

        if use_cache:
            # Step 3: Semantic cache
            sem = self.cache_manager.check_cache(
                query_embedding=query_embedding,
                user_id=user_id_str,
                threshold=cache_threshold,
            )
            if isinstance(sem, CacheHit):
                return self._build_response_from_cache(sem.response)

        # Step 4: Pinecone vector search
        search_results = self._pinecone_search(
            query_embedding, user_id_str, document_id=document_id
        )

        # Step 5: No relevant chunks
        if not search_results:
            response = RAGResponse(
                answer=(
                    "I don't have enough information in your notes to answer this. "
                    "Try uploading more relevant documents or rephrasing your question."
                ),
                source_chunks=[],
                follow_up_questions=[],
                generated_flashcards=[],
                confidence=0.0,
                cached=False,
            )
            if use_cache:
                self._cache_response(query_embedding, user_id_str, response, question)
            return response

        # Step 6: MMR reranking — select top_k diverse, relevant chunks
        reranked = self._rerank_chunks_mmr(search_results)

        # Step 7: Confidence = average similarity of top-3 after reranking
        confidence = self._calculate_confidence(reranked)

        # Step 8: Build ChunkReference list
        source_chunks = [
            ChunkReference(
                chunk_id=c["chunk_id"],
                document_id=c["document_id"],
                content=c["content"],
                chunk_index=c["chunk_index"],
                similarity=c["similarity"],
                metadata=c["metadata"],
            )
            for c in reranked
        ]

        # Step 9 & 10: Build prompt and generate response (async)
        system_prompt, user_prompt = self.construct_prompt(question, source_chunks, tutoring_mode)
        llm_answer = await self.llm_service.generate_response(
            user_prompt,
            system_prompt=system_prompt,
            conversation_history=conversation_history,
        )

        # Step 11: Extract follow-ups and generate flashcards (async)
        follow_up_questions = self.llm_service.extract_follow_up_questions(llm_answer)
        context_text = "\n\n".join(c.content for c in source_chunks)
        generated_flashcards = await self.llm_service.generate_flashcards(
            question=question,
            answer=llm_answer,
            context=context_text,
        )

        # Step 12: Build response + conditionally cache
        response = RAGResponse(
            answer=llm_answer,
            source_chunks=source_chunks,
            follow_up_questions=follow_up_questions,
            generated_flashcards=generated_flashcards,
            confidence=confidence,
            cached=False,
        )
        if use_cache:
            self._cache_response(query_embedding, user_id_str, response, question)
        return response

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _pinecone_search(
        self,
        query_embedding: List[float],
        user_id: str,
        document_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Query Pinecone with user_id metadata filter (and optional document_id).

        The document_id filter enables per-document Q&A so users can ask
        questions scoped to a single document rather than their entire library.
        """
        pinecone_filter: Dict[str, Any] = {"user_id": {"$eq": user_id}}
        if document_id:
            pinecone_filter["document_id"] = {"$eq": str(document_id)}

        response = self.pinecone_index.query(
            vector=query_embedding,
            top_k=self.top_k,
            filter=pinecone_filter,
            include_metadata=True,
        )

        results = []
        for match in response.get("matches", []):
            score = float(match.get("score", 0.0))
            if score < self.similarity_threshold:
                continue
            meta = match.get("metadata", {})
            results.append(
                {
                    "chunk_id": match["id"],
                    "document_id": meta.get("document_id", ""),
                    "content": meta.get("content", ""),
                    "chunk_index": int(meta.get("chunk_index", 0)),
                    "similarity": score,
                    "metadata": meta,
                }
            )
        return results

    def _rerank_chunks_mmr(
        self,
        chunks: List[Dict[str, Any]],
        lambda_param: float = 0.7,
    ) -> List[Dict[str, Any]]:
        """
        Maximal Marginal Relevance (MMR) reranking.

        Balances relevance (Pinecone cosine score) against diversity
        (dissimilarity to already-selected chunks, measured by Jaccard token
        overlap on chunk content).  This prevents returning 5 chunks that all
        say the same thing and improves LLM answer quality.

        λ=0.7 weights towards relevance.  Tune λ towards 0.5 for more diverse
        but potentially less focused results.

        No external dependencies — only the content snippets stored in Pinecone
        metadata are needed.
        """
        if not chunks:
            return []

        def tokenize(text: str) -> frozenset:
            return frozenset(text.lower().split())

        def jaccard(a: frozenset, b: frozenset) -> float:
            union = len(a | b)
            return len(a & b) / union if union else 0.0

        token_sets = [tokenize(c["content"]) for c in chunks]
        selected: List[int] = []
        remaining = list(range(len(chunks)))

        while remaining and len(selected) < self.rerank_top_k:
            if not selected:
                # First pick: highest Pinecone relevance score
                best = max(remaining, key=lambda i: chunks[i]["similarity"])
            else:
                best_score = float("-inf")
                best = remaining[0]
                for i in remaining:
                    relevance = chunks[i]["similarity"]
                    max_redundancy = max(jaccard(token_sets[i], token_sets[j]) for j in selected)
                    score = lambda_param * relevance - (1 - lambda_param) * max_redundancy
                    if score > best_score:
                        best_score = score
                        best = i
            selected.append(best)
            remaining.remove(best)

        return [chunks[i] for i in selected]

    def _calculate_confidence(self, chunks: List[Dict[str, Any]]) -> float:
        """Average similarity of the top-3 reranked chunks."""
        if not chunks:
            return 0.0
        top = [c["similarity"] for c in chunks[:3]]
        return sum(top) / len(top)

    def _build_response_from_cache(self, response_data: dict) -> RAGResponse:
        return RAGResponse(
            answer=response_data["answer"],
            source_chunks=[ChunkReference(**chunk) for chunk in response_data["source_chunks"]],
            follow_up_questions=response_data["follow_up_questions"],
            generated_flashcards=response_data["generated_flashcards"],
            confidence=response_data["confidence"],
            cached=True,
        )

    def _cache_response(
        self,
        query_embedding: List[float],
        user_id: str,
        response: RAGResponse,
        query_text: str = "",
    ) -> None:
        cache_data = {
            "answer": response.answer,
            "source_chunks": [
                {
                    "chunk_id": c.chunk_id,
                    "document_id": c.document_id,
                    "content": c.content,
                    "chunk_index": c.chunk_index,
                    "similarity": c.similarity,
                    "metadata": c.metadata,
                }
                for c in response.source_chunks
            ],
            "follow_up_questions": response.follow_up_questions,
            "generated_flashcards": response.generated_flashcards,
            "confidence": response.confidence,
        }
        self.cache_manager.store_cache(
            query_embedding=query_embedding,
            response=cache_data,
            user_id=user_id,
            query_text=query_text,
        )

    def construct_prompt(
        self,
        question: str,
        chunks: List[ChunkReference],
        mode: TutoringMode,
    ) -> tuple[str, str]:
        """
        Return (system_prompt, user_prompt) for the given tutoring mode.

        Separating system instructions from user content prevents prompt
        injection from user-controlled text bleeding into the system role
        and lets LLaMA 3.1's instruction-following work correctly.
        """
        context = "".join(f"Source {i + 1}:\n{chunk.content}\n\n" for i, chunk in enumerate(chunks))

        if mode == TutoringMode.SOCRATIC_QUESTIONING:
            system_prompt = (
                "You are a Socratic tutor. Guide the student to discover the answer "
                "through thoughtful questions — do not state the answer directly. "
                "Use only the provided context. Do not introduce external information."
            )
            user_prompt = (
                f"Context from student's notes:\n{context}\n"
                f"Student's question: {question}\n\n"
                "Respond with 2-3 guiding questions that help the student reason to the answer."
            )

        elif mode == TutoringMode.DIRECT_EXPLANATION:
            system_prompt = (
                "You are a helpful tutor. Provide clear, accurate explanations based strictly "
                "on the student's notes. If the context is insufficient, say so — "
                "never fabricate facts."
            )
            user_prompt = (
                f"Context from student's notes:\n{context}\n"
                f"Student's question: {question}\n\n"
                "Provide a clear explanation based only on the context above."
            )

        elif mode == TutoringMode.ACTIVE_RECALL:
            system_prompt = (
                "You are a tutor focused on active recall. First prompt the student to "
                "retrieve information from memory, then give hints drawn from the context."
            )
            user_prompt = (
                f"Context from student's notes:\n{context}\n"
                f"Student's question: {question}\n\n"
                "Ask the student what they remember, then provide hints from the context."
            )

        elif mode == TutoringMode.FLASHCARD_GENERATION:
            system_prompt = (
                "You are a flashcard generator. Produce concise, high-quality flashcards "
                "strictly from the provided context. Format each flashcard as:\n"
                "Q: <question>\nA: <answer>"
            )
            user_prompt = (
                f"Context from student's notes:\n{context}\n"
                "Generate 3-5 flashcards covering the key concepts above."
            )

        else:
            system_prompt = (
                "You are a helpful tutor. Provide clear, accurate explanations "
                "based on the provided context."
            )
            user_prompt = (
                f"Context:\n{context}\n" f"Question: {question}\n\n" "Provide a clear explanation."
            )

        return system_prompt, user_prompt


# Singleton
_rag_engine_instance: RAGQueryEngine | None = None


def get_rag_engine() -> RAGQueryEngine:
    """Get RAG query engine singleton."""
    global _rag_engine_instance
    if _rag_engine_instance is None:
        _rag_engine_instance = RAGQueryEngine()
    return _rag_engine_instance
