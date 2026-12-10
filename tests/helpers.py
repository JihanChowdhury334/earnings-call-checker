"""Shared test helpers: load real SEC data saved in tests/fixtures."""

from __future__ import annotations

import gzip
import json
from functools import cache
from pathlib import Path
from typing import Any

from spincheck.calendar import FiscalCalendar
from spincheck.companies import get_company
from spincheck.sources.edgar.submissions import Filing, parse_submissions, periodic_reports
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
