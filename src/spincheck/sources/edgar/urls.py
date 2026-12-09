"""Builders for SEC EDGAR URLs. Pure functions: no network."""

from __future__ import annotations

import re

COMPANY_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"

_ACCESSION = re.compile(r"^(\d{10})-?(\d{2})-?(\d{6})$")


def pad_cik(cik: int | str) -> str:
    """SEC's Central Index Key, zero-padded to 10 digits as the data APIs require."""
    digits = str(cik).strip()
    if not digits.isdigit() or len(digits) > 10 or int(digits) == 0:
        raise ValueError(f"invalid CIK: {cik!r}")
    return digits.zfill(10)


def normalize_accession(accession: str) -> str:
    """Return the dashed form, e.g. '0001045810-25-000228', from dashed or undashed input."""
    m = _ACCESSION.match(accession.strip())
    if not m:
        raise ValueError(f"invalid accession number: {accession!r}")
    return "-".join(m.groups())


def submissions_url(cik: int | str) -> str:
    """Company metadata plus its recent filing index (forms, dates, accession numbers)."""
    return f"https://data.sec.gov/submissions/CIK{pad_cik(cik)}.json"


def companyfacts_url(cik: int | str) -> str:
    """Every XBRL fact the company has reported, without dimensions (no segments)."""
    return f"https://data.sec.gov/api/xbrl/companyfacts/CIK{pad_cik(cik)}.json"


def companyconcept_url(cik: int | str, taxonomy: str, tag: str) -> str:
    """All reported values of one XBRL concept, e.g. ('us-gaap', 'Revenues')."""
    return f"https://data.sec.gov/api/xbrl/companyconcept/CIK{pad_cik(cik)}/{taxonomy}/{tag}.json"


def filing_folder_url(cik: int | str, accession: str) -> str:
    """The folder holding every document in one filing."""
    nodash = normalize_accession(accession).replace("-", "")
    return f"https://www.sec.gov/Archives/edgar/data/{int(pad_cik(cik))}/{nodash}/"


def filing_document_url(cik: int | str, accession: str, filename: str) -> str:
    """One document inside a filing, e.g. the press release exhibit."""
    if not filename or "/" in filename or filename.startswith("."):
        raise ValueError(f"invalid filing document name: {filename!r}")
    return filing_folder_url(cik, accession) + filename
