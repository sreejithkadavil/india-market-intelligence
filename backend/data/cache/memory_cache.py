"""In-memory TTL cache with thread safety."""
import threading
import time
from typing import Any, Optional


class MemoryCache:
    """Thread-safe in-memory cache with TTL expiration."""

    def __init__(self):
        self._store: dict = {}
        self._expiry: dict = {}
        self._lock = threading.Lock()

    def set(self, key: str, value: Any, ttl: int = 300):
        """Set a cache entry with TTL in seconds."""
        with self._lock:
            self._store[key] = value
            self._expiry[key] = time.time() + ttl

    def get(self, key: str) -> Optional[Any]:
        """Get a cache entry, returning None if expired or missing."""
        with self._lock:
            if key not in self._store:
                return None
            if time.time() > self._expiry.get(key, 0):
                del self._store[key]
                del self._expiry[key]
                return None
            return self._store[key]

    def invalidate(self, key: str):
        """Remove a specific cache entry."""
        with self._lock:
            self._store.pop(key, None)
            self._expiry.pop(key, None)

    def clear(self):
        """Clear entire cache."""
        with self._lock:
            self._store.clear()
            self._expiry.clear()

    def size(self) -> int:
        """Get number of cached entries."""
        return len(self._store)


# Global cache instance
cache = MemoryCache()
