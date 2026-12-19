"""Disk cache for API responses, keyed by (source, query), with a 7-day expiry."""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

import diskcache

import config

log = logging.getLogger(__name__)
T = TypeVar("T")

_cache: diskcache.Cache | None = None


def get_cache() -> diskcache.Cache:
    """Return the process-wide cache, creating it on first use."""
    global _cache
    if _cache is None:
        _cache = diskcache.Cache(str(config.CACHE_DIR))
    return _cache


def make_key(source: str, query: Any) -> str:
    """Build a stable cache key from a source name and a JSON-serialisable query."""
    return f"{source}:{json.dumps(query, sort_keys=True, default=str)}"


async def cached(source: str, query: Any, fetch: Callable[[], Awaitable[T]]) -> T:
    """Return the cached value for (source, query), or await ``fetch`` and store its result.

    Errors are never cached, so a failing source is retried on the next call.
    """
    if not config.CACHE_ENABLED:
        return await fetch()
    key = make_key(source, query)
    cache = get_cache()
    hit = cache.get(key, default=None)
    if hit is not None:
        log.debug("cache hit %s", key)
        return hit
    value = await fetch()
    cache.set(key, value, expire=config.CACHE_TTL_SECONDS)
    return value
