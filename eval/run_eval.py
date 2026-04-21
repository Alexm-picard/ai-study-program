"""
RAG evaluation runner.

Usage:
    python -m eval.run_eval                         # full eval against live RAG
    python -m eval.run_eval --offline               # offline baseline (no API calls)
    python -m eval.run_eval --mock-llm              # offline with stub embedding + LLM judge
    python -m eval.run_eval --compare-strategies    # chunking strategy comparison table
    python -m eval.run_eval --category biology      # filter by category
    python -m eval.run_eval --difficulty hard       # filter by difficulty

The runner loads the evaluation dataset, runs each question through the
RAG pipeline (or simulates it in offline/mock mode), computes metrics, and
generates a timestamped report.
"""

import argparse
import hashlib
import json
import logging
import math
import re
import sys
from datetime import datetime
from pathlib import Path

from eval.metrics import (
    EvalResult,
    EvalSummary,
    _cosine_similarity_tokens,
    evaluate_single,
)

logger = logging.getLogger(__name__)

EVAL_DIR = Path(__file__).parent
DATASET_PATH = EVAL_DIR / "dataset.json"
RESULTS_DIR = EVAL_DIR / "results"


# ---------------------------------------------------------------------------
# Dataset loading
# ---------------------------------------------------------------------------


def load_dataset(
    category: str | None = None,
    difficulty: str | None = None,
) -> list[dict]:
    """Load evaluation entries, optionally filtered by category and/or difficulty."""
    with open(DATASET_PATH) as f:
        data = json.load(f)

    entries = data["entries"]
    if category:
        entries = [e for e in entries if e.get("category") == category]
    if difficulty:
        entries = [e for e in entries if e.get("difficulty") == difficulty]
    return entries


# ---------------------------------------------------------------------------
# Mock embedding + LLM stubs (for --mock-llm mode)
# ---------------------------------------------------------------------------


def _mock_embedding_fn(text: str) -> list[float]:
    """Deterministic 64-dim mock embedder.

    Maps text into a normalized TF vector over a fixed 64-slot vocabulary
    derived from MD5 hashing.  This produces structurally similar vectors
    for semantically similar texts — enough to exercise the metric pipeline
    without live API calls.
    """
    tokens = re.findall(r"\b\w+\b", text.lower())
    vec = [0.0] * 64
    for tok in tokens:
        idx = int(hashlib.md5(tok.encode()).hexdigest(), 16) % 64
        vec[idx] += 1.0
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / norm for x in vec]


def _mock_llm_judge(prompt: str) -> str:
    """Token-overlap based mock LLM judge.

    Extracts context and answer from the structured faithfulness prompt,
    computes their token overlap, and returns a scaled score string.
    This simulates an LLM judge without making any API calls.
    """
    context_match = re.search(r"Context:\n(.+?)\n\nAnswer:", prompt, re.DOTALL)
    answer_match = re.search(r"Answer:\n(.+?)\n\nRate", prompt, re.DOTALL)
    if not context_match or not answer_match:
        return "0.70"
    context = context_match.group(1)
    answer = answer_match.group(1)
    overlap = _cosine_similarity_tokens(answer, context)
    # Scale: token overlap of 0.3 → score 0.9 (generous, as expected for good RAG)
    scaled = min(1.0, overlap * 3.0)
    return f"{scaled:.2f}"


# ---------------------------------------------------------------------------
# Evaluation runners
# ---------------------------------------------------------------------------


