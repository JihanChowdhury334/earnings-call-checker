"""XBRL lookups and derivations against real (trimmed) companyfacts data."""

from __future__ import annotations

from datetime import date

import pytest

from spincheck.financials import XbrlFinancials
from spincheck.schema import Metric, Unit, XbrlLocator
from tests.helpers import calendar, companyfacts

REV = "us-gaap:Revenues"


def nvda(**kw: object) -> XbrlFinancials:
    return XbrlFinancials(companyfacts("NVDA"), calendar("NVDA"), **kw)  # type: ignore[arg-type]


class TestCompanyFacts:
    def test_lookup_ignores_misleading_fy_label(self) -> None:
        # F-002: this value is also tagged fy=2027 in a later filing. Dates decide.
        f = companyfacts("NVDA").lookup(REV, "USD", date(2025, 7, 28), date(2025, 10, 26))
        assert f is not None and f.value == 57_006_000_000

    def test_original_vs_latest_after_stock_split(self) -> None:
        cf = companyfacts("NVDA")
        args = (
            "us-gaap:EarningsPerShareDiluted",
            "USD/shares",
            date(2023, 5, 1),
            date(2023, 7, 30),
        )
        original = cf.lookup(*args, policy="original")
        latest = cf.lookup(*args, policy="latest")
        assert original is not None and original.value == 2.48
        assert latest is not None and latest.value == 0.25
        assert [f.value for f in cf.restatements(*args)] == [2.48, 0.25]

    def test_as_of_hides_later_filings(self) -> None:
        cf = companyfacts("NVDA")
        args = (
            "us-gaap:EarningsPerShareDiluted",
            "USD/shares",
            date(2023, 5, 1),
            date(2023, 7, 30),
        )
        before_split = cf.lookup(*args, as_of=date(2023, 9, 1), policy="latest")
        assert before_split is not None and before_split.value == 2.48
        assert cf.lookup(*args, as_of=date(2023, 8, 1)) is None

    def test_wrong_period_length_does_not_match(self) -> None:
        # The nine-month figure must never be returned for a quarter query.
        f = companyfacts("NVDA").lookup(REV, "USD", date(2025, 1, 27), date(2025, 10, 26))
        assert f is not None and f.value == 147_811_000_000
        assert (
            companyfacts("NVDA").lookup(REV, "USD", date(2025, 1, 28), date(2025, 10, 26)) is None
        )


# Quarterly values cross-checked against NVIDIA's own earnings press releases
# (summary tables, 8-K Exhibit 99.1). Revenue in $M, GAAP gross margin %, diluted EPS.
NVDA_QUARTERS = [
    (2025, 3, 35_082, 74.6, 0.78),
    (2026, 1, 44_062, 60.5, 0.76),
    (2026, 2, 46_743, 72.4, 1.08),
    (2026, 3, 57_006, 73.4, 1.30),
]


class TestNvidiaQuarters:
    @pytest.mark.parametrize(("fy", "fq", "rev_m", "gm", "eps"), NVDA_QUARTERS)
    def test_matches_press_release(
        self, fy: int, fq: int, rev_m: float, gm: float, eps: float
    ) -> None:
        fin = nvda()
        rev = fin.quarter(Metric.REVENUE, fy, fq)
        margin = fin.quarter(Metric.GROSS_MARGIN, fy, fq)
        eps_v = fin.quarter(Metric.EPS_DILUTED, fy, fq)
        assert rev is not None and rev.value == rev_m * 1e6
        assert margin is not None and round(margin.value, 1) == gm
        assert eps_v is not None and eps_v.value == eps

    def test_q4_revenue_is_derived_from_full_year(self) -> None:
        v = nvda().quarter(Metric.REVENUE, 2026, 4)
        assert v is not None
        assert v.derivation == "fy_minus_9m"
        full_year, nine_months = v.facts
        assert full_year.form == "10-K" and nine_months.form == "10-Q"
        assert v.value == full_year.value - nine_months.value == 68_127_000_000

    def test_q4_eps_is_not_derived(self) -> None:
        # EPS isn't additive (share counts change), so FY - 9M would be wrong.
        assert nvda().quarter(Metric.EPS_DILUTED, 2026, 4) is None

    def test_quarterly_cash_flow_from_ytd_difference(self) -> None:
        v = nvda().quarter(Metric.OPERATING_CASH_FLOW, 2026, 3)
        assert v is not None and v.derivation == "ytd_difference"
        assert v.value == 66_530_000_000 - 42_779_000_000

    def test_gross_margin_cites_both_inputs(self) -> None:
        v = nvda().quarter(Metric.GROSS_MARGIN, 2026, 3)
        assert v is not None and v.unit is Unit.PERCENT and v.derivation == "ratio"
        cites = v.citations(1045810)
        concepts = {c.locator.concept for c in cites if isinstance(c.locator, XbrlLocator)}
        assert concepts == {"us-gaap:GrossProfit", "us-gaap:Revenues"}
        assert all(c.document_url.endswith("-index.htm") for c in cites)

    def test_earliest_quarters_on_file_do_not_crash(self) -> None:
        # F-012: deriving needs Q1 of the same fiscal year, which may predate our filings.
        c = calendar("NVDA")
        for q in c.quarters:
            nvda().quarter(Metric.OPERATING_CASH_FLOW, q.fiscal_year, q.fiscal_quarter)
        assert nvda().quarter(Metric.REVENUE, 2010, 1) is None

    def test_unfiled_quarter_returns_none(self) -> None:
        assert nvda().quarter(Metric.REVENUE, 2027, 4) is None

    def test_as_of_call_date_uses_split_adjusted_year_ago_eps(self) -> None:
        # On the FY2025 Q2 call (Aug 2024), the year-ago EPS was quoted split-adjusted.
        fin = nvda(as_of=date(2024, 8, 28))
        v = fin.quarter(Metric.EPS_DILUTED, 2024, 2)
        assert v is not None and v.value == 0.25

    def test_metrics_not_in_xbrl_return_none(self) -> None:
        assert nvda().quarter(Metric.FREE_CASH_FLOW, 2026, 3) is None


@pytest.mark.parametrize("ticker", ["AAPL", "MSFT", "AMD"])
def test_other_companies_resolve_core_metrics(ticker: str) -> None:
    fin = XbrlFinancials(companyfacts(ticker), calendar(ticker))
    latest = [q for q in calendar(ticker).quarters if q.source == "filing"][-1]
    for m in (Metric.REVENUE, Metric.GROSS_MARGIN, Metric.NET_INCOME):
        assert fin.quarter(m, latest.fiscal_year, latest.fiscal_quarter) is not None
