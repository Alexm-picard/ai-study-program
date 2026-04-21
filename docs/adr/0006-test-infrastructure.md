# ADR 0006 — Test Infrastructure: sys.modules Stubbing (current), Testcontainers (target)

**Status:** Proposed
**Date:** 2026-04-17

## Context

The current test suite mounts third-party SDKs (Pinecone, Supabase, Redis, Clerk, Stripe, PostHog) at `sys.modules` level before any application import, and monkey-patches PostgreSQL-specific types (UUID, JSONB, ARRAY) to SQLite equivalents. The `client` fixture sets `raise_server_exceptions=False`.

This approach has one critical flaw: **tests do not exercise the actual database code paths**. A migration that passes type-checking and unit tests can still fail in production if it relies on pgvector operators, JSONB containment queries, or transactional isolation that SQLite does not support.

The target state is `testcontainers[postgres,redis]`:

```python
@pytest.fixture(scope="session")
def postgres_container():
    with PostgresContainer("pgvector/pgvector:pg16") as pg:
        yield pg.get_connection_url()

@pytest.fixture()
def db(postgres_container):
    # Each test runs in a savepoint; rolls back at teardown
    ...
```

Only outbound paid APIs (Cloudflare AI, Clerk JWKS, Supabase Storage) remain stubbed via `respx` HTTP-level mocking or a local keypair for JWT minting.

## Decision

Defer testcontainers until a focused Phase 4 sprint. The current SQLite-backed tests still provide ~88% coverage of business logic and catch regressions in service-layer code, making the risk of the deferral acceptable in the short term.

## Consequences

- **Current risk:** Async SQLAlchemy migration (ADR 0005) cannot be validated safely until containers are in place.
- **After migration:** Coverage badge reflects real Postgres behavior. False positives from SQLite quirks eliminated. `raise_server_exceptions=False` can be removed.
- **Cost:** `testcontainers` adds ~15–30 s to the test run (container startup). Session-scoped fixtures amortize this across all tests.
