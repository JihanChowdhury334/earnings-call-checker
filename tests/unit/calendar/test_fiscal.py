"""Fiscal calendars built from real SEC filing dates (tests/fixtures/edgar)."""

from __future__ import annotations

import itertools
import json
from datetime import date
from functools import cache
from pathlib import Path

import pytest

from spincheck.calendar import FiscalCalendar, rule_year_end
from spincheck.companies import get_company
from spincheck.schema import FiscalPeriod, PeriodSpan
from spincheck.sources.edgar.submissions import parse_submissions, periodic_reports

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "edgar"
TICKERS = ["NVDA", "AAPL", "MSFT", "AMD"]


@cache
def cal(ticker: str) -> FiscalCalendar:
    data = json.loads((FIXTURES / f"submissions_{ticker}.json").read_text())
    return FiscalCalendar.from_filings(
        get_company(ticker), periodic_reports(parse_submissions(data))
    )


@pytest.mark.parametrize("ticker", TICKERS)
def test_config_rule_matches_every_filed_year_end(ticker: str) -> None:
    c = cal(ticker)
    year_ends = [q for q in c.quarters if q.fiscal_quarter == 4 and q.source == "filing"]
    assert len(year_ends) >= 5
    for q in year_ends:
        assert rule_year_end(c.company.fiscal_calendar, q.fiscal_year) == q.end


@pytest.mark.parametrize("ticker", TICKERS)
def test_quarters_are_contiguous_13_or_14_weeks(ticker: str) -> None:
    qs = [q for q in cal(ticker).quarters if q.source == "filing"]
    for a, b in itertools.pairwise(qs):
        if (b.fiscal_year * 4 + b.fiscal_quarter) - (a.fiscal_year * 4 + a.fiscal_quarter) == 1:
            assert (b.start - a.end).days == 1
    assert all(90 <= q.days <= 98 for q in qs)


class TestNvidia:
    def test_fy2026_q3_is_mostly_calendar_2025(self) -> None:
        q = cal("NVDA").quarter(2026, 3)
        assert (q.start, q.end, q.source) == (date(2025, 7, 28), date(2025, 10, 26), "filing")

    def test_fiscal_year_2026(self) -> None:
        y = cal("NVDA").year(2026)
        assert (y.start, y.end) == (date(2025, 1, 27), date(2026, 1, 25))

    def test_latest_10q_without_a_later_10k_is_labeled_correctly(self) -> None:
        q = cal("NVDA").quarter(2027, 3)
        assert (q.end, q.source) == (date(2026, 10, 25), "filing")

    def test_unfiled_quarter_is_projected_from_rule(self) -> None:
        q = cal("NVDA").quarter(2027, 4)
        assert q.source == "projected"
        assert (q.start, q.end) == (date(2026, 10, 26), date(2027, 1, 31))

    def test_projected_fy2027_q4_has_the_extra_week_nvidia_announced(self) -> None:
        # NVIDIA's FY2027 Q3 release: "outlook for the fourth quarter of fiscal 2027,
        # which includes an additional week". Our rule-based projection agrees.
        q = cal("NVDA").quarter(2027, 4)
        assert q.source == "projected" and q.days == 98

    def test_53_week_year_puts_extra_week_in_q4(self) -> None:
        q = cal("NVDA").quarter(2021, 4)
        assert q.days == 98

    def test_comparison_quarters(self) -> None:
        c = cal("NVDA")
        assert c.previous_quarter(2026, 1).label == "FY2025 Q4"
        assert c.year_ago_quarter(2026, 3).end == date(2024, 10, 27)


class TestApple:
    @pytest.mark.parametrize("fy", [2017, 2023])
    def test_53_week_years_put_extra_week_in_q1(self, fy: int) -> None:
        c = cal("AAPL")
        assert c.quarter(fy, 1).days == 98
        y = c.year(fy)
        assert (y.end - y.start).days + 1 == 371

    def test_fy2023_q1_ended_on_new_years_eve(self) -> None:
        q = cal("AAPL").quarter(2023, 1)
        assert (q.start, q.end) == (date(2022, 9, 25), date(2022, 12, 31))

    def test_projection_handles_53_week_year(self) -> None:
        # FY2028 ends 2028-09-30, 53 weeks after FY2027's predicted end (2027-09-25).
        assert rule_year_end(get_company("AAPL").fiscal_calendar, 2028) == date(2028, 9, 30)
        q1 = cal("AAPL").quarter(2028, 1)
        assert q1.source == "projected"
        assert (q1.start, q1.end) == (date(2027, 9, 26), date(2028, 1, 1))
        assert q1.days == 98


class TestMicrosoft:
    def test_quarters_follow_calendar_months(self) -> None:
        q = cal("MSFT").quarter(2026, 1)
        assert (q.start, q.end) == (date(2025, 7, 1), date(2025, 9, 30))

    def test_projection_uses_month_ends(self) -> None:
        q = cal("MSFT").quarter(2027, 2)
        assert (q.start, q.end, q.source) == (date(2026, 10, 1), date(2026, 12, 31), "projected")


class TestAmd:
    def test_53_week_2022(self) -> None:
        c = cal("AMD")
        assert c.quarter(2022, 4).days == 98
        assert c.quarter(2022, 4).end == date(2022, 12, 31)

    def test_projected_q4_2026(self) -> None:
        q = cal("AMD").quarter(2026, 4)
        assert (q.end, q.source) == (date(2026, 12, 26), "projected")


class TestResolve:
    def test_quarter(self) -> None:
        r = cal("NVDA").resolve(FiscalPeriod(fiscal_year=2026, fiscal_quarter=3))
        assert (r.start, r.end) == (date(2025, 7, 28), date(2025, 10, 26))

    def test_ytd(self) -> None:
        r = cal("NVDA").resolve(
            FiscalPeriod(fiscal_year=2026, fiscal_quarter=3, span=PeriodSpan.YTD)
        )
        assert (r.start, r.end) == (date(2025, 1, 27), date(2025, 10, 26))

    def test_annual(self) -> None:
        r = cal("MSFT").resolve(FiscalPeriod(fiscal_year=2026, span=PeriodSpan.ANNUAL))
        assert (r.start, r.end) == (date(2025, 7, 1), date(2026, 6, 30))

    def test_ttm(self) -> None:
        r = cal("NVDA").resolve(
            FiscalPeriod(fiscal_year=2026, fiscal_quarter=3, span=PeriodSpan.TTM)
        )
        assert (r.start, r.end) == (date(2024, 10, 28), date(2025, 10, 26))

    def test_too_early_raises(self) -> None:
        with pytest.raises(KeyError):
            cal("NVDA").quarter(2010, 1)


def test_quarter_ending_lookup() -> None:
    q = cal("NVDA").quarter_ending(date(2025, 10, 26))
    assert q is not None and q.label == "FY2026 Q3"
    assert cal("NVDA").quarter_ending(date(2025, 10, 20)) is None


def test_calendar_needs_a_10k() -> None:
    with pytest.raises(ValueError, match="10-K"):
        FiscalCalendar.from_filings(get_company("NVDA"), [("10-Q", date(2025, 10, 26))])
