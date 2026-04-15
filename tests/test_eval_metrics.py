"""Tests for eval/metrics.py — RAG evaluation metrics."""

from eval.metrics import (
    EvalResult,
    EvalSummary,
    compute_context_precision,
    compute_context_recall,
    compute_faithfulness,
    compute_relevance,
    evaluate_single,
    _tokenize,
    _cosine_similarity_tokens,
)


# ---------------------------------------------------------------------------
# Token helpers
# ---------------------------------------------------------------------------


def test_tokenize_lowercases_and_splits():
    tokens = _tokenize("Hello World! This is a Test.")
    assert "hello" in tokens
    assert "world" in tokens
    assert "test" in tokens


def test_tokenize_empty_string():
    assert _tokenize("") == set()


def test_cosine_similarity_identical_texts():
    score = _cosine_similarity_tokens("the cat sat on the mat", "the cat sat on the mat")
    assert score > 0.99


def test_cosine_similarity_disjoint_texts():
    score = _cosine_similarity_tokens("alpha beta gamma", "delta epsilon zeta")
    assert score == 0.0


def test_cosine_similarity_partial_overlap():
    score = _cosine_similarity_tokens("machine learning models", "deep learning algorithms")
    assert 0.0 < score < 1.0  # "learning" overlaps


# ---------------------------------------------------------------------------
# compute_context_precision
# ---------------------------------------------------------------------------


def test_context_precision_all_relevant():
    question = "What is photosynthesis?"
    chunks = [
        "Photosynthesis is the process by which plants convert sunlight.",
        "During photosynthesis, chlorophyll absorbs light energy.",
    ]
    score = compute_context_precision(question, chunks)
    assert score > 0.5


def test_context_precision_no_relevant():
    question = "What is photosynthesis?"
    chunks = ["The stock market crashed in 1929.", "Basketball was invented in 1891."]
    score = compute_context_precision(question, chunks)
    assert score == 0.0


def test_context_precision_empty_chunks():
    assert compute_context_precision("question?", []) == 0.0


# ---------------------------------------------------------------------------
# compute_context_recall
# ---------------------------------------------------------------------------


def test_context_recall_perfect():
    expected = "Mitochondria are the powerhouse of the cell"
    chunks = ["The mitochondria are known as the powerhouse of the cell in biology."]
    score = compute_context_recall(expected, chunks)
    assert score > 0.8


def test_context_recall_zero():
    expected = "Mitochondria are the powerhouse of the cell"
    chunks = ["Football is played on a field with eleven players per side."]
    score = compute_context_recall(expected, chunks)
    assert score < 0.3


def test_context_recall_empty_expected():
    assert compute_context_recall("", ["some chunk"]) == 0.0


# ---------------------------------------------------------------------------
# compute_faithfulness
# ---------------------------------------------------------------------------


def test_faithfulness_grounded_answer():
    answer = "Photosynthesis converts sunlight into chemical energy. Plants use chlorophyll to absorb light."
    chunks = [
        "Photosynthesis is the process that converts sunlight into chemical energy.",
        "Chlorophyll is the pigment that absorbs light in plants.",
    ]
    score = compute_faithfulness(answer, chunks)
    assert score > 0.5


def test_faithfulness_hallucinated_answer():
    answer = (
        "Napoleon invented the telephone in 1876. He also discovered penicillin during the war."
    )
    chunks = ["The Battle of Waterloo took place in 1815."]
    score = compute_faithfulness(answer, chunks)
    assert score <= 0.5


def test_faithfulness_empty_answer():
    assert compute_faithfulness("", ["chunk"]) == 0.0


def test_faithfulness_very_short_answer():
    # Answers too short to split into sentences should return 1.0
    assert compute_faithfulness("Yes.", ["context"]) == 1.0


# ---------------------------------------------------------------------------
# compute_relevance
# ---------------------------------------------------------------------------


def test_relevance_on_topic_answer():
    question = "What causes earthquakes?"
    answer = "Earthquakes are caused by tectonic plate movements along fault lines."
    score = compute_relevance(question, answer)
    assert score > 0.15  # token overlap present ("earthquakes", "causes"/"caused")


def test_relevance_off_topic_answer():
    question = "What causes earthquakes?"
    answer = "Chocolate cake is made with flour, sugar, and cocoa powder."
    score = compute_relevance(question, answer)
    assert score < 0.15


# ---------------------------------------------------------------------------
# evaluate_single (integration)
# ---------------------------------------------------------------------------


def test_evaluate_single_returns_all_metrics():
    result = evaluate_single(
        question="What is DNA?",
        expected_answer="DNA is a molecule that carries genetic instructions.",
        actual_answer="DNA carries the genetic instructions for living organisms.",
        retrieved_chunks=["DNA is a molecule carrying genetic information."],
    )
    assert isinstance(result, EvalResult)
    assert 0.0 <= result.context_precision <= 1.0
    assert 0.0 <= result.context_recall <= 1.0
    assert 0.0 <= result.faithfulness <= 1.0
    assert 0.0 <= result.relevance <= 1.0
    assert 0.0 <= result.overall_score <= 1.0


# ---------------------------------------------------------------------------
# EvalSummary
# ---------------------------------------------------------------------------


def test_eval_summary_averages():
    r1 = EvalResult(
        "q1",
        "a1",
        "a1",
        [],
        context_precision=0.8,
        context_recall=0.6,
        faithfulness=1.0,
        relevance=0.5,
    )
    r2 = EvalResult(
        "q2",
        "a2",
        "a2",
        [],
        context_precision=0.4,
        context_recall=0.8,
        faithfulness=0.6,
        relevance=0.9,
    )
    summary = EvalSummary(results=[r1, r2])
    assert abs(summary.avg_context_precision - 0.6) < 0.01
    assert abs(summary.avg_context_recall - 0.7) < 0.01
    assert abs(summary.avg_faithfulness - 0.8) < 0.01
    assert abs(summary.avg_relevance - 0.7) < 0.01


def test_eval_summary_empty():
    summary = EvalSummary(results=[])
    assert summary.avg_overall == 0.0
