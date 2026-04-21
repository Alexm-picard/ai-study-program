# ADR 0005 — Database Driver: Synchronous SQLAlchemy (current), Async Deferred

**Status:** Proposed
**Date:** 2026-04-17

## Context

FastAPI is an async framework. Running synchronous SQLAlchemy `Session` calls inside async route handlers blocks the event loop for the duration of every database query, limiting throughput under concurrent load.

The correct solution is `AsyncSession` + `asyncpg` (replacing `psycopg2-binary`):

```python
create_async_engine("postgresql+asyncpg://...")
async_sessionmaker(...)
async def get_db() -> AsyncSession: ...
```

Every route that uses `db: Session = Depends(get_db)` becomes `db: AsyncSession = Depends(get_db)` and every `db.query(...)` becomes `await db.execute(select(...))`.

## Decision

The async migration is deferred until testcontainers (Phase 4) are in place.

Reason: converting sync → async SQLAlchemy across ~40 routes simultaneously is a high-risk refactor. Without real Postgres containers in the test suite (currently SQLite-based), async SQLAlchemy issues (e.g., lazy-load across `await` boundaries, connection pool exhaustion) would not be caught until production. The migration will be safe only after:

1. `testcontainers[postgres,redis]` replaces the SQLite test backend (Phase 4.1).
2. `asyncpg` is confirmed compatible with the `pgvector` extension under test.

## Consequences

- **Current state (sync):** The event loop is blocked during DB queries. Under light load this is not observable; under >50 concurrent users it will degrade response times.
- **After migration (async):** Event loop freed during I/O; throughput scales linearly with connection pool size.
- **Compatibility note:** Alembic and the eval CLI will retain a sync engine (`models/sync_database.py`) since they run outside the async context.
