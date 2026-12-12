"""Shared test helpers: load real SEC data saved in tests/fixtures."""

from __future__ import annotations

import gzip
import json
from functools import cache
from pathlib import Path
from typing import Any

from spincheck.calendar import FiscalCalendar
from spincheck.companies import get_company
from spincheck.financials import XbrlFinancials
from spincheck.resolve import CallContext
from spincheck.schema import FiscalPeriod
from spincheck.sources.edgar.submissions import Filing, parse_submissions, periodic_reports
from spincheck.sources.press_release import EarningsDocument, parse_earnings_document
from spincheck.sources.xbrl import CompanyFacts

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def read_fixture(rel: str) -> bytes:
    data = (FIXTURES / rel).read_bytes()
    return gzip.decompress(data) if rel.endswith(".gz") else data


def json_fixture(rel: str) -> Any:
    return json.loads(read_fixture(rel))


@cache
def filings(ticker: str) -> list[Filing]:
    return parse_submissions(json_fixture(f"edgar/submissions_{ticker}.json"))


@cache
def calendar(ticker: str) -> FiscalCalendar:
    return FiscalCalendar.from_filings(get_company(ticker), periodic_reports(filings(ticker)))


@cache
def companyfacts(ticker: str) -> CompanyFacts:
    return CompanyFacts.from_json(json_fixture(f"edgar/companyfacts_{ticker}.json.gz"))


@cache
def release_manifest() -> list[dict[str, Any]]:
    data: list[dict[str, Any]] = json_fixture("releases/manifest.json")
    return data


def release(ticker: str, fy: int, fq: int, doc_type: str = "EX-99.1") -> EarningsDocument:
    return _release(ticker, fy, fq, doc_type)


@cache
def _release(ticker: str, fy: int, fq: int, doc_type: str) -> EarningsDocument:
    entry = next(
        m
        for m in release_manifest()
        if (m["ticker"], m["fiscal_year"], m["fiscal_quarter"], m["doc_type"])
        == (ticker, fy, fq, doc_type)
    )
    filing = next(f for f in filings(ticker) if f.accession == entry["accession"])
    html = read_fixture(f"releases/{entry['fixture']}").decode("utf-8")
    return parse_earnings_document(
        html,
        company=get_company(ticker),
        calendar=calendar(ticker),
        filing=filing,
        filename=entry["filename"],
        doc_type=doc_type,
    )


@cache
def call_context(ticker: str, fy: int, fq: int) -> CallContext:
    """What the resolver sees for one call, built from saved fixtures (no network)."""
    docs = [
        release(m["ticker"], m["fiscal_year"], m["fiscal_quarter"], m["doc_type"])
        for m in release_manifest()
        if m["ticker"] == ticker
    ]
    period = FiscalPeriod(fiscal_year=fy, fiscal_quarter=fq)
    ctx = CallContext.from_documents(get_company(ticker), calendar(ticker), period, docs, None)
    ctx.xbrl = XbrlFinancials(companyfacts(ticker), calendar(ticker), as_of=ctx.call_date)
    return ctx
