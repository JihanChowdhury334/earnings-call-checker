"""Guidance history: what a company forecast, and what then happened.

Two questions, both answered from official same-day sources:
1. Outcome: did the quarter land inside the range the company guided to? (beat / miss)
2. Revision: when the same period was forecast more than once, did the forecast move?
   A lower forecast with no acknowledgement on the call is a "quiet guidance cut".
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from datetime import date
from typing import Literal

from spincheck.schema import Basis, Citation, FiscalPeriod, Metric, PeriodSpan, Unit
from spincheck.sources.press_release import EarningsDocument, GuidanceItem

Position = Literal["above", "within", "below", "unknown"]
Direction = Literal["raised", "lowered", "unchanged", "widened", "narrowed"]


@dataclass(frozen=True)
class GuidanceRecord:
    item: GuidanceItem
    issued_in: FiscalPeriod  # the quarter whose earnings release contained the forecast
    issued_on: date
    citation: Citation

    @property
    def key(self) -> tuple[Metric, Basis, FiscalPeriod]:
        return (self.item.metric, self.item.basis, self.item.target)


@dataclass(frozen=True)
class GuidanceOutcome:
    record: GuidanceRecord
    actual: float | None
    actual_precision: float
    actual_citation: Citation | None
    position: Position
    vs_midpoint: float | None  # USD: % difference; percent metrics: difference in points


@dataclass(frozen=True)
class GuidanceRevision:
    earlier: GuidanceRecord
    later: GuidanceRecord
    midpoint_change: float  # later - earlier (dollars or percentage points)
    direction: Direction


@dataclass(frozen=True)
class GuidanceStep:
    """Next-quarter guidance compared with the previous quarter's guidance.

    Not a revision (the targets differ), but a lower forecast than last time is worth
    knowing when an executive says the business is "continuing to expand margins".
    """

    previous: GuidanceRecord
    current: GuidanceRecord
    midpoint_change: float  # USD: % change; percent metrics: points


class GuidanceHistory:
    def __init__(self, records: list[GuidanceRecord]) -> None:
        self.records = sorted(records, key=lambda r: (r.issued_on, r.item.metric, r.item.basis))

    @classmethod
    def from_documents(cls, docs: dict[FiscalPeriod, EarningsDocument]) -> GuidanceHistory:
        """`docs` maps each quarter to its earnings release (EX-99.1)."""
        records = [
            GuidanceRecord(
                item=g, issued_in=q, issued_on=d.filing.filed, citation=d.guidance_citation(g)
            )
            for q, d in docs.items()
            for g in d.guidance
        ]
        return cls(records)

    def for_target(
        self, metric: Metric, basis: Basis, target: FiscalPeriod
    ) -> list[GuidanceRecord]:
        return [r for r in self.records if r.key == (metric, basis, target)]

    def latest_before(
        self, metric: Metric, basis: Basis, target: FiscalPeriod, before: date
    ) -> GuidanceRecord | None:
        """What the company had guided for `target` before a given call date."""
        prior = [r for r in self.for_target(metric, basis, target) if r.issued_on < before]
        return prior[-1] if prior else None

    def outcomes(self, docs: dict[FiscalPeriod, EarningsDocument]) -> list[GuidanceOutcome]:
        """Compare each quarterly forecast to the target quarter's own release."""
        out: list[GuidanceOutcome] = []
        for r in self.records:
            target = r.item.target
            actual_doc = docs.get(target) if target.span is PeriodSpan.QUARTER else None
            facts = actual_doc.find(r.item.metric, target, basis=r.item.basis) if actual_doc else []
            if actual_doc is None or not facts:
                out.append(GuidanceOutcome(r, None, 0.0, None, "unknown", None))
                continue
            fact = facts[0]
            lo, hi = r.item.low - fact.precision, r.item.high + fact.precision
            position: Position = (
                "below" if fact.value < lo else "above" if fact.value > hi else "within"
            )
            if r.item.unit is Unit.USD:
                vs_mid = 100.0 * (fact.value - r.item.midpoint) / r.item.midpoint
            else:
                vs_mid = fact.value - r.item.midpoint
            out.append(
                GuidanceOutcome(
                    record=r,
                    actual=fact.value,
                    actual_precision=fact.precision,
                    actual_citation=actual_doc.fact_citation(fact),
                    position=position,
                    vs_midpoint=vs_mid,
                )
            )
        return out

    def revisions(self) -> list[GuidanceRevision]:
        """Consecutive forecasts for the same metric, basis and target period."""
        by_key: dict[tuple[Metric, Basis, FiscalPeriod], list[GuidanceRecord]] = {}
        for r in self.records:
            by_key.setdefault(r.key, []).append(r)
        out: list[GuidanceRevision] = []
        for recs in by_key.values():
            for a, b in itertools.pairwise(recs):
                change = b.item.midpoint - a.item.midpoint
                width_a, width_b = a.item.high - a.item.low, b.item.high - b.item.low
                direction: Direction
                if abs(change) > 1e-9:
                    direction = "raised" if change > 0 else "lowered"
                elif abs(width_b - width_a) > 1e-9:
                    direction = "widened" if width_b > width_a else "narrowed"
                else:
                    direction = "unchanged"
                out.append(GuidanceRevision(a, b, change, direction))
        return out

    def steps(self) -> list[GuidanceStep]:
        """Consecutive quarterly forecasts of the same metric and basis."""
        series: dict[tuple[Metric, Basis], list[GuidanceRecord]] = {}
        for r in self.records:
            if r.item.target.span is PeriodSpan.QUARTER:
                series.setdefault((r.item.metric, r.item.basis), []).append(r)
        out: list[GuidanceStep] = []
        for recs in series.values():
            recs.sort(key=lambda r: (r.item.target.fiscal_year, r.item.target.fiscal_quarter or 0))
            for a, b in itertools.pairwise(recs):
                if a.item.target == b.item.target:
                    continue
                if b.item.unit is Unit.USD:
                    change = 100.0 * (b.item.midpoint - a.item.midpoint) / a.item.midpoint
                else:
                    change = b.item.midpoint - a.item.midpoint
                out.append(GuidanceStep(a, b, change))
        return out
