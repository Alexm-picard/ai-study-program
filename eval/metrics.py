"""
RAG evaluation metrics.

Implements four key dimensions of RAG quality:
- Context Precision: Are the retrieved chunks relevant to the question?
- Context Recall: Does the retrieved context cover the expected answer?
- Answer Faithfulness: Is the answer grounded in the retrieved context?
- Answer Relevance: Does the answer actually address the question?

All metrics return floats in [0.0, 1.0].

Enhanced metrics (require external functions):
- Semantic Relevance: Embedding cosine similarity between question and answer
- LLM Faithfulness: LLM-as-judge score for answer grounding in context
"""

import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class EvalResult:
    """Evaluation result for a single question."""

    question: str
    expected_answer: str
    actual_answer: str
    retrieved_chunks: list[str]
    context_precision: float = 0.0
    context_recall: float = 0.0
    faithfulness: float = 0.0
    relevance: float = 0.0
    # Enhanced metrics — populated when embedding_fn / llm_fn are provided
    semantic_relevance: Optional[float] = None
    llm_faithfulness: Optional[float] = None

    @property
    def overall_score(self) -> float:
        """Weighted average — prefers semantic metrics when available."""
        faith = self.llm_faithfulness if self.llm_faithfulness is not None else self.faithfulness
        rel = self.semantic_relevance if self.semantic_relevance is not None else self.relevance
        return (
            0.25 * self.context_precision + 0.25 * self.context_recall + 0.30 * faith + 0.20 * rel
        )


@dataclass
class EvalSummary:
    """Aggregated evaluation results across a dataset."""

    results: list[EvalResult] = field(default_factory=list)
    dataset_name: str = ""

    @property
    def avg_context_precision(self) -> float:
        if not self.results:
            return 0.0
        return sum(r.context_precision for r in self.results) / len(self.results)

    @property
    def avg_context_recall(self) -> float:
        if not self.results:
            return 0.0
        return sum(r.context_recall for r in self.results) / len(self.results)

    @property
    def avg_faithfulness(self) -> float:
        if not self.results:
            return 0.0
        return sum(r.faithfulness for r in self.results) / len(self.results)

    @property
    def avg_relevance(self) -> float:
        if not self.results:
            return 0.0
        return sum(r.relevance for r in self.results) / len(self.results)

    @property
    def avg_semantic_relevance(self) -> Optional[float]:
        scored = [r.semantic_relevance for r in self.results if r.semantic_relevance is not None]
        if not scored:
            return None
        return sum(scored) / len(scored)

    @property
    def avg_llm_faithfulness(self) -> Optional[float]:
        scored = [r.llm_faithfulness for r in self.results if r.llm_faithfulness is not None]
        if not scored:
            return None
        return sum(scored) / len(scored)

    @property
    def avg_overall(self) -> float:
        if not self.results:
            return 0.0
        return sum(r.overall_score for r in self.results) / len(self.results)


# ---------------------------------------------------------------------------
# Vector helpers
# ---------------------------------------------------------------------------


def _tokenize(text: str) -> set[str]:
    """Lowercase word tokenization for overlap metrics."""
    return set(re.findall(r"\b\w+\b", text.lower()))


def _cosine_similarity_tokens(a: str, b: str) -> float:
    """Token-level cosine similarity between two texts."""
    tokens_a = _tokenize(a)
    tokens_b = _tokenize(b)
    if not tokens_a or not tokens_b:
        return 0.0
    intersection = tokens_a & tokens_b
    return len(intersection) / (math.sqrt(len(tokens_a)) * math.sqrt(len(tokens_b)))


