"""The only code in SpinCheck allowed to talk to SEC servers.

Every request goes through four layers, in this order:
1. Host check: only SEC hosts may be contacted.
2. Cache: if a fresh enough copy is on disk, the network is never touched.
3. Rate limiter: request starts are spaced out to stay under SEC's limit.
4. Retries: temporary failures (429, 5xx, dropped connections) are retried with backoff.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import TracebackType
from typing import Any, Self
from urllib.parse import urlsplit

import httpx

from spincheck.config import Settings, validate_user_agent
from spincheck.sources.edgar.cache import CacheEntry, DiskCache
from spincheck.sources.edgar.ratelimit import Clock, RateLimiter, SystemClock

ALLOWED_HOSTS = frozenset({"www.sec.gov", "data.sec.gov", "efts.sec.gov"})
RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})
DEFAULT_TTL = timedelta(hours=24)
MAX_BACKOFF_S = 60.0


class EdgarError(Exception):
    """Base class for EDGAR client errors."""


class EdgarNotFoundError(EdgarError):
    pass


class EdgarAccessDeniedError(EdgarError):
    pass


class OfflineCacheMissError(EdgarError):
    pass


def is_immutable(url: str) -> bool:
    """Filed documents never change once accepted; API summaries are updated over time."""
    return urlsplit(url).path.startswith("/Archives/edgar/data/")


class EdgarClient:
    def __init__(
        self,
        user_agent: str,
        cache_dir: Path,
        max_requests_per_second: float = 5.0,
        *,
        offline: bool = False,
        ttl: timedelta = DEFAULT_TTL,
        max_attempts: int = 4,
        transport: httpx.BaseTransport | None = None,
        clock: Clock | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        if max_requests_per_second > 10:
            raise ValueError("SEC allows at most 10 requests per second")
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        self.user_agent = validate_user_agent(user_agent)
        self.cache = DiskCache(cache_dir)
        self.offline = offline
        self.ttl = ttl
        self.max_attempts = max_attempts
        self._clock = clock or SystemClock()
        self._now = now or (lambda: datetime.now(UTC))
        self._limiter = RateLimiter(max_requests_per_second, self._clock)
        self._http = httpx.Client(
            headers={"User-Agent": self.user_agent, "Accept-Encoding": "gzip, deflate"},
            timeout=httpx.Timeout(30.0),
            transport=transport,
            follow_redirects=False,
        )
        self.network_requests = 0
        self.cache_hits = 0

    @classmethod
    def from_settings(cls, settings: Settings, **kwargs: Any) -> Self:
        return cls(
            settings.sec_user_agent,
            settings.spincheck_cache_dir / "edgar",
            settings.sec_max_requests_per_second,
            **kwargs,
        )

    def get_bytes(self, url: str) -> bytes:
        return self.fetch(url).body

    def get_text(self, url: str) -> str:
        return self.fetch(url).body.decode("utf-8", errors="replace")

    def get_json(self, url: str) -> Any:
        return json.loads(self.fetch(url).body)

    def fetch(self, url: str) -> CacheEntry:
        """Return the response for `url`, from cache when fresh, otherwise from SEC."""
        self._check_host(url)
        cached = self.cache.get(url)
        if cached is not None and (self.offline or self._is_fresh(cached)):
            self.cache_hits += 1
            return cached
        if self.offline:
            raise OfflineCacheMissError(f"offline mode and not cached: {url}")
        entry = self._download(url)
        self.cache.put(entry)
        return entry

    def _is_fresh(self, entry: CacheEntry) -> bool:
        return is_immutable(entry.url) or self._now() - entry.fetched_at < self.ttl

    @staticmethod
    def _check_host(url: str) -> None:
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.hostname not in ALLOWED_HOSTS:
            raise ValueError(f"EdgarClient only fetches https SEC URLs, got: {url}")

    def _download(self, url: str) -> CacheEntry:
        for attempt in range(1, self.max_attempts + 1):
            last_attempt = attempt == self.max_attempts
            self._limiter.acquire()
            self.network_requests += 1
            try:
                response = self._http.get(url)
            except httpx.TransportError as exc:
                if last_attempt:
                    raise EdgarError(f"network error after {attempt} attempts: {url}") from exc
                self._clock.sleep(self._backoff(attempt, None))
                continue

            if response.status_code == 200:
                return CacheEntry(
                    url=url,
                    fetched_at=self._now(),
                    content_type=response.headers.get("content-type"),
                    body=response.content,
                )
            if response.status_code == 404:
                raise EdgarNotFoundError(f"not found: {url}")
            if response.status_code == 403:
                raise EdgarAccessDeniedError(
                    f"SEC refused the request (403) for {url}. SEC returns this when the "
                    "User-Agent is missing or generic, or after too many requests. Check "
                    "SEC_USER_AGENT and wait before retrying."
                )
            if response.status_code in RETRYABLE_STATUS and not last_attempt:
                retry_after = response.headers.get("retry-after")
                self._clock.sleep(self._backoff(attempt, retry_after))
                continue
            raise EdgarError(f"HTTP {response.status_code} after {attempt} attempts: {url}")
        raise AssertionError("unreachable")  # pragma: no cover

    @staticmethod
    def _backoff(attempt: int, retry_after: str | None) -> float:
        """Exponential backoff: 1s, 2s, 4s, ... capped. Honors a numeric Retry-After."""
        if retry_after is not None and retry_after.strip().isdigit():
            return min(float(retry_after), MAX_BACKOFF_S)
        return float(min(2 ** (attempt - 1), MAX_BACKOFF_S))

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()
