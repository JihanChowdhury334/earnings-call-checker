"""SEC EDGAR access: one rate-limited, cached client and URL builders."""

from spincheck.sources.edgar.cache import CacheEntry, DiskCache
from spincheck.sources.edgar.client import (
    EdgarAccessDeniedError,
    EdgarClient,
    EdgarError,
    EdgarNotFoundError,
    OfflineCacheMissError,
)
from spincheck.sources.edgar.ratelimit import RateLimiter

__all__ = [
    "CacheEntry",
    "DiskCache",
    "EdgarAccessDeniedError",
    "EdgarClient",
    "EdgarError",
    "EdgarNotFoundError",
    "OfflineCacheMissError",
    "RateLimiter",
]
