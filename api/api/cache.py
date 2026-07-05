"""Redis-backed cache with TTL for hot API endpoints."""
from __future__ import annotations

import functools
import json
import logging
import os
from typing import Any, Callable

import redis.asyncio as aioredis

logger = logging.getLogger(__name__)
_redis: aioredis.Redis | None = None

DEFAULT_TTL = 10  # seconds


async def get_redis() -> aioredis.Redis:
    global _redis
    if _redis is None:
        _redis = await aioredis.from_url(
            f"redis://{os.getenv('REDIS_HOST', 'localhost')}:{os.getenv('REDIS_PORT', '6379')}",
            encoding="utf-8",
            decode_responses=True,
        )
    return _redis


async def cache_get(key: str) -> Any | None:
    r = await get_redis()
    try:
        value = await r.get(key)
        if value:
            return json.loads(value)
    except Exception as exc:
        logger.warning("Cache GET failed for %s: %s", key, exc)
    return None


async def cache_set(key: str, value: Any, ttl: int = DEFAULT_TTL):
    r = await get_redis()
    try:
        await r.setex(key, ttl, json.dumps(value, default=str))
    except Exception as exc:
        logger.warning("Cache SET failed for %s: %s", key, exc)
