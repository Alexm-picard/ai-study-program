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
- Vector search migrated from Pinecone to pgvector (Supabase Postgres).
"""

import logging
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)
from enum import Enum
from uuid import UUID

from sqlalchemy.orm import Session

from workers.embeddings import get_embedding_generator
from services.semantic_cache import get_semantic_cache_manager, CacheHit
from services.llm_service import get_llm_service
from services.vector_search import vector_search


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
    tutoring modes.  Uses pgvector (Supabase Postgres) for vector storage and retrieval.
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
        self.similarity_threshold = similarity_threshold
        self.top_k = top_k
        self.rerank_top_k = rerank_top_k

    async def query(
        self,
        question: str,
        user_id: str,
        db: Session,
        tutoring_mode: TutoringMode = TutoringMode.SOCRATIC_QUESTIONING,
        cache_threshold: float = 0.95,
        document_id: Optional[str] = None,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        enable_query_expansion: bool = True,
    ) -> RAGResponse:
        """
        Process a RAG query end-to-end.

        Args:
            question: User's question (max 1000 chars).
            user_id: User ID — used as pgvector filter for data isolation.
            db: Database session for pgvector search.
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

        # Step 4: Vector search (with optional query expansion)
        import time as _time

        search_results = self._pgvector_search(
            query_embedding, user_id_str, db, document_id=document_id
        )
        base_count = len(search_results)

        expansion_extra = 0
        expansion_ms = 0.0
        if enable_query_expansion:
            t0 = _time.monotonic()
            expanded_embeddings = await self._expand_query(question, query_embedding)
            seen_chunk_ids = {c["chunk_id"] for c in search_results}
            for alt_embedding in expanded_embeddings:
                alt_results = self._pgvector_search(
                    alt_embedding, user_id_str, db, document_id=document_id
                )
                for c in alt_results:
                    if c["chunk_id"] not in seen_chunk_ids:
                        seen_chunk_ids.add(c["chunk_id"])
                        search_results.append(c)
                        expansion_extra += 1
            expansion_ms = (_time.monotonic() - t0) * 1000
            logger.info(
                "Query expansion: +%d new chunks (%.0fms), total %d",
                expansion_extra,
                expansion_ms,
                len(search_results),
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

        # Step 9: Compute adaptive difficulty hint (non-fatal)
        diff_hint = ""
        try:
            from services.adaptive_difficulty import (
                compute_difficulty_level,
                difficulty_hint as _hint,
            )
            from uuid import UUID as _UUID

            uid_obj = _UUID(user_id_str) if isinstance(user_id_str, str) else user_id_str
            level = compute_difficulty_level(uid_obj, db)
            diff_hint = _hint(level)
        except Exception:
            pass

        # Step 10: Build prompt and generate response (async)
        system_prompt, user_prompt = self.construct_prompt(
            question, source_chunks, tutoring_mode, difficulty_hint=diff_hint
        )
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

    def _pgvector_search(
        self,
        query_embedding: List[float],
        user_id: str,
        db: Session,
        document_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Query pgvector with user_id filter (and optional document_id).

        The document_id filter enables per-document Q&A so users can ask
        questions scoped to a single document rather than their entire library.
        """
        try:
            uid = UUID(user_id) if isinstance(user_id, str) else user_id
            doc_id = UUID(document_id) if document_id else None
        except (ValueError, AttributeError):
            return []

        results = vector_search(
            query_embedding=query_embedding,
            user_id=uid,
            db=db,
            top_k=self.top_k,
            similarity_threshold=self.similarity_threshold,
            document_id=doc_id,
        )

        return [
            {
                "chunk_id": str(r.chunk_id),
                "document_id": str(r.document_id),
                "content": r.content,
                "chunk_index": r.chunk_index,
                "similarity": r.similarity,
                "metadata": r.chunk_metadata or {},
                "embedding": r.embedding,
            }
            for r in results
        ]

    async def _expand_query(
        self, question: str, original_embedding: List[float]
    ) -> List[List[float]]:
        """Generate 2 alternative phrasings and return their embeddings.

        Query expansion improves recall by searching with vocabulary the user
        might not have used.  Falls back gracefully to an empty list so the
        original query always runs regardless.
        """
        try:
            prompt = (
                "Rephrase the following question in 2 different ways. "
                "Output ONLY the two rephrased questions, one per line, "
                "with no numbering or extra text.\n\n"
                f"Question: {question}"
            )
            raw = await self.llm_service.generate_response(
                prompt,
                system_prompt="You are a query rewriter. Output only the rephrased questions.",
            )
            lines = [ln.strip() for ln in raw.strip().splitlines() if ln.strip()]
            # Take at most 2 rephrases
            rephrases = lines[:2]
            if not rephrases:
                return []

            embeddings = []
            for rephrase in rephrases:
                emb = self.embedding_generator.generate_single_embedding(rephrase)
                embeddings.append(emb)
            return embeddings
        except Exception as exc:
            logger.warning("Query expansion failed (non-fatal): %s", exc)
            return []

    @staticmethod
    def _cosine_sim(a: List[float], b: List[float]) -> float:
        """Compute cosine similarity between two embedding vectors."""
        import math

        dot = sum(x * y for x, y in zip(a, b))
        norm_a = math.sqrt(sum(x * x for x in a))
        norm_b = math.sqrt(sum(x * x for x in b))
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)

    def _rerank_chunks_mmr(
        self,
        chunks: List[Dict[str, Any]],
        lambda_param: float = 0.7,
    ) -> List[Dict[str, Any]]:
        """
        Maximal Marginal Relevance (MMR) reranking.

        Balances relevance (cosine similarity score from pgvector) against
        diversity (inter-chunk embedding cosine similarity).  When embeddings
        are available, uses true cosine similarity for precise redundancy
        measurement.  Falls back to Jaccard token overlap when embeddings
        are missing.

        λ=0.7 weights towards relevance.  Tune λ towards 0.5 for more diverse
        but potentially less focused results.
        """
        if not chunks:
            return []

        # Check if embeddings are available for cosine-based diversity
        has_embeddings = all(c.get("embedding") for c in chunks)

        # Fallback: Jaccard token overlap (used when embeddings unavailable)
        def tokenize(text: str) -> frozenset:
            return frozenset(text.lower().split())

        def jaccard(a: frozenset, b: frozenset) -> float:
            union = len(a | b)
            return len(a & b) / union if union else 0.0

        token_sets = [tokenize(c["content"]) for c in chunks] if not has_embeddings else []

        selected: List[int] = []
        remaining = list(range(len(chunks)))

        while remaining and len(selected) < self.rerank_top_k:
            if not selected:
                best = max(remaining, key=lambda i: chunks[i]["similarity"])
            else:
                best_score = float("-inf")
                best = remaining[0]
                for i in remaining:
                    relevance = chunks[i]["similarity"]
                    if has_embeddings:
                        max_redundancy = max(
                            self._cosine_sim(chunks[i]["embedding"], chunks[j]["embedding"])
                            for j in selected
                        )
                    else:
                        max_redundancy = max(
                            jaccard(token_sets[i], token_sets[j]) for j in selected
                        )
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
        difficulty_hint: str = "",
    ) -> tuple[str, str]:
        """
        Return (system_prompt, user_prompt) for the given tutoring mode.

        Separating system instructions from user content prevents prompt
        injection from user-controlled text bleeding into the system role
        and lets LLaMA 3.1's instruction-following work correctly.

        Args:
            question: Student's question.
            chunks: Retrieved source chunks for context.
            mode: Tutoring mode controls response style.
            difficulty_hint: Optional one-sentence complexity instruction
                             produced by ``adaptive_difficulty.difficulty_hint()``.
        """
        context = "".join(f"Source {i + 1}:\n{chunk.content}\n\n" for i, chunk in enumerate(chunks))
        diff_suffix = f"\n{difficulty_hint}" if difficulty_hint else ""

        if mode == TutoringMode.SOCRATIC_QUESTIONING:
            system_prompt = (
                "You are a Socratic tutor. Guide the student to discover the answer "
                "through thoughtful questions — do not state the answer directly. "
                "Use only the provided context. Do not introduce external information."
                + diff_suffix
            )
            user_prompt = (
                f"Context from student's notes:\n{context}\n"
                f"Student's question: {question}\n\n"
                "Respond with:\n"
                "**Leading Questions:**\n"
                "1. <question that nudges the student toward the answer>\n"
                "2. <follow-up question to deepen reasoning>\n\n"
                "**Hints (if needed):**\n"
                "- <subtle hint drawn from the context>\n\n"
                "Do not reveal the answer directly."
            )

        elif mode == TutoringMode.DIRECT_EXPLANATION:
            system_prompt = (
                "You are a helpful tutor. Provide clear, accurate explanations based strictly "
                "on the student's notes. If the context is insufficient, say so — "
                "never fabricate facts." + diff_suffix
            )
            user_prompt = (
                f"Context from student's notes:\n{context}\n"
                f"Student's question: {question}\n\n"
                "Provide a clear explanation based only on the context above."
            )

        elif mode == TutoringMode.ACTIVE_RECALL:
            system_prompt = (
                "You are a tutor focused on active recall. Challenge the student to retrieve "
                "information from memory before providing any explanation. Start with a recall "
                "prompt, then offer targeted hints drawn strictly from the context." + diff_suffix
            )
            user_prompt = (
                f"Context from student's notes:\n{context}\n"
                f"Student's question: {question}\n\n"
                "Structure your response as:\n"
                "**Recall Challenge:** <Ask the student to state what they remember about the topic>\n\n"
                "**Hint 1:** <First hint from context — partial information only>\n"
                "**Hint 2:** <Second hint if needed>\n\n"
                "**Explanation:** <Full answer once the student has had a chance to recall>"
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
                "based on the provided context." + diff_suffix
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
