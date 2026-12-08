"""In-memory TTL cache for extracted product review results."""

import threading
import time
from copy import deepcopy
from typing import Any, Dict, Optional, Tuple


class ExtractionCache:
    """Thread-safe in-memory TTL cache keyed by normalized URL and max_reviews."""

    def __init__(self, ttl_seconds: int = 1800, max_entries: int = 256):
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self._store: Dict[Tuple[str, int], Tuple[float, Dict[str, Any]]] = {}
        self._lock = threading.Lock()

    def get(self, normalized_url: str, max_reviews: int) -> Optional[Dict[str, Any]]:
        if self.ttl_seconds <= 0:
            return None
        key = (normalized_url, max_reviews)
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if not entry:
                return None
            expires_at, payload = entry
            if now >= expires_at:
                del self._store[key]
                return None
            return deepcopy(payload)

    def set(self, normalized_url: str, max_reviews: int, payload: Dict[str, Any]) -> None:
        if self.ttl_seconds <= 0:
            return
        key = (normalized_url, max_reviews)
        expires_at = time.monotonic() + self.ttl_seconds
        with self._lock:
            if len(self._store) >= self.max_entries and key not in self._store:
                # Evict oldest entry
                oldest_key = min(self._store.items(), key=lambda item: item[1][0])[0]
                del self._store[oldest_key]
            self._store[key] = (expires_at, deepcopy(payload))

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


extraction_cache = ExtractionCache()
