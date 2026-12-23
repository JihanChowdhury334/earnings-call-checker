"""Fiscal calendars built from what companies actually filed.

Every 10-Q and 10-K states the date its period ended. Those dates are the ground truth:
a 10-K's date is a fiscal year end, and a 10-Q's date is the end of quarter 1, 2 or 3.
The config rule (e.g. "last Sunday of January") is used only to project quarters that
haven't been filed yet, and as a cross-check on the filings.
"""

from __future__ import annotations

import calendar
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from spincheck.companies import CalendarRule, Company, MonthEndCalendarRule
from spincheck.schema import FiscalPeriod, PeriodSpan

Source = Literal["filing", "projected"]
QUARTER_DAYS = 91  # 13 weeks; month-end quarters are 90-92 days


@dataclass(frozen=True, order=True)
class FiscalQuarter:
    fiscal_year: int
    fiscal_quarter: int
    start: date
    end: date
    source: Source = "filing"

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    @property
    def label(self) -> str:
        return f"FY{self.fiscal_year} Q{self.fiscal_quarter}"

    def contains(self, d: date) -> bool:
        return self.start <= d <= self.end


@dataclass(frozen=True)
class PeriodRange:
    """A resolved date range. `start` and `end` are both inclusive."""

    start: date
    end: date
    source: Source


def rule_year_end(rule: CalendarRule, year: int) -> date:
    """The fiscal year end that the config rule predicts for fiscal year `year`."""
    last_day = date(year, rule.year_end_month, calendar.monthrange(year, rule.year_end_month)[1])
    if isinstance(rule, MonthEndCalendarRule):
        return last_day
    back = (last_day.weekday() - rule.year_end_weekday.number) % 7
    return last_day - timedelta(days=back)


def _add_months_end(d: date, months: int) -> date:
    m = d.month - 1 + months
    y, m = d.year + m // 12, m % 12 + 1
    return date(y, m, calendar.monthrange(y, m)[1])


