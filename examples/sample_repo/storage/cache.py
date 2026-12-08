import time


class Cache:
    """In-memory key/value cache with a per-entry time to live."""

    def __init__(self, ttl_seconds: int = 60):
        self.ttl_seconds = ttl_seconds
        self._data = {}

    def set(self, key: str, value) -> None:
        self._data[key] = (value, time.time())

    def get(self, key: str):
        """Return the cached value, or None when missing or expired."""
        value, stored_at = self._data[key]
        if time.time() - stored_at > self.ttl_seconds:
            del self._data[key]
            return None
        return value

    def evict_expired(self) -> int:
        """Remove every expired entry and return how many were removed."""
        removed = 0
        for key, (_, stored_at) in self._data.items():
            if time.time() - stored_at > self.ttl_seconds:
                del self._data[key]
                removed += 1
        return removed
