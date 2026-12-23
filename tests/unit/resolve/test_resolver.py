"""Stage 9: the resolver against the gold set, plus variants the gold set doesn't cover."""

from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import Any

import pytest

from spincheck.companies import get_company
from spincheck.evaluation.gold import GoldRecord, load_gold, synthetic_transcript
from spincheck.evaluation.score import score
from spincheck.resolve import resolve
from spincheck.resolve.resolver import surroundings
from spincheck.schema import Claim, SpinFlag, Verdict, VerdictStatus
from spincheck.transcript import Transcript, parse_call_id, transcript_from_cfo_commentary
from tests.helpers import call_context, release

ROOT = Path(__file__).resolve().parents[3]
GOLD = [ROOT / "eval/gold/NVDA-FY2026-Q3.jsonl", ROOT / "eval/gold/NVDA-synthetic.jsonl"]


@cache
def cfo_transcript() -> Transcript:
    return transcript_from_cfo_commentary(release("NVDA", 2026, 3, "EX-99.2"), 2026, 3)


@cache
def gold() -> dict[str, GoldRecord]:
    return {r.gold_id: r for f in GOLD for r in load_gold(f)}


def run(rec: GoldRecord) -> Verdict:
    _, p = parse_call_id(rec.claim.call_id)
    assert p.fiscal_quarter is not None
    ctx = call_context("NVDA", p.fiscal_year, p.fiscal_quarter)
    t = synthetic_transcript(rec, ctx.company, ROOT) if rec.synthetic else cfo_transcript()
    return resolve(rec.claim, ctx, t)


def variant(gold_id: str, quote: str | None = None, **changes: Any) -> Claim:
    """A gold claim with some fields changed, e.g. a different number or quote."""
    data = gold()[gold_id].claim.model_dump()
    if quote is not None:
        data["source_span"] = {"quote": quote, "char_start": 0, "char_end": len(quote)}
    for key, value in changes.items():
        if isinstance(value, dict) and isinstance(data.get(key), dict):
            data[key] = {**data[key], **value}
        else:
            data[key] = value
    return Claim.model_validate(data)


def check(claim: Claim, fy: int = 2026, fq: int = 3) -> Verdict:
    return resolve(claim, call_context("NVDA", fy, fq))


class TestGoldAgreement:
    def test_every_gold_claim_resolves_to_its_label(self) -> None:
        report = score(list(gold().values()), run)
        assert report.mismatches == [], report.markdown("mismatches")

    def test_every_verdict_with_a_finding_is_cited(self) -> None:
        for rec in gold().values():
            v = run(rec)
            if v.status in (VerdictStatus.VERIFIED, VerdictStatus.MISLEADING, VerdictStatus.FALSE):
                assert v.citations and v.rule_ids, rec.gold_id


class TestLevels:
    @pytest.mark.parametrize(
        ("said", "status", "flags"),
        [
            ("57.0", VerdictStatus.VERIFIED, []),
            ("57", VerdictStatus.VERIFIED, []),
            ("56.9", VerdictStatus.VERIFIED, []),  # rounded down: cautious, not spin
            ("57.1", VerdictStatus.MISLEADING, [SpinFlag.ROUNDING_UP]),
            ("57.3", VerdictStatus.FALSE, []),
            ("58", VerdictStatus.MISLEADING, [SpinFlag.ROUNDING_UP]),
            ("59", VerdictStatus.FALSE, []),
        ],
    )
    def test_revenue_precision(
        self, said: str, status: VerdictStatus, flags: list[SpinFlag]
    ) -> None:
        claim = variant(
            "NVDA-FY2026-Q3-c01",
            quote=f"Revenue was ${said} billion.",
            value={"number": float(said)},
        )
        v = check(claim)
        assert (v.status, v.flags) == (status, flags), v.explanation

    def test_labeled_non_gaap_is_fine(self) -> None:
        claim = variant("NVDA-FY2026-Q3-s03", basis="non_gaap", metric_raw="Non-GAAP opex")
        v = resolve(claim, call_context("NVDA", 2026, 3))
        assert (v.status, v.flags) == (VerdictStatus.VERIFIED, [])

    def test_unknown_item_is_unverifiable(self) -> None:
        claim = variant(
            "NVDA-FY2026-Q3-c37",
            quote="Widget backlog was $19.8 billion.",
            metric_raw="Widget backlog",
        )
        assert check(claim).status is VerdictStatus.UNVERIFIABLE

    def test_balance_sheet_row_not_cash_flow_change(self) -> None:
        # "Accounts receivable" also appears in the cash flow statement, as a change.
        v = run(gold()["NVDA-FY2026-Q3-c36"])
        assert v.official_value == pytest.approx(33_391e6)


class TestChanges:
    def test_direction_contradicted(self) -> None:
        claim = variant(
            "NVDA-FY2026-Q3-c20",
            quote="Automotive revenue decreased sequentially.",
            value=None,
            claim_type="qualitative",
            direction="down",
        )
        v = check(claim)
        assert v.status is VerdictStatus.FALSE

    def test_cherry_pick_needs_context_to_clear(self) -> None:
        # "Gross margins increased sequentially" is fine because the previous sentence says they
        # fell from a year ago. Without that context, it's flagged.
        rec = gold()["NVDA-FY2026-Q3-c23"]
        assert "year ago" in surroundings(rec.claim, cfo_transcript())
        assert run(rec).flags == []
        v = check(rec.claim)
        assert v.flags == [SpinFlag.CHERRY_PICKED_COMPARISON]
        assert v.status is VerdictStatus.MISLEADING

    def test_small_opposite_move_is_not_cherry_picking(self) -> None:
        # Gaming fell 0.5% sequentially: below the 2% threshold (D-039).
        v = check(gold()["NVDA-FY2026-Q3-s04"].claim)
        assert v.flags == []


