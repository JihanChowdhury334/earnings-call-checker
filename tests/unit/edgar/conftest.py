from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from spincheck.sources.edgar import EdgarClient

UA = "SpinCheck test test@example.com"
START = datetime(2026, 1, 1, tzinfo=UTC)


class FakeClock:
    """Time only moves when someone sleeps. Records every sleep."""

    def __init__(self) -> None:
        self.t = 1000.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.t += seconds

    def now(self) -> datetime:
        return START + timedelta(seconds=self.t)


class FakeSec:
    """A stand-in for SEC servers. Responses are queued per URL; requests are recorded."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.responses: dict[str, list[httpx.Response]] = {}
        self.default: httpx.Response | None = None

    def queue(self, url: str, *responses: httpx.Response) -> None:
        self.responses.setdefault(url, []).extend(responses)

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        queued = self.responses.get(str(request.url))
        if queued:
            return queued.pop(0) if len(queued) > 1 else queued[0]
        if self.default is not None:
            return self.default
        return httpx.Response(404)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def sec() -> FakeSec:
    return FakeSec()


@pytest.fixture
def make_client(tmp_path: Path, clock: FakeClock, sec: FakeSec) -> Callable[..., EdgarClient]:
    def _make(**kwargs: object) -> EdgarClient:
        params: dict[str, object] = {
            "transport": httpx.MockTransport(sec.handler),
            "clock": clock,
            "now": clock.now,
        }
        params.update(kwargs)
        return EdgarClient(UA, tmp_path / "cache", 5.0, **params)  # type: ignore[arg-type]

    return _make
