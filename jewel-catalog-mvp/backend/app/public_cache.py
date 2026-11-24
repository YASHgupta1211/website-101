"""Bounded process-local caches for explicitly public, non-account content."""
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


def etag_matches(header: str | None, etag: str) -> bool:
    if not header:
        return False
    return any(tag.strip().removeprefix('W/') in ('*', etag) for tag in header.split(','))


plans_cache = PublicBytesCache(ttl=60, max_entries=1, max_bytes=64 * 1024)
icon_cache = PublicBytesCache(ttl=300)