def run_offline_eval(entries: list[dict]) -> EvalSummary:
    """Evaluate using ground-truth context as retrieved chunks.

    This mode doesn't call the live RAG pipeline — instead it simulates
    perfect retrieval (context = relevant_context) and uses the expected
    answer as the actual answer.  Useful for validating the metrics
    themselves and establishing an upper-bound baseline.
    """
    summary = EvalSummary(dataset_name="offline-baseline")

    for entry in entries:
        result = evaluate_single(
            question=entry["question"],
            expected_answer=entry["expected_answer"],
            actual_answer=entry["expected_answer"],  # perfect answer
            retrieved_chunks=[entry["relevant_context"]],  # perfect retrieval
        )
        summary.results.append(result)
        logger.info(
            "[%s] precision=%.2f recall=%.2f faith=%.2f relevance=%.2f",
            entry["id"],
            result.context_precision,
            result.context_recall,
            result.faithfulness,
            result.relevance,
        )

    return summary


def run_mock_llm_eval(entries: list[dict]) -> EvalSummary:
    """Offline eval with stub embedding + LLM judge (--mock-llm mode).

    Uses expected answer as the actual answer and perfect retrieval (same
    as offline mode), but additionally runs both enhanced metrics:
      - semantic_relevance via _mock_embedding_fn
      - llm_faithfulness via _mock_llm_judge

    This exercises the full metric pipeline — including LLM-as-judge
    plumbing — without any live API calls.  The stub functions produce
    realistic-looking scores so the output is human-readable and the
    pipeline can be validated end-to-end.
    """
    summary = EvalSummary(dataset_name="mock-llm-baseline")

    for entry in entries:
        result = evaluate_single(
            question=entry["question"],
            expected_answer=entry["expected_answer"],
            actual_answer=entry["expected_answer"],  # simulated perfect answer
            retrieved_chunks=[entry["relevant_context"]],
            embedding_fn=_mock_embedding_fn,
            llm_fn=_mock_llm_judge,
        )
        summary.results.append(result)
        sem_rel = result.semantic_relevance if result.semantic_relevance is not None else -1.0
        llm_faith = result.llm_faithfulness if result.llm_faithfulness is not None else -1.0
        logger.info(
            "[%s] precision=%.2f recall=%.2f faith=%.2f relevance=%.2f "
            "sem_rel=%.2f llm_faith=%.2f overall=%.2f",
            entry["id"],
            result.context_precision,
            result.context_recall,
            result.faithfulness,
            result.relevance,
            sem_rel,
            llm_faith,
            result.overall_score,
        )

    return summary


def run_live_eval(entries: list[dict]) -> EvalSummary:
    """Evaluate against the live RAG pipeline.

    Requires a running backend or importable services with valid
    credentials.  Each question is sent through the RAG engine and the
    response is scored against the ground truth.
    """
    import asyncio

    # We need a DB session for pgvector search — use a throwaway session.
    from models.database import SessionLocal
    from services.rag import get_rag_engine

    summary = EvalSummary(dataset_name="live-rag")
    rag_engine = get_rag_engine()

    async def _run_query(question: str) -> tuple[str, list[str]]:
        db = SessionLocal()
        try:
            # Use a dummy user_id — eval queries search all content
            response = await rag_engine.query(
                question=question,
                user_id="00000000-0000-0000-0000-000000000000",
                db=db,
            )
            chunks = [c.content for c in response.source_chunks]
            return response.answer, chunks
        finally:
            db.close()

    for entry in entries:
        try:
            actual_answer, retrieved_chunks = asyncio.run(_run_query(entry["question"]))
        except Exception as exc:
            logger.error("Failed to query for %s: %s", entry["id"], exc)
            actual_answer = ""
            retrieved_chunks = []

        result = evaluate_single(
            question=entry["question"],
            expected_answer=entry["expected_answer"],
            actual_answer=actual_answer,
            retrieved_chunks=retrieved_chunks,
        )
        summary.results.append(result)
        logger.info(
            "[%s] precision=%.2f recall=%.2f faith=%.2f relevance=%.2f overall=%.2f",
            entry["id"],
            result.context_precision,
            result.context_recall,
            result.faithfulness,
            result.relevance,
            result.overall_score,
        )

    return summary


