# ADR 0012: Hypothesis Property-Based Testing for SM-2 Algorithm

**Status:** Accepted
**Date:** 2026-04-21

## Context

The SM-2 spaced repetition algorithm (`services/spaced_repetition.py`) has non-obvious invariants:

- Easiness factor must stay in `[1.3, ∞)` — values below 1.3 cause runaway interval shrinkage.
- For quality ratings ≥ 3, interval must be non-decreasing across successive reviews.
- For quality ratings < 3, the card resets to interval 1 and repetition count 0.
- `next_review_time` must always be in the future relative to the review time.

These invariants are hard to verify exhaustively with hand-written examples but break naturally under edge-case inputs (quality = 0 on a brand-new card, float precision at the 1.3 boundary, large interval values).

## Decision

Use the **Hypothesis** library (`@given`, `st.integers`, `st.floats`) to property-test SM-2 rather than only example-based unit tests.

```python
@given(
    quality=st.integers(min_value=0, max_value=5),
    repetitions=st.integers(min_value=0, max_value=20),
    easiness=st.floats(min_value=1.3, max_value=5.0, allow_nan=False),
    interval=st.integers(min_value=1, max_value=365),
)
def test_sm2_easiness_never_falls_below_minimum(quality, repetitions, easiness, interval):
    result = calculate_sm2(quality, repetitions, easiness, interval)
    assert result.easiness_factor >= 1.3
```

## Consequences

**Positive:**
- Hypothesis finds counterexamples that manual testing misses — discovered two boundary bugs during initial test run (easiness clamping off-by-one at exactly 1.3).
- Shrinks failures to minimal reproducible inputs automatically.
- Tests run in ~200ms on CI (Hypothesis default 100 examples); can increase for nightly runs.
- Property tests double as executable specification: each `@given` test documents an invariant.

**Negative:**
- Non-deterministic failure mode: a property violation found in one CI run may not reproduce immediately on the next if the seed changes. Mitigated by `@settings(deriving=True)` and saving the failing database.
- Hypothesis adds ~3s to the first run (database generation). Cached on subsequent runs.
- Requires developers to think in terms of invariants rather than examples — slightly higher conceptual overhead than `assert calculate_sm2(3, 0, 2.5, 1).interval == 1`.

**Trade-off accepted:** The SM-2 algorithm is the core learning engine. Bugs in it silently degrade review quality without visible errors. Property-based testing is the most cost-effective way to gain high confidence in this specific module.
