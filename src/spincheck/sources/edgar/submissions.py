"""Parse the EDGAR submissions API: a company's filing history."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from spincheck.sources.edgar.client import EdgarClient
from spincheck.sources.edgar.urls import filing_document_url, filing_folder_url, submissions_url


@dataclass(frozen=True)
class Filing:
    cik: int
    form: str
    accession: str
    filed: date
    report_date: date | None  # period end for 10-Q/10-K; event date for 8-K
    items: tuple[str, ...]  # 8-K item numbers, e.g. ("2.02", "9.01")
    primary_document: str

    @property
    def is_earnings_release(self) -> bool:
        """Item 2.02 = 'Results of Operations and Financial Condition'."""
        return self.form == "8-K" and "2.02" in self.items

    @property
    def folder_url(self) -> str:
        return filing_folder_url(self.cik, self.accession)

    @property
    def index_url(self) -> str:
        return self.folder_url + f"{self.accession}-index.htm"

    def document_url(self, filename: str) -> str:
        return filing_document_url(self.cik, self.accession, filename)


def _opt_date(s: str) -> date | None:
    return date.fromisoformat(s) if s else None


def parse_submissions(data: dict[str, Any]) -> list[Filing]:
    """Parse the 'recent' block of a submissions JSON (newest first, as SEC returns it)."""
    cik = int(data["cik"])
    r = data["filings"]["recent"]
    return [
        Filing(
            cik=cik,
            form=r["form"][i],
            accession=r["accessionNumber"][i],
            filed=date.fromisoformat(r["filingDate"][i]),
            report_date=_opt_date(r["reportDate"][i]),
            items=tuple(x for x in r["items"][i].split(",") if x),
            primary_document=r["primaryDocument"][i],
        )
        for i in range(len(r["form"]))
    ]


def fetch_filings(client: EdgarClient, cik: int) -> list[Filing]:
    return parse_submissions(client.get_json(submissions_url(cik)))


def periodic_reports(filings: list[Filing]) -> list[tuple[str, date]]:
    """(form, period end) for every original 10-Q and 10-K: input for the fiscal calendar."""
    return [
        (f.form, f.report_date)
        for f in filings
        if f.form in ("10-Q", "10-K") and f.report_date is not None
    ]
