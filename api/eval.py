"""Public endpoint exposing RAG evaluation results.

Eval scores (Context Precision, Faithfulness, etc.) are non-sensitive
marketing data — they're already published in README.md and rendered
on the public /how-it-works page. This endpoint is intentionally
public so the EvalDashboard can render without leaking a secret in
browser-side JavaScript.

If you ever store sensitive data in eval results (e.g. raw user
queries from a private dataset), move this back behind authentication
and serve it via a server-rendered page instead of a browser fetch.
"""

import glob
import json
import logging
import os
from typing import Any

from fastapi import APIRouter, HTTPException, status

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/eval", tags=["eval"])


@router.get("/results")
async def eval_results(limit: int = 10) -> dict[str, Any]:
    """Return the most recent RAG evaluation results.

    Reads JSON result files from ``eval/results/`` (newest first) and
    returns the aggregate metrics + per-question breakdown for the
    latest run. Up to ``limit`` historical runs are included in
    ``history`` (aggregate only — full per-question data is omitted to
    keep the payload small).
    """
    results_dir = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "eval",
        "results",
    )
    pattern = os.path.join(results_dir, "eval_*.json")
    files = sorted(glob.glob(pattern), reverse=True)

    if not files:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No eval results found. Run 'make eval-offline' or 'make eval-mock-llm' first.",
        )

    with open(files[0]) as f:
        latest = json.load(f)

    history = []
    for path in files[1 : min(limit, len(files))]:
        try:
            with open(path) as f:
                data = json.load(f)
            history.append(
                {
                    "timestamp": data.get("timestamp"),
                    "dataset": data.get("dataset"),
                    "aggregate": data.get("aggregate"),
                    "file": os.path.basename(path),
                }
            )
        except (OSError, json.JSONDecodeError) as exc:
            # Skip a single corrupt or unreadable file so one bad row
            # doesn't blank the whole dashboard. Logged for visibility.
            logger.warning("Skipping unreadable eval result %s: %s", path, exc)
            continue

    return {
        "latest": latest,
        "history": history,
        "result_count": len(files),
    }
