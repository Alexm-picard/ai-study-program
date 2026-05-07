# Performance benchmarks

Pure-Python benchmarks using
[pytest-benchmark](https://pytest-benchmark.readthedocs.io/). Each
benchmark exercises a hot code path end-to-end with test doubles — no
network, no LLM, no real DB — so a regression here is almost always a
pure-algorithmic regression.

The CI job runs these against the checked-in baseline (see
`baseline.json`) and **fails the build** when any benchmark regresses
by more than 25 %. Updating the baseline is a deliberate, separate
commit with a clear justification.

## Running locally

```bash
venv/bin/python -m pytest tests/benchmarks/ --benchmark-only -q
```

## Updating the baseline

After a legitimate optimisation or hardware change:

```bash
venv/bin/python -m pytest tests/benchmarks/ --benchmark-only \
    --benchmark-autosave
cp .benchmarks/*/000*.json tests/benchmarks/baseline.json
```

Commit `baseline.json` with a message explaining why the baseline moved.

## Coverage

Benchmarks live for operations on the user-facing request critical path:

- `test_mmr_reranking.py` — MMR diversity re-ranker over 100 chunks
- `test_prompt_construction.py` — RAG prompt builder + sealing
- `test_sm2_scheduler.py` — spaced-repetition scheduler update
- `test_output_sanitizer.py` — LLM output hygiene filter
- `test_analytics_aggregates.py` — pure date-math aggregation

Add a new benchmark when a code path (a) ships on the user-facing
response path AND (b) has algorithmic complexity the compiler can't
hide (O(n log n) reranking, token-level prompt work, etc.). Don't
benchmark things dominated by network calls — use the load test for
those.
