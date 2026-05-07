"""Shared keyset pagination helpers.

Keyset pagination avoids the O(offset) scan that standard LIMIT/OFFSET does
by encoding the last-seen sort keys into an opaque cursor and continuing
from the next row. Each cursor round-trip is O(log n) via the index.

Usage::

    from api.pagination import decode_cursor, encode_cursor

    cursor = decode_cursor(request_cursor_str)
    query = (
        db.query(Document)
        .filter(Document.user_id == user.user_id)
        .order_by(Document.created_at.desc(), Document.document_id.desc())
    )
    if cursor:
        created_at, doc_id = cursor
        query = query.filter(
            tuple_(Document.created_at, Document.document_id) < (created_at, doc_id)
        )
    rows = query.limit(limit + 1).all()
    next_cursor = encode_cursor(rows[limit].created_at, rows[limit].document_id) if len(rows) > limit else None
"""

from __future__ import annotations

import base64
import logging
from datetime import datetime
from uuid import UUID

logger = logging.getLogger(__name__)

_CURSOR_SEPARATOR = "|"


def encode_cursor(created_at: datetime, row_id: UUID | str) -> str:
    """Encode a (timestamp, id) pair into an opaque base64url token.

    Clients treat the return value as opaque — the format can change
    without a client-side release as long as :func:`decode_cursor` still
    accepts the old shape for the duration of a compat window.
    """
    iso = created_at.isoformat()
    raw = f"{iso}{_CURSOR_SEPARATOR}{row_id}".encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_cursor(cursor: str | None) -> tuple[datetime, UUID] | None:
    """Decode a cursor back into (created_at, row_id).

    Returns ``None`` for an empty / missing cursor. Returns ``None`` and
    logs at debug level for malformed cursors — routes treat that as "start
    from the beginning" rather than raising, because opaque cursors from
    older clients should not break the UX.
    """
    if not cursor:
        return None

    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        iso, raw_id = raw.split(_CURSOR_SEPARATOR, 1)
        return datetime.fromisoformat(iso), UUID(raw_id)
    except (ValueError, TypeError) as exc:
        logger.debug("Ignoring malformed pagination cursor %r: %s", cursor, exc)
        return None
