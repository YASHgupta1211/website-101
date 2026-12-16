"""Bounded process-local caches for explicitly public, non-account content."""
import base64
import json
import logging
import math
import os
import time
from functools import lru_cache
from collections import OrderedDict
from dataclasses import dataclass
from hashlib import sha256
from threading import Lock
from time import monotonic
from typing import Callable, Hashable


@dataclass(frozen=True)
class CachedBytes:
    body: bytes
    etag: str
    expires_at: float


class PublicBytesCache:
    def __init__(self, ttl: float, max_entries: int = 128, max_bytes: int = 8 * 1024 * 1024,
                 clock: Callable[[], float] = monotonic):
        self.ttl = ttl
        self.max_entries = max_entries
        self.max_bytes = max_bytes
        self.clock = clock
        self._items: OrderedDict[Hashable, CachedBytes] = OrderedDict()
        self._size = 0
        self._lock = Lock()

    def get_or_create(self, key: Hashable, factory: Callable[[], bytes]) -> CachedBytes:
        # Factories are small local renders only: never hold this lock for network I/O.
        with self._lock:
            now = self.clock()
            for old_key in list(self._items):
                if self._items[old_key].expires_at <= now:
                    self._size -= len(self._items.pop(old_key).body)
            item = self._items.get(key)
            if item is not None:
                self._items.move_to_end(key)
                return item
            body = factory()
            item = CachedBytes(body, '"' + sha256(body).hexdigest() + '"', self.clock() + self.ttl)
            if self.ttl > 0 and self.max_entries > 0 and len(body) <= self.max_bytes:
                while self._items and (len(self._items) >= self.max_entries or self._size + len(body) > self.max_bytes):
                    self._size -= len(self._items.popitem(last=False)[1].body)
                self._items[key] = item
                self._size += len(body)
            return item

    def clear(self):
        with self._lock:
            self._items.clear()
            self._size = 0

    def get(self, key):
        with self._lock:
            item = self._items.get(key)
            if item is None:
                return None
            if item.expires_at <= self.clock():
                self._size -= len(self._items.pop(key).body)
                return None
            self._items.move_to_end(key)
            return item


def etag_matches(header: str | None, etag: str) -> bool:
    if not header:
        return False
    return any(tag.strip().removeprefix('W/') in ('*', etag) for tag in header.split(','))


plans_cache = PublicBytesCache(ttl=60, max_entries=1, max_bytes=64 * 1024)
icon_cache = PublicBytesCache(ttl=300)
catalog_cache = PublicBytesCache(ttl=30, max_entries=256, max_bytes=16 * 1024 * 1024)
_catalog_revision = 0


def public_cached_bytes(key, factory, local_cache, *, origin=False):
    """Optional shared layer for explicitly public data, never account data."""
    def fallback():
        if not origin:
            return local_cache.get_or_create(key, factory)
        cached = local_cache.get(key)
        if cached is not None:
            return cached
        # Catalog factories read the authoritative DB/storage. Keep that I/O
        # outside the render-cache lock; concurrent misses may harmlessly race.
        body = factory()
        return local_cache.get_or_create(key, lambda: body)

    url = os.getenv('REDIS_CACHE_URL', '')
    if not url:
        return fallback()
    cache_key = 'jewel:public:v1:' + sha256(repr(key).encode()).hexdigest()
    client = None
    try:
        client = redis_cache_client(url)
        value = client.get(cache_key)
        if value and len(value) <= local_cache.max_bytes * 2 + 256:
            payload = json.loads(value)
            age = time.time() - payload['stored_at']
            body = base64.b64decode(payload['body'], validate=True)
            if 0 <= age < local_cache.ttl and len(body) <= local_cache.max_bytes:
                return CachedBytes(body, '"' + sha256(body).hexdigest() + '"', monotonic() + local_cache.ttl - age)
    except Exception as error:
        logging.getLogger(__name__).warning('Public cache bypassed (%s).', type(error).__name__)
    cached = fallback()
    remaining = cached.expires_at - monotonic()
    if client is not None and remaining > 0 and len(cached.body) <= local_cache.max_bytes:
        try:
            value = json.dumps({'stored_at': time.time() - (local_cache.ttl - remaining),
                                'body': base64.b64encode(cached.body).decode('ascii')})
            client.set(cache_key, value, ex=max(1, math.ceil(remaining)))
        except Exception as error:
            logging.getLogger(__name__).warning('Public cache write skipped (%s).', type(error).__name__)
    return cached


@lru_cache(maxsize=2)
def redis_cache_client(url):
    from redis import Redis
    from redis.backoff import NoBackoff
    from redis.retry import Retry
    return Redis.from_url(url, socket_connect_timeout=0.3, socket_timeout=0.3,
                          retry=Retry(NoBackoff(), 0), max_connections=10)


def cache_age(cached, ttl):
    # Do not extend freshness each time a downstream cache receives a hit.
    return str(max(0, int(ttl - (cached.expires_at - monotonic()))))


def catalog_cache_key(*parts):
    # Include the origin dataset to prevent reuse when switching local/cloud DBs.
    from pathlib import Path
    from app.main import DB_PATH
    revision = str(_catalog_revision)
    url = os.getenv('REDIS_CACHE_URL', '')
    if url:
        try:
            revision = redis_cache_client(url).get('jewel:public:catalog-revision') or b'0'
        except Exception as error:
            logging.getLogger(__name__).warning('Cache revision unavailable (%s).', type(error).__name__)
    return ('public-catalog-v1', os.getenv('DATA_BACKEND', 'sqlite'),
            os.getenv('SUPABASE_URL', ''), str(Path(DB_PATH).resolve()), revision, *parts)


def invalidate_catalog_cache():
    global _catalog_revision
    _catalog_revision += 1
    catalog_cache.clear()
    if os.getenv('REDIS_CACHE_URL'):
        try:
            redis_cache_client(os.environ['REDIS_CACHE_URL']).incr('jewel:public:catalog-revision')
        except Exception as error:
            logging.getLogger(__name__).warning('Cache invalidation deferred to expiry (%s).', type(error).__name__)


def public_catalog_response(request, key, factory, media_type, *, valid_until=None):
    from fastapi.responses import Response
    cached = public_cached_bytes(key, factory, catalog_cache, origin=True)
    # Reduce freshness to the source entry's remaining lifetime. An origin cache
    # hit must never restart the 30-second browser/CDN freshness window.
    remaining = max(0, min(30, math.floor(cached.expires_at - monotonic())))
    if valid_until is not None:
        left = valid_until - time.time()
        if left <= 0:
            from fastapi import HTTPException
            raise HTTPException(404, 'This shop is not published.')
        remaining = min(remaining, math.floor(left))
    headers = {'Cache-Control': f'public, max-age={remaining}, s-maxage={remaining}, must-revalidate',
               'ETag': cached.etag}
    if etag_matches(request.headers.get('if-none-match'), cached.etag):
        return Response(status_code=304, headers=headers)
    return Response(cached.body, media_type=media_type, headers=headers)
