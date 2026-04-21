# ADR 0007 — Queue Backend: BackgroundTasks + SQS (two modes, one path)

**Status:** Accepted
**Date:** 2026-04-17

## Context

Three queue backends existed simultaneously:

1. **FastAPI `BackgroundTasks`** — in-process, zero infrastructure, immediate execution. Used for local development and low-traffic deployments.
2. **AWS SQS** — durable, at-least-once delivery, dead-letter queue support. Used for production.
3. **Upstash QStash** — HTTP-based queue-as-a-service. Added as a third option but never the primary path.

Having three backends with separate code paths (`if backend == "qstash": ... elif backend == "sqs": ... else: ...`) made every change require three implementations and three test branches.

## Decision

Remove QStash entirely. Keep BackgroundTasks (local dev) and SQS (production) as the two supported modes, selected by `QUEUE_BACKEND=background|sqs`.

**Why SQS over QStash:**
- SQS is already provisioned (AWS free tier, no additional vendor).
- SQS has a mature Python SDK (`boto3`) with well-known retry and DLQ semantics.
- QStash requires a separate Upstash account, a signing secret, and a public webhook endpoint — three infrastructure dependencies for equivalent functionality.

## Consequences

- **Positive:** Single dispatch function; test matrix halved; one fewer vendor secret in production.
- **Negative:** Upstash users who adopted QStash for its HTTP-push model lose that option.
- **Idempotency:** Both paths call the same `process_document_message` function. Redis SETNX idempotency (`workers/idempotency.py`) ensures re-deliveries (SQS at-least-once) are safe.
