from __future__ import annotations

import pytest

from spincheck.sources.edgar.urls import (
    companyconcept_url,
    companyfacts_url,
    filing_document_url,
    filing_folder_url,
    normalize_accession,
    pad_cik,
    submissions_url,
)

NVDA = 1045810


def test_pad_cik() -> None:
    assert pad_cik(NVDA) == "0001045810"
    assert pad_cik("0001045810") == "0001045810"


@pytest.mark.parametrize("bad", ["", "abc", "0", "12345678901", "-5"])
def test_pad_cik_rejects_bad_input(bad: str) -> None:
    with pytest.raises(ValueError):
        pad_cik(bad)


def test_api_urls() -> None:
    assert submissions_url(NVDA) == "https://data.sec.gov/submissions/CIK0001045810.json"
    assert companyfacts_url(NVDA) == "https://data.sec.gov/api/xbrl/companyfacts/CIK0001045810.json"
    assert companyconcept_url(NVDA, "us-gaap", "Revenues").endswith(
        "/CIK0001045810/us-gaap/Revenues.json"
    )


def test_accession_forms_are_equivalent() -> None:
    assert normalize_accession("000104581025000228") == "0001045810-25-000228"
    assert normalize_accession("0001045810-25-000228") == "0001045810-25-000228"
    with pytest.raises(ValueError):
        normalize_accession("1045810-25-228")


def test_filing_urls_use_unpadded_cik_and_undashed_accession() -> None:
    assert (
        filing_folder_url(NVDA, "0001045810-25-000228")
        == "https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/"
    )
    assert filing_document_url(NVDA, "0001045810-25-000228", "ex991.htm").endswith(
        "/000104581025000228/ex991.htm"
    )


@pytest.mark.parametrize("bad", ["", "../secret", "a/b.htm", ".hidden"])
def test_filing_document_rejects_path_tricks(bad: str) -> None:
    with pytest.raises(ValueError):
        filing_document_url(NVDA, "0001045810-25-000228", bad)
