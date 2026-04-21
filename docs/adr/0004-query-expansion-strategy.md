# ADR 0004 — Query Expansion: Query-time LLM Rewrite

**Status:** Accepted
**Date:** 2026-04-17

## Context

RAG retrieval quality improves when the user's question is rephrased into multiple alternative formulations before embedding and searching. Two strategies were evaluated:

**Option A — Query-time rewrite (current implementation)**
Call the LLM during the RAG pipeline to generate 2 alternative phrasings, embed them, and merge the retrieved chunks before MMR reranking. An LRU cache (`ExpansionCache`) prevents duplicate LLM calls for repeated questions.

**Option B — Index-time HyDE (Hypothetical Document Embeddings)**
At chunk ingestion time, generate a hypothetical answer for each chunk and store its embedding alongside the chunk embedding. Query-time searches both the original and hypothetical embeddings with no per-query LLM overhead.

## Decision

Keep Option A (query-time rewrite) for now.

HyDE is architecturally superior for latency — it removes LLM calls from the hot path entirely — but requires a schema migration (`chunks.hyde_embedding` column, reprocessing all existing documents), a backfill job, and changes to the Pinecone upsert/query logic. That scope exceeds the current phase.

The expansion LRU cache (`_MAX_CACHE = 500`) and the 2-second timeout fallback (`asyncio.wait_for`) bound the worst-case latency impact to 2 s, with zero overhead for repeated questions.

## Consequences

- **Positive:** No schema change, no backfill, expansion works immediately for all documents.
- **Negative:** Each unique question adds ~1–2 s to RAG latency for the LLM expansion call. The expansion cache mitigates this for repeated queries.
- **Future path:** Migrate to HyDE when document reprocessing infrastructure (idempotent background worker + progress tracking) is in place. See Phase 3.3 of the remediation plan.
