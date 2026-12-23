"""Press release and CFO commentary parsing on real NVIDIA filings (tests/fixtures/releases)."""

from __future__ import annotations

from datetime import date

import pytest

from spincheck.financials import XbrlFinancials
from spincheck.schema import (
    Basis,
    ComparisonType,
    FiscalPeriod,
    Metric,
    PeriodSpan,
    SourceType,
    TableLocator,
    TextLocator,
    Unit,
    ValueKind,
)
from spincheck.sources.edgar.filing_index import find_exhibit, parse_filing_index
from spincheck.sources.press_release import ReleaseFact, find_earnings_filing, parse_outlook
from tests.helpers import calendar, companyfacts, filings, read_fixture, release, release_manifest

Q3_FY26 = FiscalPeriod(fiscal_year=2026, fiscal_quarter=3)


def one(items: list[ReleaseFact]) -> ReleaseFact:
    assert len(items) >= 1, "expected a match"
    return items[0]


class TestFindingTheRelease:
    def test_finds_q3_fy26_earnings_8k(self) -> None:
        f = find_earnings_filing(filings("NVDA"), calendar("NVDA"), 2026, 3)
        assert f is not None
        assert (f.accession, f.filed) == ("0001045810-25-000228", date(2025, 11, 19))

    def test_filing_index_lists_exhibits(self) -> None:
        docs = parse_filing_index(read_fixture("releases/NVDA_FY2026Q3_index.htm").decode())
        pr, cfo = find_exhibit(docs, "EX-99.1"), find_exhibit(docs, "EX-99.2")
        assert pr is not None and pr.filename == "q3fy26pr.htm"
        assert cfo is not None and cfo.filename == "q3fy26cfocommentary.htm"
        assert find_exhibit(docs, "EX-99.9") is None


class TestQ3Fy26PressRelease:
    def test_headline_gaap_numbers(self) -> None:
        d = release("NVDA", 2026, 3)
        rev = one(d.find(Metric.REVENUE, Q3_FY26))
        gm = one(d.find(Metric.GROSS_MARGIN, Q3_FY26, basis=Basis.GAAP))
        eps = one(d.find(Metric.EPS_DILUTED, Q3_FY26, basis=Basis.GAAP))
        assert rev.value == 57_006e6
        assert gm.value == 73.4 and gm.unit is Unit.PERCENT
        assert eps.value == 1.30 and eps.unit is Unit.USD_PER_SHARE

    def test_non_gaap_differs_from_gaap(self) -> None:
        d = release("NVDA", 2026, 3)
        gaap = one(d.find(Metric.OPERATING_EXPENSES, Q3_FY26, basis=Basis.GAAP))
        non = one(d.find(Metric.OPERATING_EXPENSES, Q3_FY26, basis=Basis.NON_GAAP))
        assert (gaap.value, non.value) == (5_839e6, 4_215e6)

    def test_company_stated_changes(self) -> None:
        d = release("NVDA", 2026, 3)
        yoy = one(
            d.find(
                Metric.REVENUE, Q3_FY26, kind=ValueKind.CHANGE_PCT, comparison=ComparisonType.YOY
            )
        )
        gm_yoy = one(
            d.find(
                Metric.GROSS_MARGIN,
                Q3_FY26,
                basis=Basis.GAAP,
                kind=ValueKind.CHANGE_PP,
                comparison=ComparisonType.YOY,
            )
        )
        assert yoy.value == 62.0
        assert gm_yoy.value == -1.2 and gm_yoy.unit is Unit.PERCENTAGE_POINTS

    def test_income_statement_columns_map_to_fiscal_periods(self) -> None:
        d = release("NVDA", 2026, 3)
        ytd = FiscalPeriod(fiscal_year=2026, fiscal_quarter=3, span=PeriodSpan.YTD)
        nine_months = one(d.find(Metric.REVENUE, ytd))
        assert nine_months.value == 147_811e6
        assert "Nine Months Ended" in nine_months.column_label

    def test_free_cash_flow_is_non_gaap(self) -> None:
        fcf = release("NVDA", 2026, 3).find(Metric.FREE_CASH_FLOW, Q3_FY26)
        assert fcf, "free cash flow row should be parsed from the reconciliation table"
        assert all(f.basis is Basis.NON_GAAP for f in fcf)

    def test_citation_points_at_table_row_and_column(self) -> None:
        d = release("NVDA", 2026, 3)
        rev = d.find(Metric.REVENUE, Q3_FY26)[0]
        c = d.fact_citation(rev)
        assert c.source_type is SourceType.PRESS_RELEASE
        assert c.accession_number == "0001045810-25-000228"
        assert c.document_url.endswith("/000104581025000228/q3fy26pr.htm")
        assert isinstance(c.locator, TableLocator)
        assert (c.locator.row_label, c.locator.column_label) == ("Revenue", "Q3 FY26")

    def test_every_fact_has_a_known_unit_and_label(self) -> None:
        d = release("NVDA", 2026, 3)
        assert len(d.facts) > 100
        for f in d.facts:
            assert f.row_label and f.column_label and f.table_title
            assert f.precision > 0


