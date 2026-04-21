"""Real-time collaborative editing WebSocket endpoint.

Uses Yjs binary protocol over WebSockets. All transport, auth, and connection
bookkeeping is delegated to ``services.collab_broker``.
"""

import asyncio
import logging
import uuid
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from models.database import SessionLocal
from models.editor_document import EditorDocument
from services import collab_broker as broker

logger = logging.getLogger(__name__)

collab_router = APIRouter(tags=["collab"])

_WS_HEARTBEAT_TIMEOUT = 60.0


@collab_router.websocket("/collab/{doc_id}")
async def collab_ws(
    websocket: WebSocket,
    doc_id: str,
    token: Optional[str] = Query(default=None),
) -> None:
    """Yjs WebSocket relay for real-time co-editing.

    Connect with:  ws://<host>/collab/<doc_id>?token=<clerk_jwt>
    """
    db = SessionLocal()
    try:
        if not token:
            await websocket.close(code=4001, reason="Missing auth token")
            return

        user = broker.get_user_from_token(token, db)
        if not user:
            await websocket.close(code=4001, reason="Invalid auth token")
            return

        try:
            doc_uuid = UUID(doc_id)
        except ValueError:
            await websocket.close(code=4004, reason="Invalid doc ID")
            return

        doc = (
            db.query(EditorDocument)
            .filter(
                EditorDocument.doc_id == doc_uuid,
                EditorDocument.deleted_at.is_(None),
            )
            .first()
        )
        if not doc or not broker.has_access(doc, user, db):
            await websocket.close(code=4003, reason="Access denied")
            return

        writable = broker.can_write(doc, user, db)
        persisted_state: Optional[bytes] = doc.yjs_state
    finally:
        db.close()

    await websocket.accept()

    conn_id_bytes = uuid.uuid4().bytes
    room_key = doc_id

    await broker.register_connection(websocket, str(user.user_id), doc_id, conn_id_bytes)

    redis = await broker.get_redis()
    use_redis = redis is not None

    if not use_redis:
        await broker.room_add(room_key, websocket)

    logger.info(
        "WS collab: user %s joined doc %s (%s) via %s",
        user.user_id,
        doc_id,
        "rw" if writable else "ro",
        "redis" if use_redis else "in-process",
    )

    if persisted_state:
        try:
            await websocket.send_bytes(persisted_state)
        except Exception:
            pass

    subscriber_task: Optional[asyncio.Task] = None
    if use_redis:
        subscriber_task = asyncio.create_task(
            broker.redis_subscriber(websocket, doc_id, conn_id_bytes)
        )

    last_update: Optional[bytes] = None
    try:
        while True:
            try:
                data = await asyncio.wait_for(
                    websocket.receive_bytes(), timeout=_WS_HEARTBEAT_TIMEOUT
                )
            except asyncio.TimeoutError:
                logger.info("WS collab: heartbeat timeout for doc %s", doc_id)
                await websocket.close(code=1001, reason="Heartbeat timeout")
                break

            await broker.touch_connection(websocket)
            last_update = data

            if not writable:
                continue

            if use_redis:
                try:
                    await redis.publish(broker.channel(doc_id), broker.pack(conn_id_bytes, data))
                except Exception as exc:
                    logger.warning("Redis publish failed, degrading to in-process: %s", exc)
                    use_redis = False
                    await broker.room_add(room_key, websocket)
            else:
                await broker.room_broadcast_inprocess(room_key, websocket, data)

    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("WS collab error for doc %s", doc_id)
    finally:
        if subscriber_task and not subscriber_task.done():
            subscriber_task.cancel()
            try:
                await subscriber_task
            except asyncio.CancelledError:
                pass

        await broker.unregister_connection(websocket)

        if not use_redis:
            room_empty = await broker.room_discard(room_key, websocket)
        else:
            room_empty = await broker.redis_room_empty(redis, doc_id)

        if room_empty and last_update:
            asyncio.create_task(broker.persist_state(doc_id, last_update))

        logger.info(
            "WS collab: user %s left doc %s, total connections %d",
            user.user_id,
            doc_id,
            len(broker.registry),
        )
