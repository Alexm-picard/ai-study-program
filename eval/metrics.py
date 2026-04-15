"""
RAG evaluation metrics.

Implements four key dimensions of RAG quality:
- Context Precision: Are the retrieved chunks relevant to the question?
- Context Recall: Does the retrieved context cover the expected answer?
- Answer Faithfulness: Is the answer grounded in the retrieved context?
- Answer Relevance: Does the answer actually address the question?

All metrics return floats in [0.0, 1.0].
"""

import math
import re
from dataclasses import dataclass, field
from typing import List


@dataclass
class EvalResult:
    """Evaluation result for a single question."""

    question: str
    expected_answer: str
    actual_answer: str
    retrieved_chunks: List[str]
    context_precision: float = 0.0
    context_recall: float = 0.0
    faithfulness: float = 0.0
    relevance: float = 0.0

    @property
    def overall_score(self) -> float:
        """Weighted average across all four dimensions."""
        return (
            0.25 * self.context_precision
            + 0.25 * self.context_recall
            + 0.30 * self.faithfulness
            + 0.20 * self.relevance
        )


@dataclass
class EvalSummary:
    """Aggregated evaluation results across a dataset."""

    results: List[EvalResult] = field(default_factory=list)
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
    def avg_overall(self) -> float:
        if not self.results:
            return 0.0
        return sum(r.overall_score for r in self.results) / len(self.results)


# ---------------------------------------------------------------------------
# Token-level helpers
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


# ---------------------------------------------------------------------------
# Metric implementations
# ---------------------------------------------------------------------------


def compute_context_precision(
    question: str,
    retrieved_chunks: List[str],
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
    retrieved_chunks: List[str],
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
    retrieved_chunks: List[str],
) -> float:
    """Fraction of answer claims grounded in retrieved context.

    Splits the answer into sentences, then checks what fraction of
    sentences have significant token overlap with the context.  This is
    a lightweight approximation — production systems use LLM-as-judge.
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


def evaluate_single(
    question: str,
    expected_answer: str,
    actual_answer: str,
    retrieved_chunks: List[str],
) -> EvalResult:
    """Run all four metrics on a single Q&A pair."""
    return EvalResult(
        question=question,
        expected_answer=expected_answer,
        actual_answer=actual_answer,
        retrieved_chunks=retrieved_chunks,
        context_precision=compute_context_precision(question, retrieved_chunks),
        context_recall=compute_context_recall(expected_answer, retrieved_chunks),
        faithfulness=compute_faithfulness(actual_answer, retrieved_chunks),
        relevance=compute_relevance(question, actual_answer),
    )
