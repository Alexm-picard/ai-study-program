# ADR 0011: FastAPI BackgroundTasks as Primary Document Processing Path

**Status:** Accepted (partially superseded by ADR-0015)
**Date:** 2026-04-21
**See also:** [ADR-0015](./0015-queue-consolidation.md) corrects the dispatch
story below — QStash is not an app-publish target; the production
alternative to BackgroundTasks is SQS behind `QUEUE_BACKEND=sqs`, and
dispatch is mutually exclusive (not dual-write). The BackgroundTasks-vs-queue
trade-off analysis in this ADR remains valid.

## Context

After a document upload, the platform must: extract text, chunk it, generate embeddings, upsert vectors, and build a preview. This pipeline takes 3–30 seconds depending on file type and size.

Two dispatch mechanisms are available:
1. **FastAPI `BackgroundTasks`** — runs in the same process after the HTTP response is returned.
2. **Upstash QStash** — durable message queue that POSTs to `/internal/process-document` with retry logic.

## Decision

Use FastAPI `BackgroundTasks` as the **primary** path. Publish to QStash as a **non-fatal fallback** (best-effort).

```python
background_tasks.add_task(_process_document_background, message)
try:
    qstash_client.publish(...)
except Exception:
    logger.warning("QStash publish failed — background task already scheduled")
```

## Consequences

**Positive:**
- Zero latency added to the upload response: background task starts immediately after 202 is sent.
- No QStash cold-start or network round-trip on the critical path.
- `_process_document_background` uses `with SessionLocal() as db:` — clean context manager lifecycle, no connection leak risk.
- Idempotency enforced via Redis SETNX (`workers/idempotency.py`) so QStash redelivery is safe.

**Negative:**
- If the process restarts during background processing (e.g., Render deploy), the in-flight task is lost. QStash delivery covers this case if the publish succeeded.
- Background tasks share the web worker's thread pool — a surge of large PDFs can increase p99 latency for concurrent HTTP requests. Mitigated by Render's auto-scaling (add workers) rather than per-process queue depth tuning.
- QStash retries are best-effort (publisher can fail silently) — a Render process crash before QStash publish would lose the document entirely. Mitigation: poll for PENDING documents on startup.

**Trade-off accepted:** The dual-dispatch pattern gives us durability without sacrificing the immediate feedback loop that users expect after upload. The edge case (Render restart before QStash publish) is acceptable given Render's typical deploy window (< 5s).
