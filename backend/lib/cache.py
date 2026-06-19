# lib/cache.py
"""
In-memory TTL cache for Groq API calls.
Keyed by MD5 hash of the call arguments.
Default TTL: 3600 seconds (1 hour).
Thread-safe for the single-process demo environment.
"""
import hashlib
import time
import inspect
import threading
from functools import wraps
from typing import Any, Callable

_cache: dict[str, dict] = {}
_lock = threading.Lock()

def make_cache_key(*args, **kwargs) -> str:
    """Creates a deterministic MD5 cache key from any arguments."""
    # We serialize the representation of arguments sorting kwargs items to ensure determinism
    serialized = f"args:{repr(args)}|kwargs:{repr(sorted(kwargs.items()))}"
    return hashlib.md5(serialized.encode("utf-8")).hexdigest()

def cached_response(ttl_seconds: int = 3600):
    """
    Decorator for async functions. Caches return value for ttl_seconds.
    Usage:
        @cached_response(ttl_seconds=3600)
        async def call_groq(prompt: str) -> dict:
            ...
    """
    def decorator(func: Callable):
        if not inspect.iscoroutinefunction(func):
            raise TypeError("cached_response decorator can only be applied to async functions.")
            
        @wraps(func)
        async def wrapper(*args, **kwargs):
            key = make_cache_key(*args, **kwargs)
            now = time.time()
            
            with _lock:
                entry = _cache.get(key)
                if entry:
                    # Check if the cache entry is still valid
                    if now - entry["timestamp"] < entry["ttl"]:
                        return entry["value"]
            
            # Execute the wrapped async function
            val = await func(*args, **kwargs)
            
            with _lock:
                _cache[key] = {
                    "value": val,
                    "timestamp": time.time(),
                    "ttl": ttl_seconds
                }
            return val
        return wrapper
    return decorator

def clear_cache() -> int:
    """Clears all cache entries. Returns the number of entries cleared."""
    with _lock:
        num = len(_cache)
        _cache.clear()
        return num

def get_cache_stats() -> dict:
    """
    Returns cache statistics for the /health endpoint:
    {
        "total_entries": int,
        "live_entries": int,
        "expired_entries": int
    }
    """
    now = time.time()
    total = 0
    live = 0
    expired = 0
    with _lock:
        total = len(_cache)
        for key, entry in _cache.items():
            if now - entry["timestamp"] < entry["ttl"]:
                live += 1
            else:
                expired += 1
    return {
        "total_entries": total,
        "live_entries": live,
        "expired_entries": expired
    }
