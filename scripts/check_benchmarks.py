"""CI benchmark regression gate.

Runs ``pytest-benchmark`` against the checked-in baseline and fails the
build when any benchmark's mean exceeds the baseline by more than the
configured threshold (default 25%). Machine-independent: compares the
*ratio* of new vs baseline means, so CI-runner jitter doesn't matter as
long as the same runner shape is used both times.

Usage::

    venv/bin/python scripts/check_benchmarks.py \
        --current  latest.json \
        --baseline tests/benchmarks/baseline.json \
        --threshold 1.25
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def load_means(path: Path) -> dict[str, float]:
    """Return ``{benchmark_name: mean_seconds}`` for a pytest-benchmark JSON."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return {b["name"]: float(b["stats"]["mean"]) for b in data["benchmarks"]}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--current", type=Path, required=True)
    p.add_argument("--baseline", type=Path, required=True)
    p.add_argument(
        "--threshold",
        type=float,
        default=1.25,
        help="Fail when new_mean / baseline_mean exceeds this ratio (default 1.25)",
    )
    args = p.parse_args()

    # A missing baseline is informational, not a failure. The baseline file
    # is gitignored (machine-specific pytest-benchmark output), so on a fresh
    # checkout / fork / first CI run there's nothing to compare against.
    # Once a trusted baseline is uploaded (e.g. via an S3-backed artifact
    # restore step), this branch stops firing and the regression gate kicks
    # in for real.
    if not args.baseline.exists():
        print(
            f"NOTE: baseline file not found at {args.baseline}. "
            "Skipping regression check (no comparison data available).",
            file=sys.stderr,
        )
        return 0

    try:
        current = load_means(args.current)
        baseline = load_means(args.baseline)
    except (json.JSONDecodeError, KeyError) as exc:
        print(f"ERROR: could not parse benchmark files: {exc}", file=sys.stderr)
        return 2
    except FileNotFoundError as exc:
        # ``--current`` is required and produced by the same CI step; if
        # *that* file is missing the benchmark run itself failed and we
        # want CI to fail loudly, not silently pass.
        print(f"ERROR: current benchmark file missing: {exc}", file=sys.stderr)
        return 2

    regressions: list[tuple[str, float, float]] = []
    new_benchmarks: list[str] = []

    for name, new_mean in current.items():
        base_mean = baseline.get(name)
        if base_mean is None:
            new_benchmarks.append(name)
            continue
        ratio = new_mean / base_mean if base_mean > 0 else float("inf")
        if ratio > args.threshold:
            regressions.append((name, base_mean, new_mean))

    if new_benchmarks:
        print(f"Note: {len(new_benchmarks)} new benchmark(s) without a baseline:")
        for name in new_benchmarks:
            print(f"  - {name}")

    if regressions:
        print(
            f"\nFAIL: {len(regressions)} benchmark(s) regressed by more than "
            f"{(args.threshold - 1) * 100:.0f}%:\n"
        )
        for name, base_mean, new_mean in regressions:
            pct = (new_mean / base_mean - 1) * 100
            print(f"  {name}")
            print(f"    baseline: {base_mean * 1000:.3f} ms")
            print(f"    current:  {new_mean * 1000:.3f} ms")
            print(f"    delta:    +{pct:.1f}%\n")
        return 1

    print(
        f"\nOK: {len(current)} benchmark(s) within {(args.threshold - 1) * 100:.0f}% of baseline."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
