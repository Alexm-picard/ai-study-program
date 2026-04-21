# ADR 0002 — SRS Algorithm: SM-2 (kept), FSRS (removed)

**Status:** Accepted
**Date:** 2026-04-17

## Context

Two spaced-repetition implementations existed in the codebase:

- **SM-2** (`services/spaced_repetition.py`) — wired into every API endpoint, referenced by the eval harness, and covered by tests.
- **FSRS** (`services/fsrs.py`) — added but never wired into any route or test. Dead code.

FSRS is a more modern algorithm with better retention curves for difficult cards, but at zero integration depth it provided no value and increased cognitive overhead.

## Decision

Remove FSRS entirely. Keep SM-2 as the sole SRS algorithm.

## Consequences

- **Positive:** Single code path; no risk of divergence between algorithms; eval results are unambiguous.
- **Negative:** FSRS's superior retention model is unavailable. Reintroduction would require: wiring a new `algorithm` column on the `flashcards` table, migrating existing card schedules, and updating the eval harness.
- **Future path:** If FSRS is reintroduced, it should replace SM-2 entirely (not coexist) with a data migration to convert `easiness_factor` / `interval` to FSRS `stability` / `difficulty`.
