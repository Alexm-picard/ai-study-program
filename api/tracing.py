"""
In-process request trace store.

Every HTTP request is given a correlation ID by CorrelationIDMiddleware.
The TraceMiddleware records that ID together with per-request timing.
Code deeper in the stack (e.g. RAGQueryEngine) can add named stage
timings via ``add_stage()``.

The most recent 1 000 traces are kept in a bounded deque.  The
``GET /internal/trace/{request_id}`` endpoint lets you inspect the full
pipeline timing for a request by its ID.

Example output:
    {
      "request_id": "a1b2c3d4",
      "method": "POST",
      "path": "/study/query",
      "status_code": 200,
      "duration_ms": 1432,
      "stages": {
        "cache_check": 3,
        "embed": 148,
        "vector_search": 82,
        "mmr_rerank": 12,
        "llm_call": 1187
      }
    }
"""

import time
from collections import deque
from dataclasses import dataclass, field
from threading import Lock
from typing import Optional

_MAX_TRACES = 1_000
_store: deque = deque(maxlen=_MAX_TRACES)
_index: dict[str, "RequestTrace"] = {}  # request_id → trace (most recent N)
_lock = Lock()


@dataclass
class RequestTrace:
    request_id: str
    method: str
    path: str
    status_code: int = 0
    start_time: float = field(default_factory=time.monotonic)
    end_time: Optional[float] = None
    stages: dict[str, int] = field(default_factory=dict)  # stage_name → ms

    @property
    def duration_ms(self) -> Optional[int]:
        if self.end_time is None:
            return None
        return round((self.end_time - self.start_time) * 1000)

    def to_dict(self) -> dict:
        return {
            "request_id": self.request_id,
            "method": self.method,
            "path": self.path,
            "status_code": self.status_code,
            "duration_ms": self.duration_ms,
            "stages": dict(self.stages),
        }


def start_trace(request_id: str, method: str, path: str) -> RequestTrace:
    """Begin tracking a new request. Called by TraceMiddleware."""
    trace = RequestTrace(request_id=request_id, method=method, path=path)
    with _lock:
        # If the deque is full, remove the evicted entry from the index too.
        if len(_store) == _MAX_TRACES:
            oldest: RequestTrace = _store[0]
            _index.pop(oldest.request_id, None)
        _store.append(trace)
        _index[request_id] = trace
    return trace


def finish_trace(request_id: str, status_code: int) -> None:
    """Mark the request as complete. Called by TraceMiddleware."""
    with _lock:
        trace = _index.get(request_id)
        if trace:
            trace.end_time = time.monotonic()
            trace.status_code = status_code


def add_stage(request_id: str, stage_name: str, duration_ms: int) -> None:
    """Record the wall-clock time for a named pipeline stage."""
    with _lock:
        trace = _index.get(request_id)
        if trace:
            trace.stages[stage_name] = duration_ms


def get_trace(request_id: str) -> Optional[dict]:
    """Return the trace dict for a request ID, or None if not found."""
    with _lock:
        trace = _index.get(request_id)
        return trace.to_dict() if trace else None


def recent_traces(limit: int = 50) -> list[dict]:
    """Return the most recent ``limit`` completed traces, newest first."""
    with _lock:
        completed = [t for t in _store if t.end_time is not None]
    return [t.to_dict() for t in reversed(completed[-limit:])]
