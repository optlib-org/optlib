"""Process-wide DNS cache for the orchestrator.

Some hosts list an unreachable first nameserver, so every lookup waits for the resolver timeout
(5 s per lookup on some cluster login nodes). Model API calls open a new connection each time and
source fetches resolve every redirect hop twice (the private-address check, then the connection),
so a single run paid that wait dozens of times. Answers are cached for a few minutes; failures are
not cached. The private-address check in ``discovery.fetch_public`` and the connection then see
the same cached answer.
"""
from __future__ import annotations

import socket
import threading
import time

TTL_SECONDS = 300
_system_getaddrinfo = socket.getaddrinfo
_cache: dict[tuple, tuple[float, list]] = {}
_lock = threading.Lock()


def cached_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    key = (host, port, int(family), int(type), int(proto), int(flags))
    now = time.monotonic()
    with _lock:
        hit = _cache.get(key)
    if hit is not None and now - hit[0] < TTL_SECONDS:
        return list(hit[1])
    result = _system_getaddrinfo(host, port, family, type, proto, flags)
    with _lock:
        _cache[key] = (now, list(result))
    return result


def install() -> None:
    """Route ``socket.getaddrinfo`` (used by requests and the source checks) through the cache."""
    socket.getaddrinfo = cached_getaddrinfo


def clear() -> None:
    with _lock:
        _cache.clear()