# ---------------------------------------------------------------------------
# Chunking strategy comparison (--compare-strategies mode)
# ---------------------------------------------------------------------------


def run_compare_strategies(entries: list[dict]) -> str:
    """Compare chunking strategies using dataset context as sample documents.

    For each strategy, chunks a representative sample of the dataset's
    relevant_context fields and measures:
      - avg_chunks: average number of chunks per document
      - avg_tokens: average token count per chunk
      - coherence: intra-chunk topic coherence (token overlap within chunk)
      - boundary: inter-chunk boundary distinctness (lower overlap = cleaner splits)

    Returns a markdown comparison table.
    """
    try:
        from workers.chunking import ChunkingStrategy, TextChunker
    except ImportError as exc:
        return f"Cannot import chunking workers: {exc}"

    # Use the dataset contexts as sample documents
    sample_texts = [e["relevant_context"] for e in entries[:20]]
    if not sample_texts:
        return "No sample texts available."

    strategies = [
        ("FIXED_SIZE", ChunkingStrategy.FIXED_SIZE),
        ("SLIDING_WINDOW", ChunkingStrategy.SLIDING_WINDOW),
        ("SEMANTIC_PARAGRAPH", ChunkingStrategy.SEMANTIC_PARAGRAPH),
    ]

    rows = []
    for name, strategy in strategies:
        all_chunks: list[str] = []
        chunk_counts: list[int] = []

        chunker = TextChunker(strategy=strategy)
        for text in sample_texts:
            try:
                chunks = chunker.chunk(text)
                chunk_texts = [c.content for c in chunks]
                all_chunks.extend(chunk_texts)
                chunk_counts.append(len(chunk_texts))
            except Exception:
                chunk_counts.append(0)

        if not all_chunks:
            rows.append((name, 0, 0, 0.0, 0.0))
            continue

        avg_chunks = sum(chunk_counts) / len(chunk_counts) if chunk_counts else 0
        avg_tokens = sum(len(c.split()) for c in all_chunks) / len(all_chunks)

        # Coherence: avg token overlap within pairs of adjacent sentences in a chunk
        coherence_scores = []
        for chunk in all_chunks[:50]:  # sample to avoid slow computation
            sentences = re.split(r"(?<=[.!?])\s+", chunk.strip())
            if len(sentences) >= 2:
                pairs = [
                    _cosine_similarity_tokens(sentences[i], sentences[i + 1])
                    for i in range(len(sentences) - 1)
                ]
                coherence_scores.append(sum(pairs) / len(pairs))
        coherence = sum(coherence_scores) / len(coherence_scores) if coherence_scores else 0.0

        # Boundary quality: avg token overlap between consecutive chunks (lower = cleaner)
        boundary_scores = []
        for i in range(len(all_chunks) - 1):
            boundary_scores.append(
                _cosine_similarity_tokens(all_chunks[i][-200:], all_chunks[i + 1][:200])
            )
        boundary = sum(boundary_scores) / len(boundary_scores) if boundary_scores else 0.0

        rows.append((name, round(avg_chunks, 1), round(avg_tokens, 1), coherence, boundary))

    lines = [
        "# Chunking Strategy Comparison",
        "",
        f"**Sample documents**: {len(sample_texts)}  "
        f"(subset of eval dataset relevant_context fields)",
        "",
        "| Strategy | Avg Chunks/Doc | Avg Tokens/Chunk | "
        "Coherence (↑) | Boundary Overlap (↓) |",
        "|----------|---------------|-----------------|" "--------------|---------------------|",
    ]
    for name, avg_c, avg_t, coherence, boundary in rows:
        lines.append(f"| {name} | {avg_c} | {avg_t} | {coherence:.3f} | {boundary:.3f} |")

    lines.extend(
        [
            "",
            "> **Coherence (↑)**: higher = sentences within a chunk stay on-topic.",
            "> **Boundary Overlap (↓)**: lower = cleaner topic transitions between chunks.",
        ]
    )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Report generation
