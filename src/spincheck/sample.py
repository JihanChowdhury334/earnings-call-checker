"""Run everything offline on real NVIDIA filings that ship with the repository.

`--sample` fills an EDGAR cache from `tests/fixtures` and uses it in offline mode, so the
same code path runs with no network, no SEC User-Agent and no API key.
"""

from __future__ import annotations

import gzip
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from spincheck.companies import get_company
from spincheck.sources.edgar.cache import CacheEntry, DiskCache
from spincheck.sources.edgar.client import EdgarClient
from spincheck.sources.edgar.submissions import parse_submissions
from spincheck.sources.edgar.urls import companyfacts_url, submissions_url

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures"
DEFAULT_CACHE = Path("data/cache/sample")
TICKER = "NVDA"
# Every quarter with a CFO commentary on file. The rules extractor was tuned on DEV only.
DEV_CALLS = tuple(
    f"NVDA-FY{y}-Q{q}"
    for y, q in (
        (2024, 4), (2025, 1), (2025, 2), (2025, 3), (2025, 4), (2026, 1), (2026, 2), (2026, 3),
    )
)  # fmt: skip
HELD_OUT_CALLS = ("NVDA-FY2026-Q4", "NVDA-FY2027-Q1", "NVDA-FY2027-Q2", "NVDA-FY2027-Q3")


def _read(rel: str) -> bytes:
    data = (FIXTURES / rel).read_bytes()
    return gzip.decompress(data) if rel.endswith(".gz") else data


def _index_page(docs: list[dict[str, Any]]) -> bytes:
    rows = "".join(
        f"<tr><td>{i}</td><td></td><td><a>{d['filename']}</a></td><td>{d['doc_type']}</td></tr>"
        for i, d in enumerate(docs, 1)
    )
    return f'<table class="tableFile">{rows}</table>'.encode()


def sample_client(cache_dir: Path = DEFAULT_CACHE) -> EdgarClient:
    if not FIXTURES.exists():
        raise FileNotFoundError("--sample needs a clone of the repository (tests/fixtures)")
    cik = get_company(TICKER).cik
    cache = DiskCache(cache_dir / "edgar")
    now = datetime.now(UTC)

    def put(url: str, body: bytes) -> None:
        cache.put(CacheEntry(url, now, None, body))

    submissions = _read(f"edgar/submissions_{TICKER}.json")
    put(submissions_url(cik), submissions)
    put(companyfacts_url(cik), _read(f"edgar/companyfacts_{TICKER}.json.gz"))
    manifest = [m for m in json.loads(_read("releases/manifest.json")) if m["ticker"] == TICKER]
    for filing in parse_submissions(json.loads(submissions)):
        if not filing.is_earnings_release:
            continue
        docs = [m for m in manifest if m["accession"] == filing.accession]
        put(filing.index_url, _index_page(docs))
        for m in docs:
            put(filing.document_url(m["filename"]), _read(f"releases/{m['fixture']}"))
    return EdgarClient("SpinCheck sample@example.com", cache_dir / "edgar", offline=True)