class TestQ3Fy26CfoCommentary:
    @pytest.mark.parametrize(
        ("segment", "millions"),
        [
            ("data_center", 51_215),
            ("data_center_compute", 43_028),
            ("data_center_networking", 8_187),
            ("gaming", 4_265),
            ("professional_visualization", 760),
            ("automotive", 592),
            ("compute_and_networking", 50_908),
        ],
    )
    def test_segment_revenue(self, segment: str, millions: int) -> None:
        d = release("NVDA", 2026, 3, "EX-99.2")
        f = one(d.find(Metric.REVENUE, Q3_FY26, segment=segment))
        assert f.value == millions * 1e6

    def test_segment_change_and_source_type(self) -> None:
        d = release("NVDA", 2026, 3, "EX-99.2")
        f = d.find(
            Metric.REVENUE,
            Q3_FY26,
            segment="gaming",
            kind=ValueKind.CHANGE_PCT,
            comparison=ComparisonType.QOQ,
        )[0]
        assert f.value == -1.0
        assert d.fact_citation(f).source_type is SourceType.CFO_COMMENTARY


class TestCellLookup:
    def test_find_cell_value_and_citation(self) -> None:
        doc = release("NVDA", 2026, 3)
        table, v = doc.find_cell("Summary / Non-GAAP", "Operating expenses", "Q3 FY26")
        assert doc.cell_value(table, v) == 4_215e6
        loc = doc.cell_citation(table, v).locator
        assert loc.kind == "table" and loc.row_label == "Operating expenses"

    def test_percent_cells_are_not_scaled(self) -> None:
        doc = release("NVDA", 2026, 3)
        table, v = doc.find_cell("Summary / GAAP", "Gross margin", "Q3 FY26")
        assert doc.cell_value(table, v) == 73.4

    def test_missing_cell_raises(self) -> None:
        with pytest.raises(KeyError):
            release("NVDA", 2026, 3).find_cell("Summary / GAAP", "Vibes", "Q3 FY26")


class TestOutlook:
    def test_q3_fy26_outlook_for_q4(self) -> None:
        d = release("NVDA", 2026, 3)
        q4 = FiscalPeriod(fiscal_year=2026, fiscal_quarter=4)
        by_key = {(g.metric, g.basis): g for g in d.guidance}
        rev = by_key[(Metric.REVENUE, Basis.GAAP)]
        assert rev.target == q4
        assert (rev.low, rev.midpoint, rev.high) == pytest.approx((63.7e9, 65e9, 66.3e9))
        gm = by_key[(Metric.GROSS_MARGIN, Basis.NON_GAAP)]
        assert (gm.low, gm.midpoint, gm.high) == pytest.approx((74.5, 75.0, 75.5))
        opex = by_key[(Metric.OPERATING_EXPENSES, Basis.GAAP)]
        assert opex.approximate and opex.midpoint == 6.7e9

    def test_guidance_citation_offsets_point_at_sentence(self) -> None:
        d = release("NVDA", 2026, 3)
        for g in d.guidance:
            assert d.text[g.char_start : g.char_end] == g.sentence
            c = d.guidance_citation(g)
            assert isinstance(c.locator, TextLocator)

    @pytest.mark.parametrize(
        ("fy", "fq"),
        [
            (m["fiscal_year"], m["fiscal_quarter"])
            for m in release_manifest()
            if m["doc_type"] == "EX-99.1"
        ],
    )
    def test_every_release_has_revenue_and_margin_guidance(self, fy: int, fq: int) -> None:
        metrics = {(g.metric, g.basis) for g in release("NVDA", fy, fq).guidance}
        assert (Metric.REVENUE, Basis.GAAP) in metrics
        assert (Metric.GROSS_MARGIN, Basis.NON_GAAP) in metrics
        assert (Metric.OPERATING_EXPENSES, Basis.NON_GAAP) in metrics


