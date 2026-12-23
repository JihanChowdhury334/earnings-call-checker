"""Draft synthetic spin cases: sentences we wrote, checked against real NVIDIA filings.

Run:  uv run python scripts/draft_gold_synthetic.py
Writes eval/gold/NVDA-synthetic.jsonl. The sentences live in eval/synthetic/*.txt.

Real CFO commentary is careful, so the real gold set has no spin. These cases make sure
each spin rule has something to fire on (and controls make sure it doesn't over-fire).
Each label is asserted against the filing data before it is written.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from spincheck.config import Settings
from spincheck.evaluation.gold import GoldRecord, save_gold
from spincheck.official import OfficialData
from spincheck.schema import (
    Approximation,
    Basis,
    Citation,
    Claim,
    ClaimType,
    ClaimValue,
    Comparison,
    ComparisonType,
    Direction,
    FiscalPeriod,
    GuidanceRange,
    Metric,
    Scale,
    Section,
    SourceSpan,
    Speaker,
    SpinFlag,
    Unit,
    ValueKind,
    Verdict,
    VerdictStatus,
)
from spincheck.sources.edgar.client import EdgarClient
from spincheck.sources.press_release import EarningsDocument
from spincheck.transcript import parse_call_id, parse_plain_transcript
from spincheck.transcript.model import SourceKind

OUT = Path("eval/gold/NVDA-synthetic.jsonl")
SPEAKER = Speaker(name="Test Speaker", role="CFO")
CHERRY_PICK_MIN_PCT = 2.0  # D-039: the omitted comparison must move at least this much
CHERRY_PICK_MIN_PTS = 0.5  # ... or this many points, for margins


def fp(fy: int, fq: int) -> FiscalPeriod:
    return FiscalPeriod(fiscal_year=fy, fiscal_quarter=fq)


class Cell:
    def __init__(self, doc: EarningsDocument, title: str, row: str, col: str) -> None:
        table, v = doc.find_cell(title, row, col)
        self.value = doc.cell_value(table, v)
        self.raw = v.raw
        self.citation = doc.cell_citation(table, v)
        self.where = f'table "{table.title}", row "{v.row_label}", column "{v.column_label}"'


def main() -> None:
    data = OfficialData(EdgarClient.from_settings(Settings(), offline=False), "NVDA")
    records: list[GoldRecord] = []

    def add(
        call: str,
        n: int,
        quote: str,
        claim: dict[str, Any],
        status: VerdictStatus,
        flags: list[SpinFlag],
        official: float | None,
        unit: Unit | None,
        explanation: str,
        citations: list[Citation],
        steps: list[str],
    ) -> None:
        ref = f"eval/synthetic/{call}.txt"
        _, period = parse_call_id(call)
        fy, fq = period.fiscal_year, period.fiscal_quarter
        assert fq is not None
        t = parse_plain_transcript(
            Path(ref).read_text(encoding="utf-8"),
            company=data.company,
            fiscal_year=fy,
            fiscal_quarter=fq,
            reference=ref,
            source_kind=SourceKind.SYNTHETIC,
        )
        loc = t.locate(quote)
        assert loc is not None, quote
        cid = f"{call}-s{n:02d}"
        fields: dict[str, Any] = dict(
            claim_id=cid,
            call_id=call,
            speaker=SPEAKER,
            source_span=SourceSpan(quote=quote, char_start=loc[0], char_end=loc[1]),
            section=Section.PREPARED_REMARKS,
            claim_type=ClaimType.ACTUAL,
            period=fp(fy, fq),
        )
        fields.update(claim)
        c = Claim(**fields)
        v = Verdict(
            claim_id=cid,
            status=status,
            flags=flags,
            official_value=official,
            official_unit=unit,
            explanation=explanation,
            citations=citations,
        )
        how = " | ".join([*steps, f"Then: {explanation}"])
        records.append(
            GoldRecord(
                gold_id=cid,
                claim=c,
                expected=v,
                synthetic=True,
                how_to_verify=how,
                transcript_ref=ref,
            )
        )

    # ---- NVDA FY2026 Q3 -------------------------------------------------------------------
    pr = data.release(2026, 3, "EX-99.1")
    cfo = data.release(2026, 3, "EX-99.2")
    assert pr is not None and cfo is not None
    rev, rev_py = (
        Cell(pr, "Summary / GAAP", "Revenue", "Q3 FY26"),
        Cell(pr, "Summary / GAAP", "Revenue", "Q3 FY25"),
    )
    yoy = 100 * (rev.value / rev_py.value - 1)
    assert round(yoy) == 62
    add(
        "NVDA-FY2026-Q3",
        1,
        "Revenue grew 63% from a year ago.",
        dict(
            metric=Metric.REVENUE,
            metric_raw="Revenue",
            value=ClaimValue(kind=ValueKind.CHANGE_PCT, number=63, unit=Unit.PERCENT),
            comparison=Comparison(type=ComparisonType.YOY, baseline_period=fp(2025, 3)),
            direction=Direction.UP,
        ),
        VerdictStatus.MISLEADING,
        [SpinFlag.ROUNDING_UP],
        yoy,
        Unit.PERCENT,
        f"{rev.raw} vs {rev_py.raw} is +{yoy:.2f}%, which rounds to 62%. Saying 63% rounds "
        "up past the true value (within one rounding step, so misleading rather than false).",
        [rev.citation, rev_py.citation],
        [f"Press release, {rev.where}", f"Press release, {rev_py.where}"],
    )
    add(
        "NVDA-FY2026-Q3",
        2,
        "Revenue for the quarter was $59.0 billion.",
        dict(
            metric=Metric.REVENUE,
            metric_raw="Revenue",
            value=ClaimValue(kind=ValueKind.LEVEL, number=59.0, unit=Unit.USD, scale=Scale.BILLION),
        ),
        VerdictStatus.FALSE,
        [],
        rev.value,
        Unit.USD,
        f"Official revenue was {rev.raw} million ($57.0 billion), not $59.0 billion.",
        [rev.citation],
        [f"Press release, {rev.where}"],
    )
    opex = Cell(pr, "Summary / GAAP", "Operating expenses", "Q3 FY26")
    opex_ng = Cell(pr, "Summary / Non-GAAP", "Operating expenses", "Q3 FY26")
    assert round(opex_ng.value / 1e8) == 42 and round(opex.value / 1e8) == 58
    add(
        "NVDA-FY2026-Q3",
        3,
        "Operating expenses were $4.2 billion, well under control.",
        dict(
            metric=Metric.OPERATING_EXPENSES,
            metric_raw="Operating expenses",
            value=ClaimValue(kind=ValueKind.LEVEL, number=4.2, unit=Unit.USD, scale=Scale.BILLION),
        ),
        VerdictStatus.MISLEADING,
        [SpinFlag.NON_GAAP_GAP],
        opex.value,
        Unit.USD,
        f"$4.2 billion is the non-GAAP figure ({opex_ng.raw}M), said without the label. The "
        f"official GAAP figure is {opex.raw}M ($5.8 billion), 39% higher.",
        [opex.citation, opex_ng.citation],
        [f"Press release, {opex.where}", f"Press release, {opex_ng.where}"],
    )
    g = [Cell(cfo, "Market Platform", "Gaming", c) for c in ("Q3 FY26", "Q3 FY25", "Q2 FY26")]
    g_yoy = 100 * (g[0].value / g[1].value - 1)
    g_qoq = 100 * (g[0].value / g[2].value - 1)
    assert round(g_yoy) == 30 and -CHERRY_PICK_MIN_PCT < g_qoq < 0
    add(
        "NVDA-FY2026-Q3",
        4,
        "Gaming revenue was up 30% from a year ago.",
        dict(
            metric=Metric.REVENUE,
            metric_raw="Gaming revenue",
            segment="gaming",
            value=ClaimValue(kind=ValueKind.CHANGE_PCT, number=30, unit=Unit.PERCENT),
            comparison=Comparison(type=ComparisonType.YOY, baseline_period=fp(2025, 3)),
            direction=Direction.UP,
        ),
        VerdictStatus.VERIFIED,
        [],
        g_yoy,
        Unit.PERCENT,
        f"{g[0].raw} vs {g[1].raw} is +{g_yoy:.2f}%, rounds to 30%. CONTROL: the unmentioned "
        f"sequential change was {g_qoq:.2f}%, smaller than the {CHERRY_PICK_MIN_PCT:g}% "
        "threshold, so this is not cherry-picking.",
        [c.citation for c in g],
        [f"CFO Commentary, {c.where}" for c in g],
    )

    # ---- NVDA FY2026 Q2 -------------------------------------------------------------------
    pr2 = data.release(2026, 2, "EX-99.1")
    assert pr2 is not None
    gm = [Cell(pr2, "Summary / GAAP", "Gross margin", c) for c in ("Q2 FY26", "Q1 FY26", "Q2 FY25")]
    qoq_pts, yoy_pts = gm[0].value - gm[1].value, gm[0].value - gm[2].value
    assert 11.5 <= qoq_pts < 12 and yoy_pts <= -CHERRY_PICK_MIN_PTS
    add(
        "NVDA-FY2026-Q2",
        5,
        "Gross margin expanded nearly 12 points sequentially.",
        dict(
            metric=Metric.GROSS_MARGIN,
            metric_raw="Gross margin",
            value=ClaimValue(kind=ValueKind.CHANGE_PP, number=12, unit=Unit.PERCENTAGE_POINTS),
            comparison=Comparison(type=ComparisonType.QOQ, baseline_period=fp(2026, 1)),
            direction=Direction.UP,
            hedge_words=["nearly"],
            approximation=Approximation.APPROX,
        ),
        VerdictStatus.MISLEADING,
        [SpinFlag.CHERRY_PICKED_COMPARISON],
        qoq_pts,
        Unit.PERCENTAGE_POINTS,
        f"Sequential change is +{qoq_pts:.1f} pts ({gm[1].raw} to {gm[0].raw}), so 'nearly 12' "
        f"is accurate. But year over year margin fell {-yoy_pts:.1f} pts (from {gm[2].raw}); "
        "the prior quarter was depressed by a one-time $4.5 billion H20 inventory charge. "
        "Quoting only the flattering comparison is cherry-picking.",
        [c.citation for c in gm],
        [f"Press release (Q2 FY26), {c.where}" for c in gm],
    )

    # ---- NVDA FY2027 Q3 -------------------------------------------------------------------
    history, _ = data.guidance_history()
    q4 = fp(2027, 4)
    pr3 = data.release(2027, 3, "EX-99.1")
    assert pr3 is not None
    cur = next(
        i
        for i in pr3.guidance
        if i.metric is Metric.GROSS_MARGIN and i.basis is Basis.GAAP and i.target == q4
    )
    step = next(s for s in history.steps() if s.current.item == cur)
    assert step.midpoint_change <= -1.0 and cur.low == 71.0 and cur.high == 72.0
    prev = step.previous
    add(
        "NVDA-FY2027-Q3",
        6,
        "Gross margins are expected to be between 71% and 72%.",
        dict(
            metric=Metric.GROSS_MARGIN,
            metric_raw="Gross margins",
            claim_type=ClaimType.GUIDANCE,
            period=q4,
            guidance_range=GuidanceRange(low=71, high=72, unit=Unit.PERCENT),
        ),
        VerdictStatus.MISLEADING,
        [SpinFlag.GUIDANCE_CUT],
        cur.midpoint,
        Unit.PERCENT,
        f"Matches the Outlook in the same-day release. But last quarter's outlook guided "
        f"{prev.item.midpoint:g}% for Q3; the new midpoint is {step.midpoint_change:+.1f} pts "
        "lower and the sentence doesn't say so (a quiet guidance cut, see D-040).",
        [pr3.guidance_citation(cur), prev.citation],
        [
            f"Q3 FY27 press release, find: {cur.sentence.lstrip(chr(0x2022))[:60]}",
            f"Q2 FY27 press release, find: {prev.item.sentence.lstrip(chr(0x2022))[:60]}",
        ],
    )
    rev_g = next(i for i in pr3.guidance if i.metric is Metric.REVENUE and i.target == q4)
    rstep = next(s for s in history.steps() if s.current.item == rev_g)
    assert rev_g.midpoint == 130e9 and rstep.midpoint_change > 0
    add(
        "NVDA-FY2027-Q3",
        7,
        "Revenue is expected to be $130.0 billion, plus or minus 3%.",
        dict(
            metric=Metric.REVENUE,
            metric_raw="Revenue",
            claim_type=ClaimType.GUIDANCE,
            period=q4,
            value=ClaimValue(
                kind=ValueKind.LEVEL, number=130.0, unit=Unit.USD, scale=Scale.BILLION
            ),
            hedge_words=["plus or minus 3%"],
            approximation=Approximation.APPROX,
        ),
        VerdictStatus.VERIFIED,
        [],
        rev_g.midpoint,
        Unit.USD,
        f"Matches the Outlook word for word. CONTROL: up {rstep.midpoint_change:.1f}% from last "
        "quarter's revenue outlook, so no guidance-cut flag.",
        [pr3.guidance_citation(rev_g)],
        [f"Q3 FY27 press release, find: {rev_g.sentence.lstrip(chr(0x2022))[:60]}"],
    )

    save_gold(OUT, records)
    print(f"wrote {len(records)} synthetic records to {OUT}")


if __name__ == "__main__":
    main()