class FiscalCalendar:
    def __init__(self, company: Company, quarters: Iterable[FiscalQuarter]) -> None:
        self.company = company
        self._by_key = {(q.fiscal_year, q.fiscal_quarter): q for q in quarters}
        if not self._by_key:
            raise ValueError(f"no filed periods for {company.ticker}")

    # ---- construction -------------------------------------------------------------

    @classmethod
    def from_filings(cls, company: Company, filings: Iterable[tuple[str, date]]) -> FiscalCalendar:
        """Build from (form, period end date) pairs of 10-Q and 10-K filings.

        Amendments (10-Q/A, 10-K/A) repeat an existing period and are ignored.
        """
        year_ends = sorted({d for form, d in filings if form == "10-K"})
        quarter_ends = sorted({d for form, d in filings if form == "10-Q"})
        if not year_ends:
            raise ValueError(f"{company.ticker}: need at least one 10-K to anchor the calendar")

        ends: dict[tuple[int, int], date] = {}
        for ye in year_ends:
            ends[(ye.year, 4)] = ye
        for qe in quarter_ends:
            fy, fq = cls._classify_quarter_end(qe, year_ends, company)
            ends[(fy, fq)] = qe

        quarters: list[FiscalQuarter] = []
        ordered = sorted(ends.items(), key=lambda kv: kv[1])
        prev_end: date | None = None
        for (fy, fq), end in ordered:
            source: Source
            if prev_end is not None and (end - prev_end).days <= 100:
                start, source = prev_end + timedelta(days=1), "filing"
            else:
                # The first quarter on record: its start isn't stated in our filing list.
                start, source = cls._projected_start(company.fiscal_calendar, end), "projected"
            quarters.append(FiscalQuarter(fy, fq, start, end, source))
            prev_end = end
        return cls(company, quarters)

    @staticmethod
    def _classify_quarter_end(qe: date, year_ends: list[date], company: Company) -> tuple[int, int]:
        prior = [ye for ye in year_ends if ye < qe]
        later = [ye for ye in year_ends if ye > qe]
        if prior:
            fy_end = later[0] if later else None
            q = round((qe - prior[-1]).days / QUARTER_DAYS)
            fy = (
                fy_end.year
                if fy_end
                else rule_year_end(company.fiscal_calendar, prior[-1].year + 1).year
            )
        else:
            fy = later[0].year
            q = 4 - round((later[0] - qe).days / QUARTER_DAYS)
        if q not in (1, 2, 3):
            raise ValueError(f"{company.ticker}: 10-Q period end {qe} doesn't fit a fiscal quarter")
        return fy, q

    @staticmethod
    def _projected_start(rule: CalendarRule, end: date) -> date:
        if isinstance(rule, MonthEndCalendarRule):
            return _add_months_end(end, -3) + timedelta(days=1)
        return end - timedelta(weeks=13) + timedelta(days=1)

    # ---- lookup ---------------------------------------------------------------------

    @property
    def quarters(self) -> list[FiscalQuarter]:
        return sorted(self._by_key.values(), key=lambda q: q.end)

    def quarter(self, fiscal_year: int, fiscal_quarter: int) -> FiscalQuarter:
        """The quarter's dates: from filings when filed, otherwise projected by the rule."""
        if not 1 <= fiscal_quarter <= 4:
            raise ValueError("fiscal_quarter must be 1-4")
        key = (fiscal_year, fiscal_quarter)
        if key in self._by_key:
            return self._by_key[key]
        return self._project(fiscal_year, fiscal_quarter)

    def _project(self, fy: int, fq: int) -> FiscalQuarter:
        latest = self.quarters[-1]
        if (fy, fq) < (latest.fiscal_year, latest.fiscal_quarter):
            raise KeyError(f"{self.company.ticker} FY{fy} Q{fq} predates the filings loaded")
        rule = self.company.fiscal_calendar
        prior_year_end = rule_year_end(rule, fy - 1)
        filed_prior = self._by_key.get((fy - 1, 4))
        if filed_prior is not None:
            prior_year_end = filed_prior.end
        if fq == 4:
            end = rule_year_end(rule, fy)
        elif isinstance(rule, MonthEndCalendarRule):
            end = _add_months_end(prior_year_end, 3 * fq)
        else:
            weeks = 13 * fq
            is_53_week_year = (rule_year_end(rule, fy) - prior_year_end).days == 371
            if is_53_week_year and rule.extra_week_quarter <= fq:
                weeks += 1
            end = prior_year_end + timedelta(weeks=weeks)
        prev_end = self.quarter(fy, fq - 1).end if fq > 1 else prior_year_end
        return FiscalQuarter(fy, fq, prev_end + timedelta(days=1), end, "projected")

    def year(self, fiscal_year: int) -> PeriodRange:
        q1, q4 = self.quarter(fiscal_year, 1), self.quarter(fiscal_year, 4)
        source: Source = "filing" if q1.source == q4.source == "filing" else "projected"
        return PeriodRange(q1.start, q4.end, source)

    def resolve(self, period: FiscalPeriod) -> PeriodRange:
        """Turn a claim's fiscal period into calendar dates."""
        if period.span == PeriodSpan.ANNUAL:
            return self.year(period.fiscal_year)
        assert period.fiscal_quarter is not None  # guaranteed by FiscalPeriod validation
        q = self.quarter(period.fiscal_year, period.fiscal_quarter)
        if period.span == PeriodSpan.QUARTER:
            return PeriodRange(q.start, q.end, q.source)
        if period.span == PeriodSpan.YTD:
            q1 = self.quarter(period.fiscal_year, 1)
            source: Source = "filing" if q1.source == q.source == "filing" else "projected"
            return PeriodRange(q1.start, q.end, source)
        # Trailing twelve months: the four quarters ending with this one.
        first = self._shift(period.fiscal_year, period.fiscal_quarter, -3)
        return PeriodRange(
            first.start, q.end, "projected" if "projected" in (first.source, q.source) else "filing"
        )

    def _shift(self, fy: int, fq: int, n: int) -> FiscalQuarter:
        idx = fy * 4 + (fq - 1) + n
        return self.quarter(idx // 4, idx % 4 + 1)

    def previous_quarter(self, fy: int, fq: int) -> FiscalQuarter:
        """The QoQ ("sequential") comparison quarter."""
        return self._shift(fy, fq, -1)

    def year_ago_quarter(self, fy: int, fq: int) -> FiscalQuarter:
        """The YoY comparison quarter."""
        return self.quarter(fy - 1, fq)

    def quarter_ending(self, end: date, tolerance_days: int = 0) -> FiscalQuarter | None:
        """The quarter whose end date matches `end` (used to label XBRL facts)."""
        for q in self._by_key.values():
            if abs((q.end - end).days) <= tolerance_days:
                return q
        return None

    def quarter_containing(self, d: date) -> FiscalQuarter | None:
        for q in self._by_key.values():
            if q.contains(d):
                return q
        return None