# ---------------------------------------------------------------------------


def generate_report(summary: EvalSummary) -> str:
    """Generate a markdown report from evaluation results."""
    timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    n = len(summary.results)

    has_semantic = summary.avg_semantic_relevance is not None
    has_llm = summary.avg_llm_faithfulness is not None

    lines = [
        "# RAG Evaluation Report",
        "",
        f"**Dataset**: {summary.dataset_name}",
        f"**Timestamp**: {timestamp}",
        f"**Questions evaluated**: {n}",
        "",
        "## Aggregate Scores",
        "",
        "| Metric | Score | Type |",
        "|--------|-------|------|",
        f"| Context Precision | {summary.avg_context_precision:.3f} | token-overlap |",
        f"| Context Recall | {summary.avg_context_recall:.3f} | token-overlap |",
        f"| Answer Faithfulness | {summary.avg_faithfulness:.3f} | token-overlap |",
        f"| Answer Relevance | {summary.avg_relevance:.3f} | token-overlap |",
    ]
    if has_semantic:
        lines.append(f"| Semantic Relevance | {summary.avg_semantic_relevance:.3f} | embedding |")
    if has_llm:
        lines.append(f"| LLM Faithfulness | {summary.avg_llm_faithfulness:.3f} | llm-judge |")
    lines.extend(
        [
            f"| **Overall** | **{summary.avg_overall:.3f}** | weighted |",
            "",
            "## Per-Category Breakdown",
            "",
        ]
    )

    # Group by category
    categories: dict[str, list[EvalResult]] = {}
    for r in summary.results:
        cat = "unknown"
        for entry in _current_entries:
            if entry["question"] == r.question:
                cat = entry.get("category", "unknown")
                break
        categories.setdefault(cat, []).append(r)

    lines.append("| Category | N | Precision | Recall | Faithfulness | Relevance | Overall |")
    lines.append("|----------|---|-----------|--------|--------------|-----------|---------|")
    for cat, results in sorted(categories.items()):
        cn = len(results)
        cp = sum(r.context_precision for r in results) / cn
        cr = sum(r.context_recall for r in results) / cn
        cf = sum(r.faithfulness for r in results) / cn
        cv = sum(r.relevance for r in results) / cn
        co = sum(r.overall_score for r in results) / cn
        lines.append(f"| {cat} | {cn} | {cp:.3f} | {cr:.3f} | {cf:.3f} | {cv:.3f} | {co:.3f} |")

    lines.extend(
        [
            "",
            "## Per-Question Details",
            "",
        ]
    )

    header = "| ID | Difficulty | Precision | Recall | Faithfulness | Relevance |"
    sep = "|----|------------|-----------|--------|--------------|-----------|"
    if has_semantic:
        header += " Sem.Rel |"
        sep += "---------|"
    if has_llm:
        header += " LLM Faith |"
        sep += "-----------|"
    header += " Overall |"
    sep += "---------|"
    lines.extend([header, sep])

    for i, r in enumerate(summary.results):
        entry = _current_entries[i] if i < len(_current_entries) else {}
        qid = entry.get("id", f"q{i}")
        diff = entry.get("difficulty", "—")
        row = (
            f"| {qid} | {diff} | {r.context_precision:.3f} | {r.context_recall:.3f} | "
            f"{r.faithfulness:.3f} | {r.relevance:.3f} |"
        )
        if has_semantic:
            sr = f"{r.semantic_relevance:.3f}" if r.semantic_relevance is not None else "—"
            row += f" {sr} |"
        if has_llm:
            lf = f"{r.llm_faithfulness:.3f}" if r.llm_faithfulness is not None else "—"
            row += f" {lf} |"
        row += f" {r.overall_score:.3f} |"
        lines.append(row)

    return "\n".join(lines)