class TestOutlookPhrasings:
    def parse(self, body: str) -> list[tuple[Metric, Basis, float, float, float]]:
        text = f"NVIDIA's outlook for the second quarter of fiscal 2027 is as follows:\n{body}"
        return [(g.metric, g.basis, g.low, g.midpoint, g.high) for g in parse_outlook(text)]

    def test_between_range_applies_to_both_bases(self) -> None:
        # F-005: "between 71.0% and 72.0%" is one range, not GAAP=71 and non-GAAP=72.
        got = self.parse(
            "•GAAP and non-GAAP gross margins are expected to be between 71.0% and 72.0%."
        )
        assert got == [
            (Metric.GROSS_MARGIN, Basis.GAAP, 71.0, 71.5, 72.0),
            (Metric.GROSS_MARGIN, Basis.NON_GAAP, 71.0, 71.5, 72.0),
        ]

    def test_respectively_with_trailing_amount(self) -> None:
        got = self.parse(
            "•GAAP and non-GAAP operating expenses are expected to be approximately $7.7 billion "
            "and $7.5 billion, respectively, inclusive of $1.9 billion of stock-based compensation."
        )
        assert [g[3] for g in got] == [7.7e9, 7.5e9]

    def test_basis_points_tolerance(self) -> None:
        got = self.parse(
            "•GAAP and non-GAAP gross margins are expected to be 74.8% and 75.0%, respectively, "
            "plus or minus 50 basis points."
        )
        assert got[0][2:] == pytest.approx((74.3, 74.8, 75.3))

    def test_percent_tolerance_on_a_rate_is_points(self) -> None:
        got = self.parse("•GAAP and non-GAAP tax rates are expected to be 17.0%, plus or minus 1%.")
        assert got[0][2:] == pytest.approx((16.0, 17.0, 18.0))

    def test_full_year_target(self) -> None:
        text = (
            "outlook for the second quarter of fiscal 2027 is as follows:\n"
            "•For the full year fiscal 2027, NVIDIA expects GAAP and non-GAAP tax rates to be "
            "between 16.0% and 18.0%, excluding any discrete items."
        )
        g = parse_outlook(text)[0]
        assert g.target == FiscalPeriod(fiscal_year=2027, span=PeriodSpan.ANNUAL)
        assert (g.low, g.high) == (16.0, 18.0)

    def test_full_year_in_a_later_sentence_does_not_change_target(self) -> None:
        got = parse_outlook(
            "outlook for the second quarter of fiscal 2026 is as follows:\n"
            "•GAAP and non-GAAP operating expenses are expected to be approximately $5.7 billion "
            "and $4.0 billion, respectively. Full year fiscal 2026 operating expense growth is "
            "expected to be in the mid-30% range."
        )
        assert {g.target.span for g in got} == {PeriodSpan.QUARTER}


# ---- the stage 4 "done" check: two independent official sources agree ---------------------

CROSS_METRICS = [
    Metric.REVENUE,
    Metric.GROSS_MARGIN,
    Metric.EPS_DILUTED,
    Metric.OPERATING_EXPENSES,
    Metric.OPERATING_INCOME,
    Metric.NET_INCOME,
]


@pytest.mark.parametrize(
    ("fy", "fq"),
    [
        (m["fiscal_year"], m["fiscal_quarter"])
        for m in release_manifest()
        if m["doc_type"] == "EX-99.1"
    ],
)
def test_press_release_matches_xbrl(fy: int, fq: int) -> None:
    d = release("NVDA", fy, fq)
    # As first filed: the press release predates later split adjustments (F-004).
    xbrl = XbrlFinancials(companyfacts("NVDA"), calendar("NVDA"), policy="original")
    period = FiscalPeriod(fiscal_year=fy, fiscal_quarter=fq)
    checked = 0
    for metric in CROSS_METRICS:
        pr = d.find(metric, period, basis=Basis.GAAP)
        official = xbrl.quarter(metric, fy, fq)
        if official is None:
            assert fq == 4 and metric is Metric.EPS_DILUTED  # only by design (D-023)
            continue
        assert pr, f"{metric} missing from press release"
        fact = pr[0]
        tolerance = fact.precision + 1e-9 * abs(fact.value)
        if metric is Metric.GROSS_MARGIN:
            tolerance = 0.05 + 1e-9  # margin from XBRL parts vs. the rounded printed margin
        assert abs(fact.value - official.value) <= tolerance, (metric, fact.raw, official.value)
        checked += 1
    assert checked >= 5
