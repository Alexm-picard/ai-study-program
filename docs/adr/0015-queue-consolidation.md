# ADR 0015: Queue Consolidation — Single-Dispatch with Durable Idempotency

**Status:** Accepted
**Date:** 2026-04-23
**Supersedes (partially):** ADR-0007 (queue backend), ADR-0011 (BackgroundTasks over QStash)

## Context

A gap-to-mid-level review flagged an apparent "triple queue" pattern in the
document-processing pipeline — FastAPI `BackgroundTasks`, Upstash QStash, and
AWS SQS were all mentioned across code and docs, with no clear canonical owner.

On re-inspection the code is already single-dispatch. The audit conflated
three distinct roles:

1. **In-process executor** — FastAPI `BackgroundTasks` runs the worker in the
   web process after the 202 is returned. Default path.
2. **Durable publisher** — `services/sqs_client.py` publishes to AWS SQS when
   `settings.queue_backend == "sqs"`. Opt-in.
3. **External dispatcher** — `/internal/process-document` accepts signed
   POSTs from upstream producers (Supabase Edge Function, Upstash QStash,
   SQS→Lambda). It is a *receiver*, not a publisher.

`api/documents/upload.py:230-248` uses mutually-exclusive dispatch: if the
durable publish succeeds, the in-process task is not scheduled, and vice
versa. There is no multi-enqueue.

What *was* missing before this ADR:

- A durable idempotency layer for messages arriving on
  `/internal/process-document`. Pre-2026-04-23 the only dedup was Redis
  `SET NX` (`workers/idempotency.IdempotencyStore`). On Redis eviction or
  outage, a duplicate delivery could reprocess a document.
- A single document describing the full queue story so future reviewers
  don't repeat the audit's misreading.

## Decision

**Canonical dispatch: `BackgroundTasks` (default) XOR SQS (opt-in via
`QUEUE_BACKEND=sqs`).** QStash is not an app-publish target — it is one of
several external producers that can POST to `/internal/process-document`.

**Canonical idempotency: two-tier.**

1. **Redis fast path** — `workers/idempotency.IdempotencyStore.try_claim`
   (`SET NX`). Sub-ms, handles 99% of duplicates.
2. **Postgres durable path** — `workers/idempotency.DurableIdempotencyStore.
   try_claim` (`INSERT INTO processed_messages ... ON CONFLICT DO NOTHING`).
   Authoritative. Catches duplicates after Redis eviction.

Both must succeed for a worker to claim a message. See migration
`alembic/versions/0006_processed_messages.py`.

## Implementation map

| Role | Component | File |
|------|-----------|------|
| Upload handler | `POST /documents/upload` | `api/documents/upload.py` |
| Dispatch decision | `_publish_to_queue_backend` | `api/documents/upload.py:121-145` |
| In-process executor | `_process_document_background` | `api/documents/upload.py:148-160` |
| Durable publisher (opt-in) | `SQSClient.publish_document_processing` | `services/sqs_client.py` |
| External receiver | `POST /internal/process-document` | `api/internal.py:55-90` |
| Worker entrypoint | `process_document_message` | `workers/document_processor.py:355` |
| Redis dedup | `IdempotencyStore.try_claim` | `workers/idempotency.py` |
| Postgres dedup | `DurableIdempotencyStore.try_claim` | `workers/idempotency.py` |

## Consequences

**Positive:**

- Correctness: duplicate messages can no longer reprocess a document even if
  Redis evicts the key or the client is briefly unavailable.
- Clarity: one ADR now describes the full queue story; reviewers don't have
  to cross-reference three docs.
- No operational change for the default deployment (Render + BackgroundTasks).
- SQS remains a clean opt-in path for future AWS-hosted topology.

**Negative:**

- A new DB write per processed message (the `INSERT` into
  `processed_messages`). Negligible cost relative to the downstream
  embedding + vector-write work.
- Operators must run `alembic upgrade head` once before the durable tier
  becomes active. The code is backward-compatible: `DurableIdempotencyStore`
  fails closed on DB errors, which means a missing table surfaces as
  "already claimed" and the message is skipped. This is safer than the
  previous silent Redis-only behaviour.

**Deferred:**

- Monitoring: a Grafana panel showing `SELECT count(*) FROM
  processed_messages WHERE claimed_at > now() - interval '1 hour' AND
  status = 'IN_PROGRESS'` will flag stuck messages. Not implemented yet.
- A daily cleanup job for rows older than 7 days. `claimed_at` is indexed;
  a cron that runs `DELETE FROM processed_messages WHERE claimed_at <
  now() - interval '7 days'` is adequate.