# Module-level ref for report generation
_current_entries: list[dict] = []


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    parser = argparse.ArgumentParser(description="Run RAG evaluation")
    parser.add_argument("--offline", action="store_true", help="Offline baseline (no API calls)")
    parser.add_argument(
        "--mock-llm",
        action="store_true",
        help="Offline baseline with stub embedding + LLM-as-judge metrics",
    )
    parser.add_argument(
        "--compare-strategies",
        action="store_true",
        help="Compare chunking strategies and print a comparison table",
    )
    parser.add_argument("--category", type=str, help="Filter by category")
    parser.add_argument(
        "--difficulty",
        type=str,
        choices=["easy", "medium", "hard"],
        help="Filter by difficulty",
    )
    args = parser.parse_args()

    global _current_entries
    _current_entries = load_dataset(category=args.category, difficulty=args.difficulty)

    if not _current_entries:
        print("No evaluation entries found.")
        sys.exit(1)

    # --compare-strategies: standalone mode that doesn't run the normal eval loop
    if args.compare_strategies:
        print(f"Comparing chunking strategies on {len(_current_entries)} sample documents...\n")
        table = run_compare_strategies(_current_entries)
        print(table)
        RESULTS_DIR.mkdir(exist_ok=True)
        ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        out_path = RESULTS_DIR / f"chunking_comparison_{ts}.md"
        out_path.write_text(table)
        print(f"\nSaved to: {out_path}")
        return

    print(f"Running evaluation on {len(_current_entries)} entries...")

    if args.mock_llm:
        summary = run_mock_llm_eval(_current_entries)
        mode = "mock_llm"
    elif args.offline:
        summary = run_offline_eval(_current_entries)
        mode = "offline"
    else:
        summary = run_live_eval(_current_entries)
        mode = "live"

    report = generate_report(summary)

    # Save report
    RESULTS_DIR.mkdir(exist_ok=True)
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    report_path = RESULTS_DIR / f"eval_{mode}_{timestamp}.md"
    report_path.write_text(report)

    # Also save raw JSON
    json_path = RESULTS_DIR / f"eval_{mode}_{timestamp}.json"
    json_data = {
        "dataset": summary.dataset_name,
        "timestamp": timestamp,
        "aggregate": {
            "context_precision": summary.avg_context_precision,
            "context_recall": summary.avg_context_recall,
            "faithfulness": summary.avg_faithfulness,
            "relevance": summary.avg_relevance,
            "semantic_relevance": summary.avg_semantic_relevance,
            "llm_faithfulness": summary.avg_llm_faithfulness,
            "overall": summary.avg_overall,
        },
        "results": [
            {
                "question": r.question,
                "context_precision": r.context_precision,
                "context_recall": r.context_recall,
                "faithfulness": r.faithfulness,
                "relevance": r.relevance,
                "semantic_relevance": r.semantic_relevance,
                "llm_faithfulness": r.llm_faithfulness,
                "overall": r.overall_score,
            }
            for r in summary.results
        ],
    }
    json_path.write_text(json.dumps(json_data, indent=2))

    print(f"\nReport saved to: {report_path}")
    print(f"JSON saved to:   {json_path}")
    print("\n--- Aggregate Scores ---")
    print(f"Context Precision:  {summary.avg_context_precision:.3f}")
    print(f"Context Recall:     {summary.avg_context_recall:.3f}")
    print(f"Faithfulness:       {summary.avg_faithfulness:.3f}")
    print(f"Relevance:          {summary.avg_relevance:.3f}")
    if summary.avg_semantic_relevance is not None:
        print(f"Semantic Relevance: {summary.avg_semantic_relevance:.3f}  [embedding-based]")
    if summary.avg_llm_faithfulness is not None:
        print(f"LLM Faithfulness:   {summary.avg_llm_faithfulness:.3f}  [llm-judge]")
    print(f"Overall:            {summary.avg_overall:.3f}")


if __name__ == "__main__":
    main()
