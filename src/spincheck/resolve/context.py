"""Everything the resolver may look at for one call, fixed to what was public on the call date."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from spincheck.calendar import FiscalCalendar
from spincheck.companies import Company
from spincheck.financials import XbrlFinancials
from spincheck.guidance import GuidanceHistory
from spincheck.official import OfficialData
from spincheck.schema import FiscalPeriod
from spincheck.sources.press_release import EarningsDocument


@dataclass
class CallContext:
    company: Company
    calendar: FiscalCalendar
    period: FiscalPeriod  # the quarter the call reports on
    call_date: date
    same_day: list[EarningsDocument]  # this quarter's press release, then CFO commentary
    history: list[EarningsDocument]  # earlier releases and commentaries, newest first
    xbrl: XbrlFinancials | None
    guidance: GuidanceHistory
    releases: dict[FiscalPeriod, EarningsDocument] = field(default_factory=dict)  # EX-99.1

    @property
    def documents(self) -> list[EarningsDocument]:
        """Search order: same-day documents first, then older ones, newest first."""
        return self.same_day + self.history

    @property
    def press_release(self) -> EarningsDocument | None:
        return next((d for d in self.same_day if d.doc_type == "EX-99.1"), None)

    @classmethod
    def from_documents(
        cls,
        company: Company,
        calendar: FiscalCalendar,
        period: FiscalPeriod,
        documents: list[EarningsDocument],
        xbrl: XbrlFinancials | None,
    ) -> CallContext:
        """Build from already-loaded documents. Anything filed after the call is dropped."""
        assert period.fiscal_quarter is not None
        q = calendar.quarter(period.fiscal_year, period.fiscal_quarter)
        same_day = sorted(
            (d for d in documents if q.end < d.filing.filed and _quarter_of(d, calendar) == period),
            key=lambda d: d.doc_type,
        )
        if not same_day:
            raise ValueError(f"no earnings documents for {period.label()}")
        call_date = min(d.filing.filed for d in same_day)
        history = sorted(
            (d for d in documents if d.filing.filed < call_date),
            key=lambda d: (d.filing.filed, d.doc_type),
            reverse=True,
        )
        releases = {
            _quarter_of(d, calendar): d for d in [*history, *same_day] if d.doc_type == "EX-99.1"
        }
        return cls(
            company=company,
            calendar=calendar,
            period=period,
            call_date=call_date,
            same_day=same_day,
            history=history,
            xbrl=xbrl,
            guidance=GuidanceHistory.from_documents(releases),
            releases=releases,
        )

    @classmethod
    def load(cls, data: OfficialData, period: FiscalPeriod, n_history: int = 12) -> CallContext:
        """Load from SEC (or the local cache)."""
        assert period.fiscal_quarter is not None
        quarters = [
            p
            for p in data.recent_quarters(n_history + 8)
            if (p.fiscal_year, p.fiscal_quarter) <= (period.fiscal_year, period.fiscal_quarter)
        ][-(n_history + 1) :]
        docs: list[EarningsDocument] = []
        for p in quarters:
            assert p.fiscal_quarter is not None
            for doc_type in ("EX-99.1", "EX-99.2"):
                d = data.release(p.fiscal_year, p.fiscal_quarter, doc_type)
                if d is not None:
                    docs.append(d)
        ctx = cls.from_documents(data.company, data.calendar, period, docs, None)
        ctx.xbrl = data.xbrl(as_of=ctx.call_date)
        return ctx


def _quarter_of(doc: EarningsDocument, calendar: FiscalCalendar) -> FiscalPeriod:
    """The quarter a release reports on: the last quarter ending before it was filed."""
    q = max(
        (q for q in calendar.quarters if q.end < doc.filing.filed),
        key=lambda q: q.end,
    )
    return FiscalPeriod(fiscal_year=q.fiscal_year, fiscal_quarter=q.fiscal_quarter)
