"""Official GAAP values for a company's metrics, from XBRL, with full provenance.

This is the deterministic "lookup" side of SpinCheck: given a metric and a fiscal period,
return the official number and exactly where it came from. No language model involved.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

from spincheck.calendar import FiscalCalendar, FiscalQuarter
from spincheck.schema import Citation, Metric, SourceType, Unit, XbrlLocator
from spincheck.sources.edgar.urls import filing_folder_url
from spincheck.sources.xbrl import CompanyFacts, Policy, XbrlFact

Derivation = Literal[
    "reported",  # the filing states this exact number for this exact period
    "fy_minus_9m",  # Q4 = full fiscal year - first nine months
    "ytd_difference",  # quarter = year-to-date through this quarter - through last quarter
    "ratio",  # e.g. gross margin = gross profit / revenue
]


@dataclass(frozen=True)
class ConceptMetric:
    """A metric read from one XBRL concept (the first concept in the list that has data)."""

    concepts: tuple[str, ...]
    unit: str
    out_unit: Unit
    additive: bool  # can quarters be derived by subtraction? (not true for EPS or rates)


@dataclass(frozen=True)
class RatioMetric:
    numerator: Metric
    denominator: Metric


MetricDef = ConceptMetric | RatioMetric

REVENUE_CONCEPTS = (
    "us-gaap:Revenues",
    "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax",
    "us-gaap:SalesRevenueNet",
)

METRICS: dict[Metric, MetricDef] = {
    Metric.REVENUE: ConceptMetric(REVENUE_CONCEPTS, "USD", Unit.USD, additive=True),
    Metric.GROSS_PROFIT: ConceptMetric(("us-gaap:GrossProfit",), "USD", Unit.USD, True),
    Metric.OPERATING_EXPENSES: ConceptMetric(("us-gaap:OperatingExpenses",), "USD", Unit.USD, True),
    Metric.OPERATING_INCOME: ConceptMetric(("us-gaap:OperatingIncomeLoss",), "USD", Unit.USD, True),
    Metric.NET_INCOME: ConceptMetric(("us-gaap:NetIncomeLoss",), "USD", Unit.USD, True),
    Metric.EPS_DILUTED: ConceptMetric(
        ("us-gaap:EarningsPerShareDiluted",), "USD/shares", Unit.USD_PER_SHARE, False
    ),
    Metric.OPERATING_CASH_FLOW: ConceptMetric(
        ("us-gaap:NetCashProvidedByUsedInOperatingActivities",), "USD", Unit.USD, True
    ),
    Metric.GROSS_MARGIN: RatioMetric(Metric.GROSS_PROFIT, Metric.REVENUE),
    Metric.OPERATING_MARGIN: RatioMetric(Metric.OPERATING_INCOME, Metric.REVENUE),
}
# Not in XBRL (non-GAAP or press-release only): free cash flow, capital returned.


@dataclass(frozen=True)
class OfficialValue:
    metric: Metric
    period_start: date
    period_end: date
    value: float  # base units: dollars, dollars per share, or percent (73.4 = 73.4%)
    unit: Unit
    derivation: Derivation
    facts: tuple[XbrlFact, ...]
    inputs: tuple[OfficialValue, ...] = field(default=())

    def all_facts(self) -> list[XbrlFact]:
        out = list(self.facts)
        for i in self.inputs:
            out.extend(i.all_facts())
        return out

    def citations(self, cik: int) -> list[Citation]:
        return [fact_citation(cik, f) for f in self.all_facts()]


def fact_citation(cik: int, fact: XbrlFact) -> Citation:
    folder = filing_folder_url(cik, fact.accession)
    return Citation(
        source_type=SourceType.XBRL,
        cik=f"{cik:010d}",
        form=fact.form,
        accession_number=fact.accession,
        filed=fact.filed,
        document_url=f"{folder}{fact.accession}-index.htm",
        locator=XbrlLocator(
            concept=fact.concept,
            unit=fact.unit,
            period_start=fact.start,
            period_end=fact.end,
        ),
    )


class XbrlFinancials:
    def __init__(
        self,
        facts: CompanyFacts,
        calendar: FiscalCalendar,
        *,
        as_of: date | None = None,
        policy: Policy = "latest",
    ) -> None:
        """as_of: the call date. Uses the most recent value filed on or before it (D-022)."""
        self.facts = facts
        self.calendar = calendar
        self.policy: Policy = policy
        self.as_of = as_of

    def quarter(self, metric: Metric, fy: int, fq: int) -> OfficialValue | None:
        try:
            q = self.calendar.quarter(fy, fq)
        except KeyError:
            return None
        if q.source != "filing":
            return None  # not reported yet
        return self._quarter_value(metric, q)

    def fiscal_year(self, metric: Metric, fy: int) -> OfficialValue | None:
        rng = self.calendar.year(fy)
        if rng.source != "filing":
            return None
        return self._range_value(metric, rng.start, rng.end)

    def _quarter_value(self, metric: Metric, q: FiscalQuarter) -> OfficialValue | None:
        d = METRICS.get(metric)
        if d is None:
            return None
        if isinstance(d, RatioMetric):
            return self._ratio(metric, d, lambda m: self._quarter_value(m, q))
        direct = self._range_value(metric, q.start, q.end)
        if direct is not None or not d.additive:
            return direct
        return self._derive_quarter(metric, d, q)

    def _range_value(self, metric: Metric, start: date, end: date) -> OfficialValue | None:
        d = METRICS.get(metric)
        if d is None:
            return None
        if isinstance(d, RatioMetric):
            return self._ratio(metric, d, lambda m: self._range_value(m, start, end))
        for concept in d.concepts:
            f = self.facts.lookup(concept, d.unit, start, end, as_of=self.as_of, policy=self.policy)
            if f is not None:
                return OfficialValue(metric, start, end, f.value, d.out_unit, "reported", (f,))
        return None

    def _derive_quarter(
        self, metric: Metric, d: ConceptMetric, q: FiscalQuarter
    ) -> OfficialValue | None:
        """Quarter = YTD through this quarter - YTD through the previous quarter."""
        if q.fiscal_quarter == 1:
            return None
        try:
            fy_start = self.calendar.quarter(q.fiscal_year, 1).start
        except KeyError:
            return None  # the fiscal year starts before the filings we have (F-012)
        prev_end = q.start - timedelta(days=1)
        for concept in d.concepts:
            ytd = self.facts.lookup(
                concept, d.unit, fy_start, q.end, as_of=self.as_of, policy=self.policy
            )
            prior = self.facts.lookup(
                concept, d.unit, fy_start, prev_end, as_of=self.as_of, policy=self.policy
            )
            if ytd is not None and prior is not None:
                how: Derivation = "fy_minus_9m" if q.fiscal_quarter == 4 else "ytd_difference"
                return OfficialValue(
                    metric, q.start, q.end, ytd.value - prior.value, d.out_unit, how, (ytd, prior)
                )
        return None

    @staticmethod
    def _ratio(
        metric: Metric,
        d: RatioMetric,
        get: Callable[[Metric], OfficialValue | None],
    ) -> OfficialValue | None:
        num, den = get(d.numerator), get(d.denominator)
        if num is None or den is None or den.value == 0:
            return None
        return OfficialValue(
            metric,
            num.period_start,
            num.period_end,
            100.0 * num.value / den.value,
            Unit.PERCENT,
            "ratio",
            (),
            (num, den),
        )