class TestRecords:
    def test_false_record(self) -> None:
        # Gaming was higher in Q2 FY26 ($4,287M) than Q3 FY26 ($4,265M).
        claim = variant(
            "NVDA-FY2026-Q3-c08",
            quote="Gaming revenue was a record.",
            segment="gaming",
            metric_raw="Gaming revenue",
        )
        v = check(claim)
        assert v.status is VerdictStatus.FALSE
        assert "4,287" in v.explanation


class TestGuidance:
    def test_wrong_outlook_number(self) -> None:
        claim = variant(
            "NVDA-FY2026-Q3-c42",
            quote="Revenue is expected to be $70.0 billion, plus or minus 2%.",
            value={"number": 70.0},
        )
        assert check(claim).status is VerdictStatus.FALSE

    def test_acknowledged_cut_is_not_flagged(self) -> None:
        claim = variant(
            "NVDA-FY2027-Q3-s06",
            quote="Gross margins are expected to be lower, between 71% and 72%.",
        )
        v = check(claim, 2027, 3)
        assert (v.status, v.flags) == (VerdictStatus.VERIFIED, [])

    def test_unacknowledged_cut_cites_both_outlooks(self) -> None:
        v = run(gold()["NVDA-FY2027-Q3-s06"])
        assert v.flags == [SpinFlag.GUIDANCE_CUT]
        urls = {c.document_url.rsplit("/", 1)[-1] for c in v.citations}
        assert urls == {"q3fy27pr.htm", "q2fy27pr.htm"}

    def test_no_outlook_for_metric(self) -> None:
        claim = variant("NVDA-FY2026-Q3-c42", metric="net_income", metric_raw="Net income")
        assert check(claim).status is VerdictStatus.UNVERIFIABLE


class TestContext:
    def test_nothing_filed_after_the_call_is_used(self) -> None:
        ctx = call_context("NVDA", 2026, 3)
        assert all(d.filing.filed <= ctx.call_date for d in ctx.documents)
        assert {d.doc_type for d in ctx.same_day} == {"EX-99.1", "EX-99.2"}
        assert ctx.xbrl is not None and ctx.xbrl.as_of == ctx.call_date

    def test_synthetic_transcript_quotes(self) -> None:
        rec = gold()["NVDA-FY2026-Q2-s05"]
        t = synthetic_transcript(rec, get_company("NVDA"), ROOT)
        assert surroundings(rec.claim, t) == rec.claim.source_span.quote


class TestFoundOnRealFilings:
    """Regressions from running the pipeline on every NVIDIA quarter (F-016 to F-019)."""

    def test_percent_not_read_at_the_precision_of_a_dollar_amount(self) -> None:
        quote = (
            "Networking revenue was $3.0 billion, down 9% from a year ago and down 3% sequentially."
        )
        claim = variant(
            "NVDA-FY2026-Q3-c14",
            quote,
            value={"number": -3.0},
            direction="down",
            period={"fiscal_year": 2025, "fiscal_quarter": 4},
            comparison={"baseline_period": {"fiscal_year": 2025, "fiscal_quarter": 3}},
        )
        assert check(claim, 2025, 4).status is VerdictStatus.VERIFIED  # really -3.29%

    def test_table_without_a_scale_is_not_used(self) -> None:
        claim = variant(
            "NVDA-FY2026-Q3-c41",
            "We utilized cash of $7.8 billion towards shareholder returns",
            value={"number": 7.8},
            period={"fiscal_year": 2025, "fiscal_quarter": 1},
        )
        assert check(claim, 2025, 1).status is VerdictStatus.UNVERIFIABLE

    def test_move_hidden_by_rounding_is_not_false(self) -> None:
        claim = variant(
            "NVDA-FY2026-Q3-c22",
            "non-GAAP gross margins increased from a year ago",
            direction="up",
            period={"fiscal_year": 2025, "fiscal_quarter": 3},
            comparison={"baseline_period": {"fiscal_year": 2024, "fiscal_quarter": 3}},
        )
        verdict = check(claim, 2025, 3)  # both print as 75.0%
        assert verdict.status is VerdictStatus.UNVERIFIABLE
        assert "R-DIRECTION-WITHIN-ROUNDING" in verdict.rule_ids

    def test_record_fiscal_year_does_not_crash(self) -> None:
        claim = variant(
            "NVDA-FY2026-Q3-c04",
            "Fiscal year revenue was a record",
            period={"fiscal_year": 2026, "fiscal_quarter": None, "span": "annual"},
        )
        assert check(claim, 2026, 4).status is VerdictStatus.UNVERIFIABLE

    def test_gain_printed_in_parentheses_is_not_false(self) -> None:
        claim = variant(
            "NVDA-FY2026-Q3-c34",
            "Net gains from equity securities were $727 million",
            metric="other",
            metric_raw="Gains from non-marketable equity securities and publicly-held equity securities, net",
            segment=None,
            basis="unspecified",
            value={"kind": "level", "number": 727.0, "unit": "usd", "scale": "million"},
            comparison={"type": "none", "baseline_period": None},
            period={"fiscal_year": 2025, "fiscal_quarter": 4},
        )
        verdict = check(claim, 2025, 4)
        assert verdict.status is VerdictStatus.UNVERIFIABLE
        assert "R-LEVEL-SIGN" in verdict.rule_ids