def _cosine_similarity_vectors(a: list[float], b: list[float]) -> float:
    """Cosine similarity between two embedding vectors."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    mag_a = math.sqrt(sum(x * x for x in a))
    mag_b = math.sqrt(sum(x * x for x in b))
    if mag_a == 0.0 or mag_b == 0.0:
        return 0.0
    return max(-1.0, min(1.0, dot / (mag_a * mag_b)))


# ---------------------------------------------------------------------------
# Token-overlap metric implementations (primary — always available)
# ---------------------------------------------------------------------------


def compute_context_precision(
    question: str,
    retrieved_chunks: list[str],
) -> float:
    """Fraction of retrieved chunks that are relevant to the question.

    Uses token overlap between the question and each chunk as a relevance
    proxy.  A chunk is considered relevant if its overlap score exceeds
    a threshold (0.1).
    """
    if not retrieved_chunks:
        return 0.0

    threshold = 0.1
    relevant = sum(
        1 for chunk in retrieved_chunks if _cosine_similarity_tokens(question, chunk) > threshold
    )
    return relevant / len(retrieved_chunks)


def compute_context_recall(
    expected_answer: str,
    retrieved_chunks: list[str],
) -> float:
    """Fraction of expected-answer key terms found in retrieved context.

    Measures whether the retrieval step surfaced enough information to
    answer the question correctly.
    """
    expected_tokens = _tokenize(expected_answer)
    if not expected_tokens:
        return 0.0

    context_tokens: set[str] = set()
    for chunk in retrieved_chunks:
        context_tokens |= _tokenize(chunk)

    covered = expected_tokens & context_tokens
    return len(covered) / len(expected_tokens)


def compute_faithfulness(
    actual_answer: str,
    retrieved_chunks: list[str],
) -> float:
    """Fraction of answer claims grounded in retrieved context.

    Splits the answer into sentences, then checks what fraction of
    sentences have significant token overlap with the context.  This is
    a lightweight approximation — production systems use LLM-as-judge
    (see compute_llm_faithfulness).
    """
    if not actual_answer.strip():
        return 0.0

    sentences = re.split(r"(?<=[.!?])\s+", actual_answer.strip())
    sentences = [s for s in sentences if len(s.split()) > 3]  # skip trivial

    if not sentences:
        return 1.0  # very short answer — assume grounded

    context_blob = " ".join(retrieved_chunks)
    grounded = sum(1 for sent in sentences if _cosine_similarity_tokens(sent, context_blob) > 0.15)
    return grounded / len(sentences)


def compute_relevance(
    question: str,
    actual_answer: str,
) -> float:
    """Token-level similarity between the question and the answer.

    Measures whether the answer addresses the question's topic.
    """
    return _cosine_similarity_tokens(question, actual_answer)


# ---------------------------------------------------------------------------
# Enhanced metric implementations (require external functions)
# ---------------------------------------------------------------------------


def compute_semantic_relevance(
    question: str,
    answer: str,
    embedding_fn: Callable[[str], list[float]],
) -> float:
    """Embedding-based cosine similarity between question and answer.

    Uses dense embeddings for a richer semantic match than token overlap.
    Scores range from 0.0 (unrelated) to 1.0 (identical meaning).

    Args:
        question: The query string.
        answer: The RAG-generated answer.
        embedding_fn: Callable that takes text and returns an embedding vector.

    Returns:
        Cosine similarity in [0.0, 1.0]; 0.0 on any error.
    """
    try:
        q_emb = embedding_fn(question)
        a_emb = embedding_fn(answer)
        raw = _cosine_similarity_vectors(q_emb, a_emb)
        # Shift from [-1, 1] to [0, 1]
        return (raw + 1.0) / 2.0
    except Exception:
        return 0.0


def compute_llm_faithfulness(
    answer: str,
    chunks: list[str],
    llm_fn: Callable[[str], str],
) -> float:
    """LLM-as-judge: score whether the answer is grounded in retrieved context.

    Sends a structured prompt to an LLM asking it to rate how well the
    answer is supported by the provided context.  The LLM must respond
    with a decimal in [0.0, 1.0].

    Args:
        answer: The RAG-generated answer to evaluate.
        chunks: Retrieved context chunks (at most 5 used to limit tokens).
        llm_fn: Callable that takes a prompt string and returns the LLM response.

    Returns:
        Faithfulness score in [0.0, 1.0]; falls back to 0.0 on parse failure.
    """
    if not answer.strip() or not chunks:
        return 0.0

    context = "\n\n".join(chunks[:5])
    prompt = (
        "You are evaluating whether an answer is faithful to the provided context.\n\n"
        f"Context:\n{context}\n\n"
        f"Answer:\n{answer}\n\n"
        "Rate how well the answer is supported by the context on a scale from 0.0 to 1.0:\n"
        "- 1.0: Every claim in the answer is directly supported by the context\n"
        "- 0.5: Most claims are supported but some are not in the context\n"
        "- 0.0: The answer contradicts or ignores the context entirely\n\n"
        "Respond with ONLY a decimal number between 0.0 and 1.0."
    )
    try:
        response = llm_fn(prompt)
        score = float(response.strip())
        return max(0.0, min(1.0, score))
    except (ValueError, TypeError):
        return 0.0


# ---------------------------------------------------------------------------
# Main evaluation entry point
# ---------------------------------------------------------------------------


def evaluate_single(
    question: str,
    expected_answer: str,
    actual_answer: str,
    retrieved_chunks: list[str],
    embedding_fn: Optional[Callable[[str], list[float]]] = None,
    llm_fn: Optional[Callable[[str], str]] = None,
) -> EvalResult:
    """Run all metrics on a single Q&A pair.

    Token-overlap metrics (context_precision, context_recall, faithfulness,
    relevance) are always computed.  When embedding_fn and llm_fn are
    provided, semantic_relevance and llm_faithfulness are also populated
    and used in the overall_score calculation.

    Args:
        question: The evaluation question.
        expected_answer: Ground-truth answer for recall/precision.
        actual_answer: RAG-generated answer to evaluate.
        retrieved_chunks: Context chunks returned by retrieval.
        embedding_fn: Optional dense embedder for semantic_relevance.
        llm_fn: Optional LLM caller for llm_faithfulness.

    Returns:
        EvalResult with all available metrics populated.
    """
    result = EvalResult(
        question=question,
        expected_answer=expected_answer,
        actual_answer=actual_answer,
        retrieved_chunks=retrieved_chunks,
        context_precision=compute_context_precision(question, retrieved_chunks),
        context_recall=compute_context_recall(expected_answer, retrieved_chunks),
        faithfulness=compute_faithfulness(actual_answer, retrieved_chunks),
        relevance=compute_relevance(question, actual_answer),
    )
    if embedding_fn is not None:
        result.semantic_relevance = compute_semantic_relevance(
            question, actual_answer, embedding_fn
        )
    if llm_fn is not None:
        result.llm_faithfulness = compute_llm_faithfulness(actual_answer, retrieved_chunks, llm_fn)
    return result
