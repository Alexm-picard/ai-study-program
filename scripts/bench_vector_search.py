"""
Benchmark pgvector cosine similarity search at various chunk counts.

Usage:
    python scripts/bench_vector_search.py --n 10000
    python scripts/bench_vector_search.py --n 100000
    python scripts/bench_vector_search.py --n 1000000

Requires DATABASE_URL (or DIRECT_DATABASE_URL) pointing to a Postgres instance
with the pgvector extension and the chunks table.

Outputs p50, p95, p99 latency in milliseconds for a nearest-neighbour query
across n synthetic chunks, with and without an HNSW index.

The script inserts synthetic data, runs the benchmark, then cleans up.
"""

import argparse
import os
import sys
import time
import uuid
from pathlib import Path

repo_root = Path(__file__).parent.parent
sys.path.insert(0, str(repo_root))

try:
    from dotenv import load_dotenv

    load_dotenv(repo_root / ".env")
except ImportError:
    pass

import numpy as np
import sqlalchemy as sa
from sqlalchemy import text

EMBEDDING_DIM = int(os.environ.get("EMBEDDING_DIM", "1024"))
BATCH_SIZE = 500
QUERY_ROUNDS = 100


def _get_engine():
    url = os.environ.get("DATABASE_URL") or os.environ.get("DIRECT_DATABASE_URL")
    if not url:
        print("ERROR: DATABASE_URL not set")
        sys.exit(1)
    return sa.create_engine(url, pool_pre_ping=True)


def _percentile(data: list[float], pct: float) -> float:
    data_sorted = sorted(data)
    k = (len(data_sorted) - 1) * pct / 100
    lo, hi = int(k), min(int(k) + 1, len(data_sorted) - 1)
    return data_sorted[lo] + (data_sorted[hi] - data_sorted[lo]) * (k - lo)


def run_bench(engine, n: int, table: str = "bench_chunks") -> dict:
    rng = np.random.default_rng(42)
    query_vec = rng.standard_normal(EMBEDDING_DIM).astype(np.float32)
    query_vec /= np.linalg.norm(query_vec)
    query_list = query_vec.tolist()

    latencies_ms: list[float] = []
    with engine.connect() as conn:
        for _ in range(QUERY_ROUNDS):
            t0 = time.perf_counter()
            conn.execute(
                text(
                    f"SELECT chunk_id FROM {table} "
                    f"ORDER BY embedding <=> CAST(:vec AS vector) LIMIT 10"
                ),
                {"vec": str(query_list)},
            ).fetchall()
            latencies_ms.append((time.perf_counter() - t0) * 1000)

    return {
        "n": n,
        "p50_ms": round(_percentile(latencies_ms, 50), 2),
        "p95_ms": round(_percentile(latencies_ms, 95), 2),
        "p99_ms": round(_percentile(latencies_ms, 99), 2),
    }


def main():
    parser = argparse.ArgumentParser(description="Benchmark pgvector search")
    parser.add_argument("--n", type=int, default=10_000, help="Number of chunks to insert")
    args = parser.parse_args()
    n = args.n

    engine = _get_engine()
    table = f"bench_chunks_{n}"
    rng = np.random.default_rng(0)

    print(f"\n=== pgvector benchmark: {n:,} chunks, dim={EMBEDDING_DIM} ===\n")

    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        conn.execute(text(f"DROP TABLE IF EXISTS {table}"))
        conn.execute(
            text(
                f"CREATE TABLE {table} ("
                f"  chunk_id uuid PRIMARY KEY DEFAULT gen_random_uuid(), "
                f"  embedding vector({EMBEDDING_DIM})"
                f")"
            )
        )

    print(f"Inserting {n:,} rows in batches of {BATCH_SIZE}...")
    inserted = 0
    while inserted < n:
        batch_n = min(BATCH_SIZE, n - inserted)
        vecs = rng.standard_normal((batch_n, EMBEDDING_DIM)).astype(np.float32)
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        vecs /= norms
        rows = [{"cid": str(uuid.uuid4()), "vec": str(v.tolist())} for v in vecs]
        with engine.begin() as conn:
            conn.execute(
                text(
                    f"INSERT INTO {table} (chunk_id, embedding) VALUES (:cid, CAST(:vec AS vector({EMBEDDING_DIM})))"
                ),
                rows,
            )
        inserted += batch_n
        print(f"  {inserted:,}/{n:,}", end="\r")

    print(f"\nInserted {n:,} rows. Running {QUERY_ROUNDS} sequential scan queries...")
    seqscan_result = run_bench(engine, n, table)
    print(
        f"Sequential scan: p50={seqscan_result['p50_ms']}ms  p95={seqscan_result['p95_ms']}ms  p99={seqscan_result['p99_ms']}ms"
    )

    print("Creating HNSW index (m=16, ef_construction=64)...")
    with engine.begin() as conn:
        conn.execute(
            text(
                f"CREATE INDEX {table}_hnsw_idx ON {table} "
                f"USING hnsw (embedding vector_cosine_ops) "
                f"WITH (m = 16, ef_construction = 64)"
            )
        )
    print(f"Running {QUERY_ROUNDS} HNSW queries...")
    hnsw_result = run_bench(engine, n, table)
    print(
        f"HNSW index:      p50={hnsw_result['p50_ms']}ms  p95={hnsw_result['p95_ms']}ms  p99={hnsw_result['p99_ms']}ms"
    )

    speedup_p95 = seqscan_result["p95_ms"] / max(hnsw_result["p95_ms"], 0.01)
    print(f"\nHNSW speedup at p95: {speedup_p95:.1f}x")
    print(
        f"Target: p95 < 50ms at {n:,} chunks — {'PASS' if hnsw_result['p95_ms'] < 50 else 'FAIL'}"
    )

    with engine.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS {table}"))
    print("\nCleanup complete.")


if __name__ == "__main__":
    main()
