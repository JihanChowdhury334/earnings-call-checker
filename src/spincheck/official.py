"""One place to get a company's official data: filings, calendar, XBRL, releases, guidance."""

from __future__ import annotations

from datetime import date
from functools import cached_property

from spincheck.calendar import FiscalCalendar
from spincheck.companies import Company, get_company
from spincheck.financials import XbrlFinancials
from spincheck.guidance import GuidanceHistory
from spincheck.schema import FiscalPeriod
from spincheck.sources.edgar.client import EdgarClient
from spincheck.sources.edgar.submissions import Filing, fetch_filings, periodic_reports
from spincheck.sources.press_release import (
    EarningsDocument,
    find_earnings_filing,
    load_earnings_document,
)
from spincheck.sources.xbrl import CompanyFacts


class OfficialData:
    def __init__(self, client: EdgarClient, ticker: str) -> None:
        self.client = client
        self.company: Company = get_company(ticker)
        self._docs: dict[tuple[int, int, str], EarningsDocument | None] = {}

    @cached_property
    def filings(self) -> list[Filing]:
        return fetch_filings(self.client, self.company.cik)

    @cached_property
    def calendar(self) -> FiscalCalendar:
        return FiscalCalendar.from_filings(self.company, periodic_reports(self.filings))

    @cached_property
    def companyfacts(self) -> CompanyFacts:
        return CompanyFacts.fetch(self.client, self.company.cik)

    def xbrl(self, as_of: date | None = None) -> XbrlFinancials:
        return XbrlFinancials(self.companyfacts, self.calendar, as_of=as_of)

    def earnings_filing(self, fy: int, fq: int) -> Filing | None:
        return find_earnings_filing(self.filings, self.calendar, fy, fq)

    def release(self, fy: int, fq: int, doc_type: str = "EX-99.1") -> EarningsDocument | None:
        key = (fy, fq, doc_type)
        if key not in self._docs:
            filing = self.earnings_filing(fy, fq)
            self._docs[key] = (
                None
                if filing is None
                else load_earnings_document(
                    self.client, self.company, self.calendar, filing, doc_type
                )
            )
        return self._docs[key]

    def recent_quarters(self, n: int) -> list[FiscalPeriod]:
        filed = [q for q in self.calendar.quarters if q.source == "filing"]
        return [
            FiscalPeriod(fiscal_year=q.fiscal_year, fiscal_quarter=q.fiscal_quarter)
            for q in filed[-n:]
        ]

    def releases(self, quarters: list[FiscalPeriod]) -> dict[FiscalPeriod, EarningsDocument]:
        out: dict[FiscalPeriod, EarningsDocument] = {}
        for p in quarters:
            assert p.fiscal_quarter is not None
            doc = self.release(p.fiscal_year, p.fiscal_quarter)
            if doc is not None:
                out[p] = doc
        return out

    def guidance_history(
        self, n_quarters: int = 9
    ) -> tuple[GuidanceHistory, dict[FiscalPeriod, EarningsDocument]]:
        docs = self.releases(self.recent_quarters(n_quarters))
        return GuidanceHistory.from_documents(docs), docs
