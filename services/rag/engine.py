"""RAGQueryEngine — orchestration layer."""

import logging
import time as _time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from services.llm_service import get_llm_service
from services.rag.expansion import ExpansionCache, expand_query
from services.rag.mmr import rerank_chunks_mmr
from services.rag.prompts import TutoringMode, construct_prompt, sanitize_llm_output
from services.semantic_cache import CacheHit, get_semantic_cache_manager
from services.vector_search import vector_search, vector_search_multi
from workers.embeddings import get_embedding_generator

logger = logging.getLogger(__name__)


@dataclass
class ChunkReference:
    chunk_id: str
    document_id: str
    content: str
    chunk_index: int
    similarity: float
    metadata: dict[str, Any]


@dataclass
class RAGResponse:
    answer: str
    source_chunks: list[ChunkReference]
    follow_up_questions: list[str]
    generated_flashcards: list[dict[str, str]]
    confidence: float
    cached: bool = False


class RAGQueryEngine:
    """Async RAG query engine with semantic caching, MMR reranking, and tutoring modes."""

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
        self._expansion_cache = ExpansionCache()

    async def query(
        self,
        question: str,
        user_id: str,
        db: Session,
        tutoring_mode: TutoringMode = TutoringMode.SOCRATIC_QUESTIONING,
        cache_threshold: float = 0.95,
        document_id: str | None = None,
        conversation_history: list[dict[str, str]] | None = None,
        enable_query_expansion: bool = True,
    ) -> RAGResponse:
        if not question or len(question) > 1000:
            raise ValueError("Question must be non-empty and at most 1000 characters")

        from api.correlation import request_id_var as _req_id_var
        from api.tracing import add_stage as _add_stage

        # Metrics import is best-effort: a failed import here must never
        # break the RAG pipeline, so wrap every publish in a local helper.
        try:
            from api import app_metrics as _m
        except Exception:  # pragma: no cover - defensive
            _m = None  # type: ignore[assignment]

        def _observe_query(status_label: str, start: float) -> None:
            if _m is None:
                return
            try:
                _m.rag_query_duration_seconds.labels(cache_status=status_label).observe(
                    _time.monotonic() - start
                )
            except Exception:
                pass

        _req_id = _req_id_var.get("-")
        _query_start = _time.monotonic()
        # Callers pass either a string (Clerk sub claim) or a UUID (internal PK).
        # Normalize to both forms once so downstream cache + vector search calls
        # don't have to think about it.
        user_id_uuid = user_id if isinstance(user_id, UUID) else UUID(user_id)
        user_id_str = str(user_id_uuid)
        use_cache = not conversation_history

        if use_cache:
            _t = _time.monotonic()
            exact = self.cache_manager.check_exact_match_cache(question, user_id_uuid)
            _add_stage(_req_id, "cache_check", round((_time.monotonic() - _t) * 1000))
            if isinstance(exact, CacheHit):
                if _m is not None:
                    try:
                        _m.rag_cache_hits_total.labels(cache_type="exact").inc()
                    except Exception:
                        pass
                _observe_query("exact_hit", _query_start)
                return self._build_response_from_cache(exact.response)

        _t = _time.monotonic()
        query_embedding = self.embedding_generator.generate_single_embedding(question)
        _add_stage(_req_id, "embed", round((_time.monotonic() - _t) * 1000))

        if use_cache:
            _t = _time.monotonic()
            sem = self.cache_manager.check_cache(query_embedding, user_id_uuid, cache_threshold)
            _add_stage(_req_id, "semantic_cache", round((_time.monotonic() - _t) * 1000))
            if isinstance(sem, CacheHit):
                if _m is not None:
                    try:
                        _m.rag_cache_hits_total.labels(cache_type="semantic").inc()
                    except Exception:
                        pass
                _observe_query("semantic_hit", _query_start)
                return self._build_response_from_cache(sem.response)
            if _m is not None:
                try:
                    _m.rag_cache_misses_total.inc()
                except Exception:
                    pass

        _expansion_cache_hit = False
        expanded: list[list[float]] = []
        if enable_query_expansion:
            t_exp = _time.monotonic()
            hits_before = self._expansion_cache.hit_count
            expanded = await expand_query(
                question, self.llm_service, self.embedding_generator, self._expansion_cache
            )
            _expansion_cache_hit = self._expansion_cache.hit_count > hits_before
            _add_stage(_req_id, "query_expansion", round((_time.monotonic() - t_exp) * 1000))

        _t = _time.monotonic()
        # Single-round-trip pgvector search over [base, *expanded] using
        # LEAST() over the cosine distances — avoids N+1 SQL calls when
        # query expansion is active.
        search_results = self._pgvector_search_multi(
            [query_embedding, *expanded], user_id_str, db, document_id
        )
        _add_stage(_req_id, "vector_search", round((_time.monotonic() - _t) * 1000))
        if expanded:
            logger.info(
                "Query expansion: %d variants + base → %d chunks",
                len(expanded),
                len(search_results),
            )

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
            )
            if use_cache:
                self._cache_response(query_embedding, user_id_uuid, response, question)
            return response

        _t = _time.monotonic()
        reranked = rerank_chunks_mmr(search_results, self.rerank_top_k)
        _add_stage(_req_id, "mmr_rerank", round((_time.monotonic() - _t) * 1000))

        confidence = self._calculate_confidence(reranked)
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

        diff_hint = ""
        try:
            from services.adaptive_difficulty import compute_difficulty_level
            from services.adaptive_difficulty import difficulty_hint as _hint

            diff_hint = _hint(compute_difficulty_level(user_id_uuid, db))
        except ImportError:
            pass
        except Exception as exc:
            logger.warning("Adaptive difficulty failed, using default hint: %s", exc, exc_info=True)

        system_prompt, user_prompt = construct_prompt(
            question, source_chunks, tutoring_mode, diff_hint
        )
        _t = _time.monotonic()
        llm_answer = await self.llm_service.generate_response(
            user_prompt, system_prompt=system_prompt, conversation_history=conversation_history
        )
        _add_stage(_req_id, "llm_call", round((_time.monotonic() - _t) * 1000))

        # Output-boundary defence — strip any system-prompt echoes the
        # model may have produced despite the sealed-block instructions.
        llm_answer = sanitize_llm_output(llm_answer)

        follow_up_questions = self.llm_service.extract_follow_up_questions(llm_answer)
        generated_flashcards = await self.llm_service.generate_flashcards(
            question=question,
            answer=llm_answer,
            context="\n\n".join(c.content for c in source_chunks),
        )

        response = RAGResponse(
            answer=llm_answer,
            source_chunks=source_chunks,
            follow_up_questions=follow_up_questions,
            generated_flashcards=generated_flashcards,
            confidence=confidence,
        )
        if use_cache:
            self._cache_response(query_embedding, user_id_uuid, response, question)

        try:
            from services.ab_testing import RAG_QUERY_EXPERIMENT, get_experiment_manager

            exp = get_experiment_manager()
            variant = exp.assign_variant(user_id_str, RAG_QUERY_EXPERIMENT)
            exp.record_rag_outcome(
                user_id=user_id_str,
                experiment=RAG_QUERY_EXPERIMENT,
                variant=variant,
                metrics={
                    "retrieval_latency_ms": (_time.monotonic() - _query_start) * 1000,
                    "chunk_count": len(source_chunks),
                    "confidence": confidence,
                    "cache_hit": False,
                    "expansion_cache_hit": _expansion_cache_hit,
                },
            )
        except ImportError:
            pass
        except Exception as exc:
            logger.warning("A/B outcome tracking failed: %s", exc, exc_info=True)

        _observe_query("miss", _query_start)
        return response

    def _rerank_chunks_mmr(self, chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return rerank_chunks_mmr(chunks, self.rerank_top_k)

    def construct_prompt(
        self,
        question: str,
        chunks: list[ChunkReference],
        mode: TutoringMode,
        difficulty_hint: str = "",
    ) -> tuple[str, str]:
        return construct_prompt(question, chunks, mode, difficulty_hint)

    def _pgvector_search(
        self,
        query_embedding: list[float],
        user_id: str,
        db: Session,
        document_id: str | None = None,
    ) -> list[dict[str, Any]]:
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

    def _pgvector_search_multi(
        self,
        query_embeddings: list[list[float]],
        user_id: str,
        db: Session,
        document_id: str | None = None,
    ) -> list[dict[str, Any]]:
        try:
            uid = UUID(user_id) if isinstance(user_id, str) else user_id
            doc_id = UUID(document_id) if document_id else None
        except (ValueError, AttributeError):
            return []
        if not query_embeddings:
            return []
        results = vector_search_multi(
            query_embeddings=query_embeddings,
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

    @staticmethod
    def _calculate_confidence(chunks: list[dict[str, Any]]) -> float:
        if not chunks:
            return 0.0
        top = [float(c["similarity"]) for c in chunks[:3]]
        return sum(top) / len(top)

    def _build_response_from_cache(self, response_data: dict) -> RAGResponse:
        return RAGResponse(
            answer=response_data["answer"],
            source_chunks=[ChunkReference(**c) for c in response_data["source_chunks"]],
            follow_up_questions=response_data["follow_up_questions"],
            generated_flashcards=response_data["generated_flashcards"],
            confidence=response_data["confidence"],
            cached=True,
        )

    async def stream_query(
        self,
        question: str,
        user_id: str,
        db: Session,
        tutoring_mode: TutoringMode,
        document_id: str | None = None,
    ) -> AsyncIterator[Any]:
        """Stream LLM tokens for *question*, yielding each token as a string.

        Runs the full embed → search → rerank → prompt pipeline, then yields
        tokens from ``llm_service.stream_response``.  A final ``None`` sentinel
        is yielded with the confidence score so callers can emit a ``done``
        event without accessing private attributes.

        Usage::

            async for token in rag_engine.stream_query(...):
                if token is None:
                    break
                yield token
        """
        query_embedding = self.embedding_generator.generate_single_embedding(question)
        search_results = self._pgvector_search(
            query_embedding, user_id, db, document_id=document_id
        )
        reranked = self._rerank_chunks_mmr(search_results)
        confidence = self._calculate_confidence(reranked)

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
        system_prompt, user_prompt = construct_prompt(question, source_chunks, tutoring_mode)

        async for token in self.llm_service.stream_response(
            user_prompt, system_prompt=system_prompt
        ):
            yield token

        # Sentinel: signals completion and carries metadata
        yield {"done": True, "confidence": confidence}

    def _cache_response(
        self,
        query_embedding: list[float],
        user_id: UUID,
        response: RAGResponse,
        query_text: str = "",
    ) -> None:
        self.cache_manager.store_cache(
            query_embedding=query_embedding,
            response={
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
            },
            user_id=user_id,
            query_text=query_text,
        )
