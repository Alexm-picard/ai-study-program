"""
Collaboration broker — Redis pub/sub fan-out with in-process fallback.

Extracted from ``api/editor_collab.py`` so the WebSocket router can stay thin.
All transport, connection bookkeeping, auth, access-checking, and Yjs-state
persistence logic lives here.

Architecture:
- Every WebSocket publishes received Yjs messages to a Redis channel
  ``collab:{doc_id}``.
- A per-connection background task subscribes to the same channel and forwards
  messages to the WebSocket, filtering out the connection's own messages via a
  ``conn_id`` prefix in each published payload.
- If Redis is unavailable, we fall back to an in-process broadcast dict so
  local dev without Redis still works.

Published payload format (binary):
    [16 bytes: conn_id as UUID bytes] + [N bytes: raw Yjs binary message]
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Optional
from uuid import UUID

from fastapi import WebSocket
from sqlalchemy.orm import Session

from api.auth import _validate_clerk_token_sync
from models.database import SessionLocal
from models.editor_document import EditorDocument
from models.editor_document_collaborator import EditorDocumentCollaborator
from models.user import User

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Redis pub/sub setup (async)
# ---------------------------------------------------------------------------

_redis_client: Optional[object] = None  # redis.asyncio.Redis or None
_redis_available = False
_redis_init_lock = asyncio.Lock()


async def get_redis():
    """Lazy-init the async Redis client; returns None if unavailable."""
    global _redis_client, _redis_available
    if _redis_client is not None:
        return _redis_client if _redis_available else None
    async with _redis_init_lock:
        if _redis_client is not None:
            return _redis_client if _redis_available else None
        try:
            import redis.asyncio as aioredis

            from api.config import settings

            client = aioredis.from_url(
                settings.redis_url,
                encoding="utf-8",
                decode_responses=False,  # binary payloads
                socket_connect_timeout=2,
                socket_timeout=2,
            )
            await client.ping()
            _redis_client = client
            _redis_available = True
            logger.info("Collab: Redis pub/sub connected (%s)", settings.redis_url)
        except Exception as exc:
            logger.warning(
                "Collab: Redis unavailable (%s) — falling back to in-process broadcast. "
                "Set REDIS_URL to enable horizontal scaling.",
                exc,
            )
            _redis_available = False
        return _redis_client if _redis_available else None


def is_redis_available() -> bool:
    return _redis_available


def channel(doc_id: str) -> str:
    return f"collab:{doc_id}"


def pack(conn_id: bytes, data: bytes) -> bytes:
    """Prepend 16-byte conn_id to binary Yjs payload."""
    return conn_id + data


def unpack(payload: bytes) -> tuple[bytes, bytes]:
    """Split payload into (conn_id_bytes, yjs_data)."""
    return payload[:16], payload[16:]


# ---------------------------------------------------------------------------
# In-process fallback (single-process deployments without Redis)
# ---------------------------------------------------------------------------

rooms: dict[str, set[WebSocket]] = defaultdict(set)
rooms_lock = asyncio.Lock()


# ---------------------------------------------------------------------------
# Per-connection metadata
# ---------------------------------------------------------------------------


@dataclass
class ConnInfo:
    user_id: str
    doc_id: str
    conn_id: bytes  # 16-byte UUID — used as pub/sub sender filter
    connected_at: float = field(default_factory=time.monotonic)
    last_seen: float = field(default_factory=time.monotonic)


registry: dict[int, ConnInfo] = {}  # id(websocket) → ConnInfo
registry_lock = asyncio.Lock()


def ws_stats() -> dict:
    """Return a snapshot of active WebSocket connection statistics."""
    docs: dict[str, int] = defaultdict(int)
    now = time.monotonic()
    for info in registry.values():
        docs[info.doc_id] += 1
    return {
        "active_connections": len(registry),
        "documents_with_editors": len(docs),
        "connections_per_document": dict(docs),
        "oldest_connection_age_seconds": (
            round(now - min((i.connected_at for i in registry.values()), default=now))
            if registry
            else 0
        ),
        "broadcast_backend": "redis" if _redis_available else "in-process",
    }


# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------


def get_user_from_token(token: str, db: Session) -> Optional[User]:
    try:
        payload = _validate_clerk_token_sync(token)
        clerk_user_id = payload.get("sub")
        if not clerk_user_id:
            return None
        return db.query(User).filter(User.clerk_user_id == clerk_user_id).first()
    except Exception:
        return None


def has_access(doc: EditorDocument, user: User, db: Session) -> bool:
    if doc.user_id == user.user_id:
        return True
    return (
        db.query(EditorDocumentCollaborator)
        .filter(
            EditorDocumentCollaborator.doc_id == doc.doc_id,
            EditorDocumentCollaborator.user_id == user.user_id,
        )
        .first()
        is not None
    )


def can_write(doc: EditorDocument, user: User, db: Session) -> bool:
    if doc.user_id == user.user_id:
        return True
    collab = (
        db.query(EditorDocumentCollaborator)
        .filter(
            EditorDocumentCollaborator.doc_id == doc.doc_id,
            EditorDocumentCollaborator.user_id == user.user_id,
        )
        .first()
    )
    return collab is not None and collab.permission == "editor"


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------


async def persist_state(doc_id_str: str, state: bytes) -> None:
    try:
        db = SessionLocal()
        try:
            doc = db.query(EditorDocument).filter(EditorDocument.doc_id == UUID(doc_id_str)).first()
            if doc:
                doc.yjs_state = state
                db.commit()
        finally:
            db.close()
    except Exception:
        logger.exception("Failed to persist Yjs state for doc %s", doc_id_str)


# ---------------------------------------------------------------------------
# Redis subscriber task — runs as a background coroutine per connection
# ---------------------------------------------------------------------------


async def redis_subscriber(
    websocket: WebSocket,
    doc_id: str,
    own_conn_id: bytes,
) -> None:
    """Subscribe to the Redis channel for doc_id and forward messages to websocket.

    Skips messages sent by this connection (identified by own_conn_id).
    Exits when the websocket closes or an error occurs.
    """
    redis = await get_redis()
    if redis is None:
        return
    pubsub = redis.pubsub()
    try:
        await pubsub.subscribe(channel(doc_id))
        async for message in pubsub.listen():
            if message["type"] != "message":
                continue
            payload: bytes = message["data"]
            if len(payload) < 16:
                continue
            sender_id, yjs_data = unpack(payload)
            if sender_id == own_conn_id:
                # Echo suppression — don't send our own updates back to us
                continue
            try:
                await websocket.send_bytes(yjs_data)
            except Exception:
                break  # websocket closed
    except asyncio.CancelledError:
        pass
    except Exception:
        logger.exception("Redis subscriber error for doc %s", doc_id)
    finally:
        try:
            await pubsub.unsubscribe(channel(doc_id))
            await pubsub.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Connection registry helpers
# ---------------------------------------------------------------------------


async def register_connection(
    websocket: WebSocket, user_id: str, doc_id: str, conn_id: bytes
) -> None:
    async with registry_lock:
        registry[id(websocket)] = ConnInfo(
            user_id=user_id,
            doc_id=doc_id,
            conn_id=conn_id,
        )


async def unregister_connection(websocket: WebSocket) -> None:
    async with registry_lock:
        registry.pop(id(websocket), None)


async def touch_connection(websocket: WebSocket) -> None:
    async with registry_lock:
        info = registry.get(id(websocket))
        if info:
            info.last_seen = time.monotonic()


async def room_add(room_key: str, websocket: WebSocket) -> None:
    async with rooms_lock:
        rooms[room_key].add(websocket)


async def room_broadcast_inprocess(room_key: str, websocket: WebSocket, data: bytes) -> None:
    """Send ``data`` to every peer in ``room_key`` except ``websocket``.

    Evicts dead sockets from the room as a side effect.
    """
    async with rooms_lock:
        peers = set(rooms[room_key]) - {websocket}

    dead: list[WebSocket] = []
    for peer in peers:
        try:
            await peer.send_bytes(data)
        except Exception:
            dead.append(peer)

    if dead:
        async with rooms_lock:
            for d in dead:
                rooms[room_key].discard(d)


async def room_discard(room_key: str, websocket: WebSocket) -> bool:
    """Remove ``websocket`` from the given in-process room.

    Returns True if the room is now empty.
    """
    async with rooms_lock:
        rooms[room_key].discard(websocket)
        empty = len(rooms[room_key]) == 0
        if empty and room_key in rooms:
            del rooms[room_key]
    return empty


async def redis_room_empty(redis, doc_id: str) -> bool:
    """Use Redis ``PUBSUB NUMSUB`` to check whether any subscribers remain."""
    try:
        counts = await redis.pubsub_numsub(channel(doc_id))
        # counts is a list of (channel, subscriber_count) pairs
        subscriber_count = counts[1] if len(counts) >= 2 else 0
        return subscriber_count == 0
    except Exception:
        return False  # conservative: don't persist if unknown
