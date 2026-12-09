from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

import httpx
import pytest

from spincheck.sources.edgar import (
    EdgarAccessDeniedError,
    EdgarClient,
    EdgarError,
    EdgarNotFoundError,
    OfflineCacheMissError,
)
from tests.unit.edgar.conftest import UA, FakeClock, FakeSec

API = "https://data.sec.gov/submissions/CIK0001045810.json"
DOC = "https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/ex991.htm"

MakeClient = Callable[..., EdgarClient]


def ok(body: bytes = b'{"name": "NVIDIA CORP"}') -> httpx.Response:
    return httpx.Response(200, content=body, headers={"content-type": "application/json"})


def test_sends_user_agent(make_client: MakeClient, sec: FakeSec) -> None:
    sec.queue(API, ok())
    make_client().get_json(API)
    assert sec.requests[0].headers["User-Agent"] == UA


def test_second_fetch_makes_zero_network_calls(make_client: MakeClient, sec: FakeSec) -> None:
    sec.queue(API, ok())
    client = make_client()
    first = client.get_json(API)
    second = client.get_json(API)
    assert first == second == {"name": "NVIDIA CORP"}
    assert len(sec.requests) == 1
    assert (client.network_requests, client.cache_hits) == (1, 1)


def test_cache_survives_a_new_client(make_client: MakeClient, sec: FakeSec) -> None:
    sec.queue(API, ok())
    make_client().get_json(API)
    make_client().get_json(API)
    assert len(sec.requests) == 1


def test_api_responses_expire_after_ttl(
    make_client: MakeClient, sec: FakeSec, clock: FakeClock
) -> None:
    sec.queue(API, ok(b"1"), ok(b"2"))
    client = make_client(ttl=timedelta(hours=24))
    assert client.get_bytes(API) == b"1"
    clock.t += 23 * 3600
    assert client.get_bytes(API) == b"1"
    clock.t += 2 * 3600
    assert client.get_bytes(API) == b"2"
    assert len(sec.requests) == 2


def test_filed_documents_never_expire(
    make_client: MakeClient, sec: FakeSec, clock: FakeClock
) -> None:
    sec.queue(DOC, ok(b"<html>"))
    client = make_client(ttl=timedelta(hours=1))
    client.get_bytes(DOC)
    clock.t += 365 * 24 * 3600
    client.get_bytes(DOC)
    assert len(sec.requests) == 1


def test_offline_mode_serves_stale_cache_and_never_downloads(
    make_client: MakeClient, sec: FakeSec, clock: FakeClock
) -> None:
    sec.queue(API, ok())
    make_client().get_json(API)
    clock.t += 30 * 24 * 3600
    offline = make_client(offline=True)
    assert offline.get_json(API) == {"name": "NVIDIA CORP"}
    with pytest.raises(OfflineCacheMissError):
        offline.get_bytes(DOC)
    assert len(sec.requests) == 1


def test_requests_are_rate_limited(make_client: MakeClient, sec: FakeSec, clock: FakeClock) -> None:
    sec.default = ok()
    client = make_client()
    for i in range(5):
        client.get_bytes(f"{API}?n={i}")
    assert clock.sleeps == pytest.approx([0.2] * 4)


def test_retries_server_errors_with_backoff(
    make_client: MakeClient, sec: FakeSec, clock: FakeClock
) -> None:
    sec.queue(API, httpx.Response(503), httpx.Response(500), ok())
    client = make_client()
    assert client.get_json(API) == {"name": "NVIDIA CORP"}
    assert client.network_requests == 3
    backoffs = [s for s in clock.sleeps if s >= 1]
    assert backoffs == [1.0, 2.0]


def test_honors_retry_after(make_client: MakeClient, sec: FakeSec, clock: FakeClock) -> None:
    sec.queue(API, httpx.Response(429, headers={"retry-after": "7"}), ok())
    make_client().get_json(API)
    assert 7.0 in clock.sleeps


def test_gives_up_after_max_attempts(make_client: MakeClient, sec: FakeSec) -> None:
    sec.queue(API, httpx.Response(503))
    client = make_client(max_attempts=3)
    with pytest.raises(EdgarError, match="503 after 3 attempts"):
        client.get_bytes(API)
    assert len(sec.requests) == 3


def test_retries_network_errors(make_client: MakeClient, sec: FakeSec) -> None:
    calls = 0

    def flaky(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise httpx.ConnectError("reset", request=request)
        return ok()

    client = make_client(transport=httpx.MockTransport(flaky))
    assert client.get_json(API) == {"name": "NVIDIA CORP"}
    assert calls == 2


def test_403_is_not_retried_and_explains(make_client: MakeClient, sec: FakeSec) -> None:
    sec.queue(API, httpx.Response(403))
    with pytest.raises(EdgarAccessDeniedError, match="User-Agent"):
        make_client().get_bytes(API)
    assert len(sec.requests) == 1


def test_404_raises_and_is_not_cached(make_client: MakeClient, sec: FakeSec) -> None:
    client = make_client()
    with pytest.raises(EdgarNotFoundError):
        client.get_bytes(DOC)
    with pytest.raises(EdgarNotFoundError):
        client.get_bytes(DOC)
    assert len(sec.requests) == 2


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/x.json",
        "http://data.sec.gov/submissions/CIK0001045810.json",
        "https://sec.gov.evil.com/x",
    ],
)
def test_refuses_non_sec_urls(make_client: MakeClient, sec: FakeSec, url: str) -> None:
    with pytest.raises(ValueError, match="SEC URLs"):
        make_client().get_bytes(url)
    assert sec.requests == []


@pytest.mark.parametrize("ua", ["", "python-httpx/0.27", "test@example.com"])
def test_refuses_to_start_without_proper_user_agent(ua: str, tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        EdgarClient(ua, tmp_path)


def test_refuses_rate_above_sec_limit(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="10 requests"):
        EdgarClient(UA, tmp_path, max_requests_per_second=11)
