"""
Real-time collaborative editing WebSocket endpoint.

Uses Yjs binary protocol over WebSockets so the Tiptap collaboration extension
can sync document state between multiple simultaneous editors.

Protocol:
- Client connects to  WS /collab/{doc_id}?token=<clerk_jwt>
- Server validates token, checks collaborator access, then joins the in-memory room
- All binary Yjs messages (awareness, updates) are broadcast to every other
  connection in the same room
- On connect the server sends the persisted Yjs state (if any) so late joiners
  get the full document immediately
- On disconnect the server periodically (or immediately if the room empties)
  persists the merged Yjs state back to editor_documents.yjs_state

Rooms are purely in-process (dict keyed by doc_id UUID). This is sufficient for
a single-process deployment on Render. For multi-process scaling, replace the
in-process broadcast with a Redis pub/sub fan-out.
"""

import asyncio
import logging
from collections import defaultdict
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from sqlalchemy.orm import Session

from api.auth import _validate_clerk_token_sync
from models.database import SessionLocal
from models.editor_document import EditorDocument
from models.editor_document_collaborator import EditorDocumentCollaborator
from models.user import User

logger = logging.getLogger(__name__)

collab_router = APIRouter(tags=["collab"])

# ---------------------------------------------------------------------------
# In-process room registry
# room_connections: doc_id → set of active WebSocket connections
# ---------------------------------------------------------------------------

_rooms: dict[str, set[WebSocket]] = defaultdict(set)
_rooms_lock = asyncio.Lock()


# ---------------------------------------------------------------------------
# Auth helper (WebSocket-safe — no HTTPException, returns None on failure)
# ---------------------------------------------------------------------------


def _get_user_from_token(token: str, db: Session) -> Optional[User]:
    """Validate a Clerk JWT and return the User row, or None."""
    try:
        payload = _validate_clerk_token_sync(token)
        clerk_user_id = payload.get("sub")
        if not clerk_user_id:
            return None
        return db.query(User).filter(User.clerk_user_id == clerk_user_id).first()
    except Exception:
        return None


def _has_access(doc: EditorDocument, user: User, db: Session) -> bool:
    """Return True if the user is the owner or an explicit collaborator."""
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


def _can_write(doc: EditorDocument, user: User, db: Session) -> bool:
    """Return True if the user may push Yjs updates (owner or 'editor')."""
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
# Yjs binary message type constants (y-protocols/sync)
# Message type byte 0 identifies the kind of Yjs sync message.
# ---------------------------------------------------------------------------

_YJS_SYNC_STEP1 = 0  # client requests server state vector
_YJS_SYNC_STEP2 = 1  # server sends full state
_YJS_UPDATE = 2  # incremental document update
_YJS_AWARENESS = 1  # awareness (in the awareness protocol, first byte = 1 within sub-protocol)

# We do not implement the full Yjs encoding here — we relay binary verbatim
# between clients (relay mode).  The server additionally:
#  - sends the persisted yjs_state on first connect as a raw sync step-2 blob
#  - stores the latest received update back to the DB when the room empties


async def _persist_state(doc_id_str: str, state: bytes) -> None:
    """Write Yjs binary state to editor_documents.yjs_state in a new session."""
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
# WebSocket endpoint
# ---------------------------------------------------------------------------


@collab_router.websocket("/collab/{doc_id}")
async def collab_ws(
    websocket: WebSocket,
    doc_id: str,
    token: Optional[str] = Query(default=None),
) -> None:
    """
    Yjs WebSocket relay for real-time co-editing.

    Connect with:  ws://<host>/collab/<doc_id>?token=<clerk_jwt>
    """
    # ── Auth & access check ──────────────────────────────────────────────────
    db = SessionLocal()
    try:
        if not token:
            await websocket.close(code=4001, reason="Missing auth token")
            return

        user = _get_user_from_token(token, db)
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
        if not doc or not _has_access(doc, user, db):
            await websocket.close(code=4003, reason="Access denied")
            return

        writable = _can_write(doc, user, db)
        # Capture persisted state before closing the DB session
        persisted_state: Optional[bytes] = doc.yjs_state
    finally:
        db.close()

    # ── Accept connection ────────────────────────────────────────────────────
    await websocket.accept()
    room_key = doc_id

    async with _rooms_lock:
        _rooms[room_key].add(websocket)

    logger.info(
        "WS collab: user %s joined doc %s (%s) — room size %d",
        user.user_id,
        doc_id,
        "rw" if writable else "ro",
        len(_rooms[room_key]),
    )

    # Send persisted Yjs state so the joining client can catch up
    if persisted_state:
        try:
            await websocket.send_bytes(persisted_state)
        except Exception:
            pass

    # ── Message relay loop ───────────────────────────────────────────────────
    last_update: Optional[bytes] = None
    try:
        while True:
            data = await websocket.receive_bytes()

            # Track the latest full update for persistence
            last_update = data

            # Viewers can still receive but we drop their updates
            if not writable:
                continue

            # Broadcast to every other connection in the room
            async with _rooms_lock:
                peers = set(_rooms[room_key]) - {websocket}

            dead: list[WebSocket] = []
            for peer in peers:
                try:
                    await peer.send_bytes(data)
                except Exception:
                    dead.append(peer)

            # Clean up any dead sockets found during broadcast
            if dead:
                async with _rooms_lock:
                    for d in dead:
                        _rooms[room_key].discard(d)

    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("WS collab error for doc %s", doc_id)
    finally:
        async with _rooms_lock:
            _rooms[room_key].discard(websocket)
            room_empty = len(_rooms[room_key]) == 0
            if room_empty:
                del _rooms[room_key]

        # Persist the last known state when the room empties
        if room_empty and last_update:
            asyncio.create_task(_persist_state(doc_id, last_update))

        logger.info("WS collab: user %s left doc %s", user.user_id, doc_id)
