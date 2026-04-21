# ADR 0001 — Custom RAG Engine vs. LangChain LCEL

**Status**: Superseded — LangChain removed 2026-04-17
**Date**: 2026-04-15
**Author**: Alex Picard
**Affects**: `services/rag/engine.py`, `api/study/query.py`

---

## Context

The initial RAG prototype used a simple top-k pgvector query fed directly into a Cloudflare Workers AI prompt. As the system matured, two parallel paths emerged:

1. **Custom RAG engine** (`services/rag_engine.py`) — hand-rolled retrieval pipeline with explicit control over every stage.
2. **LangChain LCEL chain** (`services/langchain_rag_chain.py`) — declarative pipeline using LangChain Expression Language composing a `PgvectorRetriever` → `ChatPromptTemplate` → `CloudflareWorkersAIChatModel` → `StrOutputParser`.

The LangChain path was built to evaluate whether the abstraction layer meaningfully reduced development time or improved quality, and to have a comparison point for the eval framework.

Both implementations are live in the codebase. This ADR records why the custom engine is the **production path** and LangChain is gated behind `USE_LANGCHAIN=true`.

---

## Decision

**Use the custom RAG engine (`rag_engine.py`) for all production traffic.**

LangChain is retained as an opt-in experimental path (`USE_LANGCHAIN=true` in env) for:
- Rapid prototyping of new retrieval strategies
- Testing LangChain-specific features (e.g. alternative LLM backends)
- Benchmark comparisons against the custom engine

---

## Reasons

### 1. MMR reranking requires direct control over the retrieval result set

The custom engine implements **Maximal Marginal Relevance** (MMR) using Jaccard token overlap to select a diverse set of chunks that collectively cover more of the query's information needs. This requires access to the raw similarity scores and content of *all* retrieved candidates before selecting the final top-k.

LangChain's retriever abstraction (`BaseRetriever.invoke()`) returns only the final documents, discarding intermediate scores. Implementing MMR within the LangChain paradigm requires either subclassing `BaseRetriever` in a non-standard way, or post-processing after retrieval — which defeats the purpose of the declarative chain.

**Measurable impact**: In offline eval, MMR improved context recall from 0.541 (naive top-k) to 0.617 — a 14% relative improvement.

### 2. The eval pipeline requires deterministic prompt structure

`eval/run_eval.py` measures context precision by checking whether retrieved chunks appear verbatim in the LLM response. This requires:
- Knowing exactly which chunks were retrieved
- Knowing exactly what was passed to the LLM
- Deterministic chunk ordering across runs for reproducibility

LangChain chains do not expose intermediate state without instrumenting callbacks, which adds test complexity and makes the eval pipeline harder to reason about. The custom engine makes every stage inspectable: `search_results`, `reranked`, `source_chunks`, `confidence`, and the exact `(system_prompt, user_prompt)` tuple are all available for logging and testing.

### 3. Query expansion is integrated with the retrieval loop

The custom engine implements **query expansion** with an LRU-cached expansion cache: the original question is rephrased into 2–3 variants, each embedded separately, and additional chunks are retrieved. Duplicate chunks are filtered by `chunk_id` before MMR reranking.

This is implemented as part of the retrieval loop where `seen_chunk_ids` is maintained across expansion iterations — a stateful operation that doesn't compose naturally into a declarative LCEL chain.

### 4. Adaptive difficulty injection

The custom engine computes `DifficultyLevel` from the user's SM-2 flashcard history and injects a difficulty hint directly into the system prompt via `construct_prompt(..., difficulty_hint=diff_hint)`. This requires the user's database session at prompt construction time, which is available in the custom engine's `query()` method but would require a non-trivial LangChain `RunnableLambda` wrapper in the LCEL chain.

### 5. LangChain dependency footprint

`langchain-core>=0.3.0` adds ~40 MB of transitive dependencies including `pydantic`, `tenacity`, `httpx`, `anyio`, and a large number of internal modules. For a deployment where LangChain is only used as an abstraction layer over calls we already make directly (pgvector via SQLAlchemy, Cloudflare via httpx), this overhead is not justified.

---

## Trade-offs Accepted

| What we give up | Justification |
|---|---|
| LangChain's plug-in LLM ecosystem | We only target Cloudflare Workers AI; swapping LLMs requires a config change, not a refactor |
| LangChain's tracing integrations (LangSmith) | We have our own `api/tracing.py` correlation ID system with per-stage timing |
| Faster prototyping of new chain topologies | Accepted — we have a stable production pipeline; novelty is not the goal |

---

## Consequences

**Update 2026-04-17:** The LangChain path has been removed entirely. `services/langchain_rag_chain.py`, `langchain_llm.py`, and `langchain_retriever.py` are deleted. `USE_LANGCHAIN` config flag is removed. The custom RAG engine in `services/rag/` (decomposed into `engine.py`, `mmr.py`, `expansion.py`, `prompts.py`) is the sole production path.

Original consequences (pre-removal):
- `USE_LANGCHAIN=true` activated the experimental path with a runtime fallback to the custom engine on error.
- Any future evaluation of LangChain features should be validated against the eval dataset before considering re-introduction.
- This ADR should be revisited if the LangChain LCEL path consistently outperforms the custom engine on the eval benchmark.

---

## References

- [LangChain LCEL documentation](https://python.langchain.com/docs/expression_language/)
- [Maximal Marginal Relevance (Carbonell & Goldstein, 1998)](https://dl.acm.org/doi/10.1145/290941.291025)
- `eval/results/eval_offline_20260415_103446.md` — baseline eval results
- `eval/results/chunking_comparison.md` — chunking strategy benchmark
