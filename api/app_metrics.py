"""Application-level Prometheus metrics.

Exposes counters and histograms that the FastAPI + SQLAlchemy auto-
instrumentation layer doesn't capture — things like "how often does the
semantic cache hit" and "how long does the RAG pipeline take end-to-end."

All metrics are registered against the global ``prometheus_client``
registry, which is what ``GET /metrics`` in ``api/main.py`` scrapes.
Scraped path is gated by ``require_internal_network`` — never expose
this surface publicly.
"""

from prometheus_client import Counter, Histogram

# ---------------------------------------------------------------------------
# RAG pipeline
# ---------------------------------------------------------------------------

# Latency of the full /study/query pipeline, bucketed to match SLO math
# (the p95 target is 800 ms — pick buckets that straddle that number).
rag_query_duration_seconds = Histogram(
    "studyforesight_rag_query_duration_seconds",
    "End-to-end latency of the RAG query pipeline.",
    labelnames=("cache_status",),
    buckets=(0.05, 0.1, 0.2, 0.35, 0.5, 0.8, 1.2, 2.0, 5.0),
)

# Cache-effectiveness counters — pair these with rag_query_duration_seconds
# to get hit rate over any time window.
rag_cache_hits_total = Counter(
    "studyforesight_rag_cache_hits_total",
    "Number of /study/query requests served by the semantic or exact cache.",
    labelnames=("cache_type",),  # "exact" | "semantic"
)

rag_cache_misses_total = Counter(
    "studyforesight_rag_cache_misses_total",
    "Number of /study/query requests that fell through to the LLM path.",
)

# ---------------------------------------------------------------------------
# Document ingest
# ---------------------------------------------------------------------------

documents_processed_total = Counter(
    "studyforesight_documents_processed_total",
    "Total documents that reached a terminal processing status.",
    labelnames=("file_type", "status"),  # status: completed | failed
)

document_processing_duration_seconds = Histogram(
    "studyforesight_document_processing_duration_seconds",
    "Time from upload acceptance (202) to terminal processing status.",
    labelnames=("file_type",),
    # Aligned with SLO.md §3 targets.
    buckets=(5, 15, 30, 60, 120, 240, 600),
)

# ---------------------------------------------------------------------------
# External dependencies (LLM, embedding, storage)
# ---------------------------------------------------------------------------

external_call_duration_seconds = Histogram(
    "studyforesight_external_call_duration_seconds",
    "Duration of outbound calls to third-party providers.",
    labelnames=("provider", "operation"),  # e.g. ("cloudflare_ai", "embed")
    buckets=(0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 5.0, 10.0),
)

external_call_failures_total = Counter(
    "studyforesight_external_call_failures_total",
    "Count of outbound calls that raised or returned a non-2xx.",
    labelnames=("provider", "operation"),
)

# ---------------------------------------------------------------------------
# Circuit breaker state transitions
# ---------------------------------------------------------------------------

circuit_breaker_trips_total = Counter(
    "studyforesight_circuit_breaker_trips_total",
    "CLOSED → OPEN transitions on the named breaker.",
    labelnames=("breaker",),
)


__all__ = [
    "rag_query_duration_seconds",
    "rag_cache_hits_total",
    "rag_cache_misses_total",
    "documents_processed_total",
    "document_processing_duration_seconds",
    "external_call_duration_seconds",
    "external_call_failures_total",
    "circuit_breaker_trips_total",
]
