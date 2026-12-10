"""Draft the gold set for NVDA-FY2026-Q3 from NVIDIA's CFO Commentary.

Run:  uv run python scripts/draft_gold_nvda_fy2026_q3.py
Writes eval/gold/NVDA-FY2026-Q3.jsonl with review status "draft". A person then checks
every record against the filing (see the review sheet) and marks it verified or corrected.

Labels (status, flags) are written by hand below. Official numbers are read from the
filing tables, and the script refuses to write a record whose hand label contradicts them.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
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
    Metric,
    Scale,
    Section,
    SourceSpan,
    Unit,
    ValueKind,
    Verdict,
    VerdictStatus,
)
from spincheck.sources.edgar.client import EdgarClient
from spincheck.sources.press_release import EarningsDocument
from spincheck.transcript import transcript_from_cfo_commentary

CALL = "NVDA-FY2026-Q3"
Q3 = FiscalPeriod(fiscal_year=2026, fiscal_quarter=3)
Q2 = FiscalPeriod(fiscal_year=2026, fiscal_quarter=2)
Q3_PY = FiscalPeriod(fiscal_year=2025, fiscal_quarter=3)
Q4 = FiscalPeriod(fiscal_year=2026, fiscal_quarter=4)
OUT = Path("eval/gold/NVDA-FY2026-Q3.jsonl")


@dataclass
class Cell:
    citation: Citation
    value: float  # base units
    raw: str
    doc_name: str
    table: str
    row: str
    column: str


@dataclass
class Draft:
    """Everything a reviewer needs to check one claim."""

    cid: str
    quote: str
    claim: dict[str, Any]
    status: VerdictStatus
    cells: list[Cell]
    official: float | None
    unit: Unit | None
    explanation: str
    flags: list[str] = field(default_factory=list)
    citations: list[Citation] | None = None  # when not table cells (XBRL, outlook sentences)


def main() -> None:
    client = EdgarClient.from_settings(Settings(), offline=False)
    data = OfficialData(client, "NVDA")
    pr = data.release(2026, 3, "EX-99.1")
    cfo = data.release(2026, 3, "EX-99.2")
    assert pr is not None and cfo is not None
    transcript = transcript_from_cfo_commentary(cfo, 2026, 3)
    speaker = transcript.turns[0].speaker
    names = {
        pr.filename: "Press release (Exhibit 99.1)",
        cfo.filename: "CFO Commentary (Exhibit 99.2)",
    }

    def cell(doc: EarningsDocument, title: str, row: str, col: str) -> Cell:
        table, v = doc.find_cell(title, row, col)
        return Cell(
            doc.cell_citation(table, v),
            doc.cell_value(table, v),
            v.raw,
            names[doc.filename],
            table.title,
            v.row_label,
            v.column_label,
        )

    def summary(row: str, col: str, basis: str = "GAAP") -> Cell:
        title = "Summary / GAAP" if basis == "GAAP" else "Summary / Non-GAAP"
        return cell(pr, title, row, col)

    def platform(row: str, col: str) -> Cell:
        return cell(cfo, "Revenue by Market Platform", row, col)

    def pct_change(new: Cell, old: Cell) -> float:
        return 100.0 * (new.value - old.value) / abs(old.value)

    drafts: list[Draft] = []

    def change_claim(
        cid: str,
        quote: str,
        metric: Metric,
        raw: str,
        stated: float,
        new: Cell,
        old: Cell,
        cmp: ComparisonType,
        *,
        segment: str | None = None,
        basis: Basis = Basis.UNSPECIFIED,
        direction: Direction | None = None,
    ) -> None:
        actual = pct_change(new, old)
        ok = round(actual) == stated
        assert ok, f"{cid}: stated {stated}% but data gives {actual:.2f}%"
        baseline = Q2 if cmp is ComparisonType.QOQ else Q3_PY
        drafts.append(
            Draft(
                cid,
                quote,
                dict(
                    metric=metric,
                    metric_raw=raw,
                    segment=segment,
                    basis=basis,
                    value=ClaimValue(kind=ValueKind.CHANGE_PCT, number=stated, unit=Unit.PERCENT),
                    comparison=Comparison(type=cmp, baseline_period=baseline),
                    direction=direction or (Direction.UP if stated > 0 else Direction.DOWN),
                ),
                VerdictStatus.VERIFIED,
                [new, old],
                actual,
                Unit.PERCENT,
                f"{new.raw} vs {old.raw}: change of {actual:+.2f}%, which rounds to {stated:+.0f}%.",
            )
        )

    def level_claim(
        cid: str,
        quote: str,
        metric: Metric,
        raw: str,
        number: float,
        scale: Scale,
        c: Cell,
        *,
        segment: str | None = None,
        basis: Basis = Basis.UNSPECIFIED,
        unit: Unit = Unit.USD,
        period: FiscalPeriod = Q3,
    ) -> None:
        said = number * scale.multiplier
        decimals = len(str(number).split(".")[1]) if "." in str(number) else 0
        half = 0.5 * 10**-decimals * scale.multiplier
        assert abs(c.value - said) <= half + 1e-6 * said, f"{cid}: said {said} vs {c.value}"
        drafts.append(
            Draft(
                cid,
                quote,
                dict(
                    metric=metric,
                    metric_raw=raw,
                    segment=segment,
                    basis=basis,
                    period=period,
                    value=ClaimValue(kind=ValueKind.LEVEL, number=number, unit=unit, scale=scale),
                ),
                VerdictStatus.VERIFIED,
                [c],
                c.value,
                unit,
                f"Official {c.raw} ({c.row}, {c.column}) rounds to the stated {number:g} {scale.value}.",
            )
        )

    # ---- Revenue ------------------------------------------------------------------------
    s = (
        "Revenue for the third quarter was a record $57.0 billion, up 62% from a year ago and "
        "up 22% sequentially."
    )
    rev, rev_q2, rev_py = (
        summary("Revenue", "Q3 FY26"),
        summary("Revenue", "Q2 FY26"),
        summary("Revenue", "Q3 FY25"),
    )
    level_claim("c01", s, Metric.REVENUE, "Revenue", 57.0, Scale.BILLION, rev)
    change_claim("c02", s, Metric.REVENUE, "Revenue", 62, rev, rev_py, ComparisonType.YOY)
    change_claim("c03", s, Metric.REVENUE, "Revenue", 22, rev, rev_q2, ComparisonType.QOQ)
    history = data.xbrl(as_of=pr.filing.filed)  # what was on file at call time (D-022)
    prior = [
        v.value
        for q in data.calendar.quarters
        if (q.fiscal_year, q.fiscal_quarter) < (2026, 3)
        and q.source == "filing"
        and (v := history.quarter(Metric.REVENUE, q.fiscal_year, q.fiscal_quarter)) is not None
    ]
    assert rev.value > max(prior)
    drafts.append(
        Draft(
            "c04",
            s,
            dict(
                metric=Metric.REVENUE,
                metric_raw="Revenue",
                value=None,
                comparison=Comparison(type=ComparisonType.VS_RECORD),
            ),
            VerdictStatus.VERIFIED,
            [rev, rev_q2],
            rev.value,
            Unit.USD,
            f"$57,006M is above every earlier quarter on file ({len(prior)} quarters checked in "
            f"XBRL; previous high ${max(prior) / 1e6:,.0f}M in Q2 FY26).",
        )
    )

    # ---- Data Center and other platforms -----------------------------------------------
    s = (
        "Data Center revenue for the third quarter was a record $51.2 billion, up 66% from a "
        "year ago and up 25% sequentially"
    )
    dc, dc_q2, dc_py = (
        platform("Data Center", "Q3 FY26"),
        platform("Data Center", "Q2 FY26"),
        platform("Data Center", "Q3 FY25"),
    )
    level_claim(
        "c05",
        s,
        Metric.REVENUE,
        "Data Center revenue",
        51.2,
        Scale.BILLION,
        dc,
        segment="data_center",
    )
    change_claim(
        "c06",
        s,
        Metric.REVENUE,
        "Data Center revenue",
        66,
        dc,
        dc_py,
        ComparisonType.YOY,
        segment="data_center",
    )
    change_claim(
        "c07",
        s,
        Metric.REVENUE,
        "Data Center revenue",
        25,
        dc,
        dc_q2,
        ComparisonType.QOQ,
        segment="data_center",
    )
    drafts.append(
        Draft(
            "c08",
            s,
            dict(
                metric=Metric.REVENUE,
                metric_raw="Data Center revenue",
                segment="data_center",
                value=None,
                comparison=Comparison(type=ComparisonType.VS_RECORD),
            ),
            VerdictStatus.VERIFIED,
            [dc, dc_q2],
            dc.value,
            Unit.USD,
            "$51,215M is above the previous quarter's $41,096M, itself the prior record. Earlier "
            "quarters were lower (each release's Data Center highlight; checked by hand).",
        )
    )
    s = "Data Center compute revenue was a record $43.0 billion, up 56% from a year ago and up 27% sequentially."
    comp = [platform("Compute", c) for c in ("Q3 FY26", "Q2 FY26", "Q3 FY25")]
    level_claim(
        "c09",
        s,
        Metric.REVENUE,
        "Data Center compute revenue",
        43.0,
        Scale.BILLION,
        comp[0],
        segment="data_center_compute",
    )
    change_claim(
        "c10",
        s,
        Metric.REVENUE,
        "Data Center compute revenue",
        56,
        comp[0],
        comp[2],
        ComparisonType.YOY,
        segment="data_center_compute",
    )
    change_claim(
        "c11",
        s,
        Metric.REVENUE,
        "Data Center compute revenue",
        27,
        comp[0],
        comp[1],
        ComparisonType.QOQ,
        segment="data_center_compute",
    )
    s = "Networking revenue was a record $8.2 billion, up 162% from a year ago"
    net = [platform("Networking", c) for c in ("Q3 FY26", "Q2 FY26", "Q3 FY25")]
    level_claim(
        "c12",
        s,
        Metric.REVENUE,
        "Networking revenue",
        8.2,
        Scale.BILLION,
        net[0],
        segment="data_center_networking",
    )
    change_claim(
        "c13",
        s,
        Metric.REVENUE,
        "Networking revenue",
        162,
        net[0],
        net[2],
        ComparisonType.YOY,
        segment="data_center_networking",
    )
    s = "Networking revenue was up 13% sequentially"
    change_claim(
        "c14",
        s,
        Metric.REVENUE,
        "Networking revenue",
        13,
        net[0],
        net[1],
        ComparisonType.QOQ,
        segment="data_center_networking",
    )
    gam = [platform("Gaming", c) for c in ("Q3 FY26", "Q2 FY26", "Q3 FY25")]
    change_claim(
        "c15",
        "Gaming revenue for the third quarter was up 30% from a year ago",
        Metric.REVENUE,
        "Gaming revenue",
        30,
        gam[0],
        gam[2],
        ComparisonType.YOY,
        segment="gaming",
    )
    change_claim(
        "c16",
        "Gaming revenue was down 1% sequentially",
        Metric.REVENUE,
        "Gaming revenue",
        -1,
        gam[0],
        gam[1],
        ComparisonType.QOQ,
        segment="gaming",
    )
    pv = [platform("Professional Visualization", c) for c in ("Q3 FY26", "Q2 FY26", "Q3 FY25")]
    s = "Professional Visualization revenue for the third quarter was up 56% from a year ago and up 26% sequentially"
    change_claim(
        "c17",
        s,
        Metric.REVENUE,
        "Professional Visualization revenue",
        56,
        pv[0],
        pv[2],
        ComparisonType.YOY,
        segment="professional_visualization",
    )
    change_claim(
        "c18",
        s,
        Metric.REVENUE,
        "Professional Visualization revenue",
        26,
        pv[0],
        pv[1],
        ComparisonType.QOQ,
        segment="professional_visualization",
    )
    au = [platform("Automotive", c) for c in ("Q3 FY26", "Q2 FY26", "Q3 FY25")]
    s = "Automotive revenue for the third quarter was up 32% from a year ago and up 1% sequentially"
    change_claim(
        "c19",
        s,
        Metric.REVENUE,
        "Automotive revenue",
        32,
        au[0],
        au[2],
        ComparisonType.YOY,
        segment="automotive",
    )
    change_claim(
        "c20",
        s,
        Metric.REVENUE,
        "Automotive revenue",
        1,
        au[0],
        au[1],
        ComparisonType.QOQ,
        segment="automotive",
    )

    # ---- Gross margin direction (no number stated) --------------------------------------
    def margin_direction(
        cid: str, quote: str, basis: Basis, cmp: ComparisonType, direction: Direction
    ) -> None:
        b = "GAAP" if basis is Basis.GAAP else "Non-GAAP"
        new = summary("Gross margin", "Q3 FY26", b)
        old = summary("Gross margin", "Q2 FY26" if cmp is ComparisonType.QOQ else "Q3 FY25", b)
        diff = new.value - old.value
        assert (diff > 0) == (direction is Direction.UP), cid
        drafts.append(
            Draft(
                cid,
                quote,
                dict(
                    metric=Metric.GROSS_MARGIN,
                    metric_raw=f"{b} gross margins",
                    basis=basis,
                    claim_type=ClaimType.QUALITATIVE,
                    value=None,
                    direction=direction,
                    comparison=Comparison(
                        type=cmp, baseline_period=Q2 if cmp is ComparisonType.QOQ else Q3_PY
                    ),
                ),
                VerdictStatus.VERIFIED,
                [new, old],
                diff,
                Unit.PERCENTAGE_POINTS,
                f"{b} gross margin {old.raw} -> {new.raw}: {diff:+.1f} points, so it {direction.value}.",
            )
        )

    s = "GAAP and non-GAAP gross margins for the third quarter decreased from a year ago"
    margin_direction("c21", s, Basis.GAAP, ComparisonType.YOY, Direction.DOWN)
    margin_direction("c22", s, Basis.NON_GAAP, ComparisonType.YOY, Direction.DOWN)
    s = "our GAAP and non-GAAP gross margins increased sequentially"
    margin_direction("c23", s, Basis.GAAP, ComparisonType.QOQ, Direction.UP)
    margin_direction("c24", s, Basis.NON_GAAP, ComparisonType.QOQ, Direction.UP)

    # ---- Operating expenses -------------------------------------------------------------
    s = (
        "GAAP operating expenses for the third quarter were up 36% from a year ago and up 8% "
        "sequentially, and non-GAAP operating expenses were up 38% from a year ago and up 11% sequentially."
    )
    ox = {
        b: [summary("Operating expenses", c, b) for c in ("Q3 FY26", "Q2 FY26", "Q3 FY25")]
        for b in ("GAAP", "Non-GAAP")
    }
    change_claim(
        "c25",
        s,
        Metric.OPERATING_EXPENSES,
        "GAAP operating expenses",
        36,
        ox["GAAP"][0],
        ox["GAAP"][2],
        ComparisonType.YOY,
        basis=Basis.GAAP,
    )
    change_claim(
        "c26",
        s,
        Metric.OPERATING_EXPENSES,
        "GAAP operating expenses",
        8,
        ox["GAAP"][0],
        ox["GAAP"][1],
        ComparisonType.QOQ,
        basis=Basis.GAAP,
    )
    change_claim(
        "c27",
        s,
        Metric.OPERATING_EXPENSES,
        "non-GAAP operating expenses",
        38,
        ox["Non-GAAP"][0],
        ox["Non-GAAP"][2],
        ComparisonType.YOY,
        basis=Basis.NON_GAAP,
    )
    change_claim(
        "c28",
        s,
        Metric.OPERATING_EXPENSES,
        "non-GAAP operating expenses",
        11,
        ox["Non-GAAP"][0],
        ox["Non-GAAP"][1],
        ComparisonType.QOQ,
        basis=Basis.NON_GAAP,
    )

    # ---- Other income and tax ------------------------------------------------------------
    inc = "STATEMENTS OF INCOME"
    col, col_py = "Three Months Ended October 26, 2025", "Three Months Ended October 27, 2024"
    s = "Interest income for the third quarter was $624 million, up from a year ago and sequentially"
    level_claim(
        "c29",
        s,
        Metric.OTHER,
        "Interest income",
        624,
        Scale.MILLION,
        cell(pr, inc, "Interest income", col),
    )
    ii, ii_py = cell(pr, inc, "Interest income", col), cell(pr, inc, "Interest income", col_py)
    assert ii.value > ii_py.value
    drafts.append(
        Draft(
            "c30",
            s,
            dict(
                metric=Metric.OTHER,
                metric_raw="Interest income",
                claim_type=ClaimType.QUALITATIVE,
                value=None,
                direction=Direction.UP,
                comparison=Comparison(type=ComparisonType.YOY, baseline_period=Q3_PY),
            ),
            VerdictStatus.VERIFIED,
            [ii, ii_py],
            ii.value - ii_py.value,
            Unit.USD,
            f"Interest income {ii_py.raw}M a year ago -> {ii.raw}M: up.",
        )
    )
    level_claim(
        "c31",
        "Net other income for the third quarter was $1.4 billion",
        Metric.OTHER,
        "Net other income",
        1.4,
        Scale.BILLION,
        cell(pr, inc, "Other income, net", col),
    )
    tax, pretax = (
        cell(pr, inc, "Income tax expense", col),
        cell(pr, inc, "Income before income tax", col),
    )
    etr = 100 * tax.value / pretax.value
    assert round(etr, 1) == 15.9
    drafts.append(
        Draft(
            "c32",
            "GAAP effective tax rate for the third quarter was 15.9%",
            dict(
                metric=Metric.TAX_RATE,
                metric_raw="GAAP effective tax rate",
                basis=Basis.GAAP,
                value=ClaimValue(kind=ValueKind.LEVEL, number=15.9, unit=Unit.PERCENT),
            ),
            VerdictStatus.VERIFIED,
            [tax, pretax],
            etr,
            Unit.PERCENT,
            f"Income tax expense {tax.raw}M / income before income tax {pretax.raw}M = {etr:.2f}%, rounds to 15.9%.",
        )
    )
    rec = "RECONCILIATION OF GAAP TO NON-GAAP FINANCIAL"
    nopi = cell(pr, rec, "Non-GAAP operating income", col)
    noie = cell(pr, rec, "Non-GAAP total other income, net", col)
    nni = cell(pr, rec, "Non-GAAP net income", col)
    pre = nopi.value + noie.value
    ng_etr = 100 * (pre - nni.value) / pre
    assert round(ng_etr, 1) == 17.1, ng_etr
    drafts.append(
        Draft(
            "c33",
            "Non-GAAP effective tax rate for the third quarter was 17.1%.",
            dict(
                metric=Metric.TAX_RATE,
                metric_raw="Non-GAAP effective tax rate",
                basis=Basis.NON_GAAP,
                value=ClaimValue(kind=ValueKind.LEVEL, number=17.1, unit=Unit.PERCENT),
            ),
            VerdictStatus.VERIFIED,
            [nopi, noie, nni],
            ng_etr,
            Unit.PERCENT,
            f"Non-GAAP pre-tax income = {nopi.raw}M + {noie.raw}M; tax = that minus non-GAAP net income "
            f"{nni.raw}M; rate = {ng_etr:.2f}%, rounds to 17.1%.",
        )
    )

    # ---- Balance sheet and cash flow -----------------------------------------------------
    bs, bcol = "BALANCE SHEETS", "October 26, 2025"
    s = "Cash, cash equivalents and marketable securities were $60.6 billion, up from $38.5 billion a year ago and $56.8 billion a quarter ago."
    level_claim(
        "c34",
        s,
        Metric.OTHER,
        "Cash, cash equivalents and marketable securities",
        60.6,
        Scale.BILLION,
        cell(pr, bs, "Cash, cash equivalents and marketable securities", bcol),
    )
    drafts.append(
        Draft(
            "c35",
            s,
            dict(
                metric=Metric.OTHER,
                metric_raw="Cash, cash equivalents and marketable securities",
                period=Q3_PY,
                value=ClaimValue(
                    kind=ValueKind.LEVEL, number=38.5, unit=Unit.USD, scale=Scale.BILLION
                ),
                comparison=Comparison(type=ComparisonType.YOY, baseline_period=Q3_PY),
            ),
            VerdictStatus.UNVERIFIABLE,
            [],
            None,
            None,
            "The year-ago balance isn't in this quarter's release (its balance sheet compares with the "
            "fiscal year end). V1 sources can't check it; it would need the FY2025 Q3 10-Q.",
        )
    )
    level_claim(
        "c36",
        "Accounts receivable was $33.4 billion",
        Metric.OTHER,
        "Accounts receivable",
        33.4,
        Scale.BILLION,
        cell(pr, bs, "Accounts receivable, net", bcol),
    )
    level_claim(
        "c37",
        "Inventory was $19.8 billion",
        Metric.OTHER,
        "Inventory",
        19.8,
        Scale.BILLION,
        cell(pr, bs, "Inventories", bcol),
    )
    cf = "CASH FLOWS"
    s = "Cash flow from operating activities was $23.8 billion, up from $17.6 billion a year ago and up from $15.4 billion a quarter ago."
    ocf = cell(pr, cf, "Net cash provided by operating activities", col)
    ocf_py = cell(pr, cf, "Net cash provided by operating activities", col_py)
    level_claim(
        "c38",
        s,
        Metric.OPERATING_CASH_FLOW,
        "Cash flow from operating activities",
        23.8,
        Scale.BILLION,
        ocf,
    )
    level_claim(
        "c39",
        s,
        Metric.OPERATING_CASH_FLOW,
        "Cash flow from operating activities",
        17.6,
        Scale.BILLION,
        ocf_py,
        period=Q3_PY,
    )
    q2_ocf = history.quarter(Metric.OPERATING_CASH_FLOW, 2026, 2)
    assert q2_ocf is not None and abs(q2_ocf.value - 15.4e9) <= 0.05e9
    drafts.append(
        Draft(
            "c40",
            s,
            dict(
                metric=Metric.OPERATING_CASH_FLOW,
                metric_raw="Cash flow from operating activities",
                period=Q2,
                value=ClaimValue(
                    kind=ValueKind.LEVEL, number=15.4, unit=Unit.USD, scale=Scale.BILLION
                ),
            ),
            VerdictStatus.VERIFIED,
            [],
            q2_ocf.value,
            Unit.USD,
            f"Not in this release. XBRL: six-month cash flow minus first-quarter cash flow (FY2026 Q2 "
            f"10-Q) = ${q2_ocf.value / 1e6:,.0f}M, rounds to $15.4B.",
        )
    )
    drafts[-1].citations = q2_ocf.citations(data.company.cik)
    buy = cell(pr, cf, "Payments related to repurchases of common stock", col)
    div = cell(pr, cf, "Dividends paid", col)
    total = -(buy.value + div.value)
    s = "We returned $12.7 billion to shareholders in the third quarter through $12.5 billion of share repurchases and $243 million of cash dividends."
    assert abs(total - 12.7e9) <= 0.05e9
    drafts.append(
        Draft(
            "c41",
            s,
            dict(
                metric=Metric.CAPITAL_RETURNED,
                metric_raw="returned to shareholders",
                value=ClaimValue(
                    kind=ValueKind.LEVEL, number=12.7, unit=Unit.USD, scale=Scale.BILLION
                ),
            ),
            VerdictStatus.VERIFIED,
            [buy, div],
            total,
            Unit.USD,
            f"Repurchases {buy.raw}M + dividends {div.raw}M = ${total / 1e6:,.0f}M, rounds to $12.7B.",
        )
    )

    # ---- Outlook (guidance) ---------------------------------------------------------------
    def guide(
        cid: str,
        quote: str,
        metric: Metric,
        raw: str,
        basis: Basis,
        number: float,
        unit: Unit,
        scale: Scale,
        hedge: list[str],
    ) -> None:
        item = next(
            g for g in pr.guidance if g.metric is metric and g.basis is basis and g.target == Q4
        )
        said = number * scale.multiplier
        assert abs(item.midpoint - said) < 1e-6 * max(1.0, said), cid
        drafts.append(
            Draft(
                cid,
                quote,
                dict(
                    metric=metric,
                    metric_raw=raw,
                    basis=basis,
                    claim_type=ClaimType.GUIDANCE,
                    period=Q4,
                    value=ClaimValue(kind=ValueKind.LEVEL, number=number, unit=unit, scale=scale),
                    hedge_words=hedge,
                    approximation=Approximation.APPROX,
                ),
                VerdictStatus.VERIFIED,
                [],
                item.midpoint,
                unit,
                "Matches the Outlook in the same-day press release word for word.",
            )
        )
        drafts[-1].citations = [pr.guidance_citation(item)]

    guide(
        "c42",
        "Revenue is expected to be $65.0 billion, plus or minus 2%.",
        Metric.REVENUE,
        "Revenue",
        Basis.GAAP,
        65.0,
        Unit.USD,
        Scale.BILLION,
        ["plus or minus 2%"],
    )
    s = "GAAP and non-GAAP gross margins are expected to be 74.8% and 75.0%, respectively, plus or minus 50 basis points."
    guide(
        "c43",
        s,
        Metric.GROSS_MARGIN,
        "GAAP gross margins",
        Basis.GAAP,
        74.8,
        Unit.PERCENT,
        Scale.ONE,
        ["plus or minus 50 basis points"],
    )
    guide(
        "c44",
        s,
        Metric.GROSS_MARGIN,
        "non-GAAP gross margins",
        Basis.NON_GAAP,
        75.0,
        Unit.PERCENT,
        Scale.ONE,
        ["plus or minus 50 basis points"],
    )
    s = "GAAP and non-GAAP operating expenses are expected to be approximately $6.7 billion and $5.0 billion, respectively."
    guide(
        "c45",
        s,
        Metric.OPERATING_EXPENSES,
        "GAAP operating expenses",
        Basis.GAAP,
        6.7,
        Unit.USD,
        Scale.BILLION,
        ["approximately"],
    )
    guide(
        "c46",
        s,
        Metric.OPERATING_EXPENSES,
        "non-GAAP operating expenses",
        Basis.NON_GAAP,
        5.0,
        Unit.USD,
        Scale.BILLION,
        ["approximately"],
    )
    s = "GAAP and non-GAAP tax rates are expected to be 17.0%, plus or minus 1%, excluding any discrete items."
    guide(
        "c47",
        s,
        Metric.TAX_RATE,
        "GAAP tax rates",
        Basis.GAAP,
        17.0,
        Unit.PERCENT,
        Scale.ONE,
        ["plus or minus 1%"],
    )

    # ---- assemble ---------------------------------------------------------------------------
    records: list[GoldRecord] = []
    for d in drafts:
        loc = transcript.locate(d.quote)
        assert loc is not None, f"{d.cid}: quote not verbatim in transcript: {d.quote!r}"
        fields = dict(
            claim_id=f"{CALL}-{d.cid}",
            call_id=CALL,
            speaker=speaker,
            source_span=SourceSpan(quote=d.quote, char_start=loc[0], char_end=loc[1]),
            section=Section.PREPARED_REMARKS,
            claim_type=ClaimType.ACTUAL,
            period=Q3,
        )
        fields.update(d.claim)
        claim = Claim(**fields)
        citations = d.citations or [c.citation for c in d.cells]
        verdict = Verdict(
            claim_id=claim.claim_id,
            status=d.status,
            official_value=d.official,
            official_unit=d.unit,
            explanation=d.explanation,
            citations=citations,
        )
        how = how_to_verify(d, citations)
        records.append(
            GoldRecord(gold_id=claim.claim_id, claim=claim, expected=verdict, how_to_verify=how)
        )
    save_gold(OUT, records)
    print(f"wrote {len(records)} draft records to {OUT}")


def how_to_verify(d: Draft, citations: list[Citation]) -> str:
    if d.cells:
        steps = [
            f'In the {c.doc_name}, table "{c.table}", row "{c.row}", column "{c.column}": {c.raw}'
            for c in d.cells
        ]
    elif citations:
        steps = [f"See {c.document_url} ({c.locator.kind} citation)" for c in citations]
    else:
        steps = ["No official source in V1's set (see explanation)."]
    return " | ".join([*steps, f"Then: {d.explanation}"])


if __name__ == "__main__":
    main()
