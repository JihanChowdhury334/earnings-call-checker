from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from spincheck.sources.edgar.cache import CacheEntry, DiskCache

URL = "https://data.sec.gov/submissions/CIK0001045810.json"


def entry(url: str = URL, body: bytes = b'{"a": 1}') -> CacheEntry:
    return CacheEntry(
        url=url,
        fetched_at=datetime(2026, 1, 1, tzinfo=UTC),
        content_type="application/json",
        body=body,
    )


def test_miss_then_hit(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path)
    assert cache.get(URL) is None
    cache.put(entry())
    assert cache.get(URL) == entry()


def test_overwrite(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path)
    cache.put(entry(body=b"old"))
    cache.put(entry(body=b"new"))
    got = cache.get(URL)
    assert got is not None and got.body == b"new"


def test_different_urls_do_not_collide(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path)
    cache.put(entry(URL, b"one"))
    cache.put(entry(URL + "?x=1", b"two"))
    a, b = cache.get(URL), cache.get(URL + "?x=1")
    assert a is not None and b is not None
    assert (a.body, b.body) == (b"one", b"two")


def test_body_without_metadata_is_a_miss(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path)
    cache.put(entry())
    next(tmp_path.rglob("*.meta.json")).unlink()
    assert cache.get(URL) is None


def test_no_temp_files_left_behind(tmp_path: Path) -> None:
    DiskCache(tmp_path).put(entry())
    assert not list(tmp_path.rglob(".tmp-*"))
