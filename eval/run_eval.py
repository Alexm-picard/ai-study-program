"""
RAG evaluation runner.

Usage:
    python -m eval.run_eval                      # full eval against live RAG
    python -m eval.run_eval --offline             # offline mode (no API calls)
    python -m eval.run_eval --category biology    # filter by category

The runner loads the evaluation dataset, runs each question through the
RAG pipeline (or simulates it in offline mode), computes metrics, and
generates a timestamped report.
"""

import argparse
import json
import logging
import sys
from datetime import datetime
from pathlib import Path

from eval.metrics import EvalResult, EvalSummary, evaluate_single

logger = logging.getLogger(__name__)

EVAL_DIR = Path(__file__).parent
DATASET_PATH = EVAL_DIR / "dataset.json"
RESULTS_DIR = EVAL_DIR / "results"


def load_dataset(category: str | None = None) -> list[dict]:
    """Load evaluation entries, optionally filtered by category."""
    with open(DATASET_PATH) as f:
        data = json.load(f)

    entries = data["entries"]
    if category:
        entries = [e for e in entries if e["category"] == category]
    return entries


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


def run_live_eval(entries: list[dict]) -> EvalSummary:
    """Evaluate against the live RAG pipeline.

    Requires a running backend or importable services with valid
    credentials.  Each question is sent through the RAG engine and the
    response is scored against the ground truth.
    """
    import asyncio

    from services.rag_engine import get_rag_engine

    # We need a DB session for pgvector search — use a throwaway session.
    from models.database import SessionLocal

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


def generate_report(summary: EvalSummary) -> str:
    """Generate a markdown report from evaluation results."""
    timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    n = len(summary.results)

    lines = [
        "# RAG Evaluation Report",
        "",
        f"**Dataset**: {summary.dataset_name}",
        f"**Timestamp**: {timestamp}",
        f"**Questions evaluated**: {n}",
        "",
        "## Aggregate Scores",
        "",
        "| Metric | Score |",
        "|--------|-------|",
        f"| Context Precision | {summary.avg_context_precision:.3f} |",
        f"| Context Recall | {summary.avg_context_recall:.3f} |",
        f"| Answer Faithfulness | {summary.avg_faithfulness:.3f} |",
        f"| Answer Relevance | {summary.avg_relevance:.3f} |",
        f"| **Overall** | **{summary.avg_overall:.3f}** |",
        "",
        "## Per-Category Breakdown",
        "",
    ]

    # Group by category
    categories: dict[str, list[EvalResult]] = {}
    for r in summary.results:
        # Extract category from question ID if available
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
            "| ID | Precision | Recall | Faithfulness | Relevance | Overall |",
            "|----|-----------|--------|--------------|-----------|---------|",
        ]
    )
    for i, r in enumerate(summary.results):
        qid = _current_entries[i]["id"] if i < len(_current_entries) else f"q{i}"
        lines.append(
            f"| {qid} | {r.context_precision:.3f} | {r.context_recall:.3f} | "
            f"{r.faithfulness:.3f} | {r.relevance:.3f} | {r.overall_score:.3f} |"
        )

    return "\n".join(lines)


# Module-level ref for report generation
_current_entries: list[dict] = []


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    parser = argparse.ArgumentParser(description="Run RAG evaluation")
    parser.add_argument("--offline", action="store_true", help="Use offline baseline mode")
    parser.add_argument("--category", type=str, help="Filter by category")
    args = parser.parse_args()

    global _current_entries
    _current_entries = load_dataset(category=args.category)

    if not _current_entries:
        print("No evaluation entries found.")
        sys.exit(1)

    print(f"Running evaluation on {len(_current_entries)} entries...")

    if args.offline:
        summary = run_offline_eval(_current_entries)
    else:
        summary = run_live_eval(_current_entries)

    report = generate_report(summary)

    # Save report
    RESULTS_DIR.mkdir(exist_ok=True)
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    mode = "offline" if args.offline else "live"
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
            "overall": summary.avg_overall,
        },
        "results": [
            {
                "question": r.question,
                "context_precision": r.context_precision,
                "context_recall": r.context_recall,
                "faithfulness": r.faithfulness,
                "relevance": r.relevance,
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
    print(f"Overall:            {summary.avg_overall:.3f}")


if __name__ == "__main__":
    main()
