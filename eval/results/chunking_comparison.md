# Chunking Strategy Benchmark

**Date**: 2026-04-15 21:47:14 UTC
**Sample documents**: 5
**Topics**: biology, computer science, history, physics, machine learning

## Results

| Strategy | Avg Chunks/Doc | Avg Tokens/Chunk | Total Chunks | Coherence (↑) | Boundary Overlap (↓) |
|----------|---------------|------------------|--------------|---------------|----------------------|
| FIXED_SIZE | 1.0 | 232.8 | 5 | 0.148 | 0.095 |
| SLIDING_WINDOW | 1.0 | 232.8 | 5 | 0.148 | 0.095 |
| SEMANTIC_PARAGRAPH | 4.4 | 52.9 | 22 | 0.169 | 0.120 |

## Analysis

- **Best coherence**: `SEMANTIC_PARAGRAPH` (0.169) — sentences within chunks share more vocabulary, suggesting tighter topic focus.
- **Cleanest boundaries**: `FIXED_SIZE` (0.095) — adjacent chunks have less overlap, indicating cleaner topic transitions.

## Metric Definitions

| Metric | Description | Target |
|--------|-------------|--------|
| Avg Chunks/Doc | Mean number of chunks produced per document | Depends on use case |
| Avg Tokens/Chunk | Mean word count per chunk | 100–300 for retrieval |
| Coherence (↑) | Token overlap between adjacent sentences in a chunk | Higher is better |
| Boundary Overlap (↓) | Token overlap at chunk boundaries | Lower is better |

> **Note**: SEMANTIC_EMBEDDING strategy requires a live embedding function and is
> not benchmarked here. Run `python -m eval.run_eval --compare-strategies` to
> include it with the evaluation dataset's context fields as sample text.
