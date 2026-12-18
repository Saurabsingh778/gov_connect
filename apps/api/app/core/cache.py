"""Fail-open Redis JSON cache helper for heavy geo-aggregation and summary endpoints."""

from __future__ import annotations

import json
from typing import Any

from app.core.config import settings

_redis_client: Any | None = None


def _get_redis() -> Any | None:
    global _redis_client
    if _redis_client is not None:
        return _redis_client
    try:
        import redis.asyncio as aioredis

        _redis_client = aioredis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=1.5,
            socket_timeout=1.5,
        )
        return _redis_client
    except Exception:
        return None


async def cache_get_json(key: str) -> Any | None:
    client = _get_redis()
    if client is None:
        return None
    try:
        raw = await client.get(key)
        return json.loads(raw) if raw else None
    except Exception:
        return None


async def cache_set_json(key: str, value: Any, ttl_seconds: int = 300) -> None:
    client = _get_redis()
    if client is None:
        return
    try:
        await client.setex(key, ttl_seconds, json.dumps(value, default=str))
    except Exception:
        return
