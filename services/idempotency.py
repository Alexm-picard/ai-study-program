"""HTTP-level idempotency key service for POST endpoints.

Usage in a handler:
    from services.idempotency import get_idempotency_service

    svc = get_idempotency_service()
    cached = svc.get(key, user_id)
    if cached:
        return JSONResponse(status_code=cached["status_code"], content=cached["body"])

    # ... process ...

    svc.store(key, user_id, status_code=200, body=response_dict)
"""

import json
import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)

_TTL = 86400  # 24 hours


class IdempotencyService:
    def __init__(self, redis_client=None):
        self._redis = redis_client

    def _key(self, idempotency_key: str, user_id: str) -> str:
        return f"idem:http:{user_id}:{idempotency_key}"

    def get(self, idempotency_key: str, user_id: str) -> Optional[dict]:
        if not self._redis or not idempotency_key:
            return None
        try:
            raw = self._redis.get(self._key(idempotency_key, user_id))
            if raw:
                return json.loads(raw)
        except Exception as exc:
            logger.debug("Idempotency lookup failed (non-fatal): %s", exc)
        return None

    def store(self, idempotency_key: str, user_id: str, status_code: int, body: Any) -> None:
        if not self._redis or not idempotency_key:
            return
        try:
            payload = json.dumps({"status_code": status_code, "body": body})
            self._redis.setex(self._key(idempotency_key, user_id), _TTL, payload)
        except Exception as exc:
            logger.debug("Idempotency store failed (non-fatal): %s", exc)


def get_idempotency_service() -> IdempotencyService:
    try:
        import redis as _redis

        from api.config import settings

        if settings.upstash_redis_url:
            client = _redis.from_url(
                settings.upstash_redis_url, socket_timeout=1, decode_responses=True
            )
            return IdempotencyService(client)
    except Exception:
        pass
    return IdempotencyService(None)
