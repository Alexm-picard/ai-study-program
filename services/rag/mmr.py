"""MMR (Maximal Marginal Relevance) reranking helpers — NumPy accelerated."""

from typing import Any, TypedDict

import numpy as np


class RerankableChunk(TypedDict, total=False):
    """The shape MMR rerank expects.

    Constructed inside ``RAGQueryEngine`` from the pgvector search hit.
    ``total=False`` because the unit tests pass a subset (just enough
    keys for whichever code path they're exercising), and the function
    handles missing fields gracefully — but the field types still get
    checked when present.
    """

    chunk_id: str
    document_id: str
    content: str
    chunk_index: int
    similarity: float
    metadata: dict[str, Any]
    embedding: list[float]


def rerank_chunks_mmr(
    chunks: list[RerankableChunk],
    rerank_top_k: int = 5,
    lambda_param: float = 0.7,
) -> list[RerankableChunk]:
    """MMR reranking: balances relevance vs. inter-chunk diversity.

    Uses NumPy vectorised cosine similarity when embeddings are present
    (~10× faster than Python loops on 1024-dim arrays). Falls back to
    Jaccard token overlap when embeddings are missing.

    λ=0.7 weights towards relevance; lower values give more diverse results.
    """
    if not chunks:
        return []

    has_embeddings = all(c.get("embedding") for c in chunks)

    if has_embeddings:
        # Build (n, d) matrix; rows already L2-normed from pgvector
        emb = np.array([c["embedding"] for c in chunks], dtype=np.float32)
        norms = np.linalg.norm(emb, axis=1, keepdims=True)
        norms = np.where(norms == 0, 1.0, norms)
        emb = emb / norms  # unit-norm rows

    def _jaccard(a: frozenset, b: frozenset) -> float:
        union = len(a | b)
        return len(a & b) / union if union else 0.0

    token_sets = (
        [frozenset(c["content"].lower().split()) for c in chunks] if not has_embeddings else []
    )

    relevances = np.array([c["similarity"] for c in chunks], dtype=np.float64)
    selected: list[int] = []
    mask = np.ones(len(chunks), dtype=bool)

    while mask.any() and len(selected) < rerank_top_k:
        if not selected:
            # First pick: highest relevance among remaining
            candidates = np.where(mask)[0]
            best = int(candidates[np.argmax(relevances[candidates])])
        else:
            best_score = float("-inf")
            best = -1
            for i in np.where(mask)[0]:
                if has_embeddings:
                    # Vectorised: one dot product per selected item
                    sims = emb[i] @ emb[selected].T
                    max_redundancy = float(np.max(sims))
                else:
                    max_redundancy = max(_jaccard(token_sets[i], token_sets[j]) for j in selected)
                score = lambda_param * relevances[i] - (1 - lambda_param) * max_redundancy
                if score > best_score:
                    best_score = score
                    best = int(i)

        selected.append(best)
        mask[best] = False

    return [chunks[i] for i in selected]
