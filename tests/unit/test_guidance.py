"""Guidance history built from 11 real NVIDIA earnings releases."""

from __future__ import annotations

from functools import cache

import pytest

from spincheck.guidance import GuidanceHistory, GuidanceOutcome
from spincheck.schema import Basis, FiscalPeriod, Metric, PeriodSpan, SourceType, TextLocator
from spincheck.sources.press_release import EarningsDocument
from tests.helpers import release, release_manifest


def q(fy: int, fq: int) -> FiscalPeriod:
    return FiscalPeriod(fiscal_year=fy, fiscal_quarter=fq)


@cache
def docs() -> dict[FiscalPeriod, EarningsDocument]:
    return {
        q(m["fiscal_year"], m["fiscal_quarter"]): release(
            "NVDA", m["fiscal_year"], m["fiscal_quarter"]
        )
        for m in release_manifest()
        if m["doc_type"] == "EX-99.1"
    }


@cache
def history() -> GuidanceHistory:
    return GuidanceHistory.from_documents(docs())


def outcome(metric: Metric, basis: Basis, target: FiscalPeriod) -> GuidanceOutcome:
    found = [o for o in history().outcomes(docs()) if o.record.key == (metric, basis, target)]
    assert len(found) == 1
    return found[0]


def test_every_release_contributes_guidance() -> None:
    issued = {r.issued_in for r in history().records}
    assert issued == set(docs())


def test_records_cite_the_outlook_sentence() -> None:
    r = history().for_target(Metric.REVENUE, Basis.GAAP, q(2026, 4))[0]
    assert r.citation.source_type is SourceType.PRESS_RELEASE
    assert isinstance(r.citation.locator, TextLocator)
    assert "$65.0 billion" in r.citation.locator.quote


# Hand-checkable against the releases: (target, guided midpoint, actual, position)
REVENUE_OUTCOMES = [
    (q(2025, 2), 28.0e9, 30_040e6, "above"),
    (q(2026, 1), 43.0e9, 44_062e6, "above"),
    (q(2026, 3), 54.0e9, 57_006e6, "above"),
    (q(2026, 4), 65.0e9, 68_127e6, "above"),
]


@pytest.mark.parametrize(("target", "mid", "actual", "position"), REVENUE_OUTCOMES)
def test_revenue_beats(target: FiscalPeriod, mid: float, actual: float, position: str) -> None:
    o = outcome(Metric.REVENUE, Basis.GAAP, target)
    assert o.record.item.midpoint == pytest.approx(mid)
    assert o.actual == pytest.approx(actual)
    assert o.position == position
    assert o.actual_citation is not None


def test_fy2026_q1_gross_margin_missed_by_ten_points() -> None:
    o = outcome(Metric.GROSS_MARGIN, Basis.GAAP, q(2026, 1))
    assert o.record.item.midpoint == 70.6
    assert o.actual == 60.5
    assert o.position == "below"
    assert o.vs_midpoint == pytest.approx(-10.1)


def test_within_range_counts_printed_rounding() -> None:
    o = outcome(Metric.GROSS_MARGIN, Basis.NON_GAAP, q(2026, 3))
    assert (o.record.item.low, o.record.item.high, o.actual) == (73.0, 74.0, 73.6)
    assert o.position == "within"


def test_future_quarter_is_unknown() -> None:
    o = outcome(Metric.REVENUE, Basis.GAAP, q(2027, 4))
    assert o.position == "unknown" and o.actual is None


def test_full_year_tax_rate_guidance_was_lowered() -> None:
    fy27 = FiscalPeriod(fiscal_year=2027, span=PeriodSpan.ANNUAL)
    revs = [
        r for r in history().revisions() if r.earlier.key == (Metric.TAX_RATE, Basis.GAAP, fy27)
    ]
    assert [r.direction for r in revs] == ["lowered", "unchanged", "unchanged"]
    assert revs[0].midpoint_change == pytest.approx(-1.0)
    assert revs[0].earlier.item.midpoint == 18.0 and revs[0].later.item.midpoint == 17.0


def test_sequential_step_down_in_margin_guidance() -> None:
    steps = [
        s
        for s in history().steps()
        if (s.current.item.metric, s.current.item.basis, s.current.item.target)
        == (Metric.GROSS_MARGIN, Basis.NON_GAAP, q(2027, 4))
    ]
    assert len(steps) == 1
    assert steps[0].previous.item.midpoint == 74.0
    assert steps[0].midpoint_change == pytest.approx(-2.5)


def test_latest_before_a_call() -> None:
    target = q(2026, 3)
    call_day = docs()[target].filing.filed
    r = history().latest_before(Metric.REVENUE, Basis.GAAP, target, call_day)
    assert r is not None and r.issued_in == q(2026, 2)
    assert history().latest_before(Metric.REVENUE, Basis.GAAP, target, r.issued_on) is None
