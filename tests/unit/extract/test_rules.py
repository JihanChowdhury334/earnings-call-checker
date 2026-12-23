"""The rules extractor, on sentences from real filings."""

from __future__ import annotations

import pytest

from spincheck.companies import get_company
from spincheck.extract import extract_with_rules
from spincheck.schema import Claim
from spincheck.transcript import parse_plain_transcript


def extract(text: str, fy: int = 2026, fq: int = 4) -> list[Claim]:
    t = parse_plain_transcript(
        f"Colette Kress -- Chief Financial Officer\n{text}",
        company=get_company("NVDA"),
        fiscal_year=fy,
        fiscal_quarter=fq,
        reference="test",
    )
    return extract_with_rules(t, get_company("NVDA")).claims


def brief(c: Claim) -> tuple[str, str, float | None, str]:
    """(segment or metric, period, number, comparison)"""
    p = c.period
    period = f"{p.fiscal_year}Q{p.fiscal_quarter}" if p.fiscal_quarter else f"{p.fiscal_year}"
    number = c.value.number if c.value else None
    return c.segment or c.metric.value, period, number, c.comparison.type.value


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Revenue for the fourth quarter was a record $68.1 billion, up 73% from a year ago.",
            {
                ("revenue", "2026Q4", 68.1, "none"),
                ("revenue", "2026Q4", 73.0, "yoy"),
                ("revenue", "2026Q4", None, "vs_record"),
            },
        ),
        (  # the comparison can come first
            "Sequentially, compute revenue declined 1%, driven by a $4.0 billion reduction.",
            {("data_center_compute", "2026Q4", -1.0, "qoq")},
        ),
        (  # earlier periods are claims too
            "Inventory was $21.4 billion, up from $19.8 billion sequentially, and total "
            "supply-related commitments were $95.2 billion.",
            {("other", "2026Q4", 21.4, "none"), ("other", "2026Q3", 19.8, "none")},
        ),
        (  # "respectively" across periods
            "Interest income for the fourth quarter and fiscal year was $511 million and "
            "$1.8 billion, respectively.",
            {("other", "2026Q4", 511.0, "none"), ("other", "2026", 1.8, "none")},
        ),
        (  # "it" with the period at the end
            "Networking revenue was up 28% sequentially in the fourth quarter; it was up 133% "
            "in the fiscal year.",
            {
                ("data_center_networking", "2026Q4", 28.0, "qoq"),
                ("data_center_networking", "2026", 133.0, "yoy"),
            },
        ),
    ],
)
def test_reads(text: str, expected: set[tuple[str, str, float | None, str]]) -> None:
    assert {brief(c) for c in extract(text)} == expected


def test_paragraph_topic_carries_to_fiscal_year_revenue() -> None:
    claims = extract("Gaming revenue was up 56% from a year ago. Fiscal year revenue was up 15%.")
    assert ("gaming", "2026", 15.0, "yoy") in {brief(c) for c in claims}


def test_respectively_pairs_numbers_with_bases() -> None:
    claims = extract(
        "GAAP and non-GAAP gross margins are expected to be 74.8% and 75.0%, respectively, "
        "plus or minus 50 basis points."
    )
    assert [(c.basis.value, c.value and c.value.number) for c in claims] == [
        ("gaap", 74.8),
        ("non_gaap", 75.0),
    ]
    assert all(c.period.fiscal_year == 2027 and c.period.fiscal_quarter == 1 for c in claims)


@pytest.mark.parametrize(
    "text",
    [
        "Blackwell revenue was $11.0 billion.",  # a product, not the company total
        "Non-GAAP gross margin would have been 71.3%.",
        "For the full year, gross margins are expected to be in the mid-70% range.",
        "Our platforms address four large markets.",
    ],
)
def test_skips(text: str) -> None:
    assert extract(text) == []
