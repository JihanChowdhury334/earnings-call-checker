"""Stage 10: the report, and the check that every citation points at a real place."""

from __future__ import annotations

from functools import cache
from pathlib import Path

from spincheck.evaluation.gold import load_gold, synthetic_transcript
from spincheck.report import ClaimInput, Report, build_report
from spincheck.report.citations import citation_resolves
from spincheck.resolve import CallContext
from spincheck.schema import Citation, Metric, VerdictStatus
from spincheck.schema.verdict import TableLocator, TextLocator, XbrlLocator
from spincheck.transcript import transcript_from_cfo_commentary
from tests.helpers import call_context, release

ROOT = Path(__file__).resolve().parents[3]


@cache
def report_q3() -> tuple[CallContext, Report]:
    ctx = call_context("NVDA", 2026, 3)
    t = transcript_from_cfo_commentary(release("NVDA", 2026, 3, "EX-99.2"), 2026, 3)
    inputs = [ClaimInput(r.claim, t) for r in load_gold(ROOT / "eval/gold/NVDA-FY2026-Q3.jsonl")]
    inputs += [
        ClaimInput(r.claim, synthetic_transcript(r, ctx.company, ROOT), synthetic=True)
        for r in load_gold(ROOT / "eval/gold/NVDA-synthetic.jsonl")
        if r.claim.call_id == "NVDA-FY2026-Q3"
    ]
    return ctx, build_report(ctx, inputs, claims_source="gold", transcript_source="CFO commentary")


class TestReport:
    def test_every_citation_resolves(self) -> None:
        _, report = report_q3()
        assert len(report.resolves) > 70
        assert report.unresolved_citations == 0

    def test_spin_comes_first_and_is_labeled_synthetic(self) -> None:
        _, report = report_q3()
        md = report.markdown
        first = md.index("## Read these first")
        assert md.index("Rounded up", first) < md.index("## Every claim")
        assert md.count("*(synthetic)*") == 3  # s01, s02, s03; s04 is a verified control
        assert "does not predict stock prices" in md

    def test_guidance_context(self) -> None:
        _, report = report_q3()
        md = report.markdown
        assert "## Last quarter's outlook vs. this quarter's results" in md
        assert "| revenue | GAAP | [$52.92B to $55.08B]" in md
        assert (
            "| gross margin | GAAP | 73.3% for Q3 FY2026 | 74.8% for Q4 FY2026 | +1.5 pts |" in md
        )

    def test_every_claim_listed(self) -> None:
        _, report = report_q3()
        assert len(report.checked) == 51
        rows = [
            ln for ln in report.markdown.splitlines() if ln.startswith("| ") and ln[2].isdigit()
        ]
        assert len(rows) == 51
        assert sum(cc.verdict.status is VerdictStatus.FALSE for cc in report.checked) == 1


class TestCitationCheck:
    def first(self, kind: str) -> Citation:
        _, report = report_q3()
        return next(
            c for cc in report.checked for c in cc.verdict.citations if c.locator.kind == kind
        )

    def test_tampered_table_cell_fails(self) -> None:
        ctx, _ = report_q3()
        c = self.first("table")
        assert citation_resolves(c, ctx)
        assert isinstance(c.locator, TableLocator)
        bad = c.model_copy(update={"locator": c.locator.model_copy(update={"row_label": "Vibes"})})
        assert not citation_resolves(bad, ctx)

    def test_shifted_text_fails(self) -> None:
        ctx, _ = report_q3()
        c = self.first("text")
        assert isinstance(c.locator, TextLocator)
        loc = c.locator.model_copy(
            update={"char_start": c.locator.char_start + 1, "char_end": c.locator.char_end + 1}
        )
        assert not citation_resolves(c.model_copy(update={"locator": loc}), ctx)

    def test_xbrl_fact_must_exist_in_that_filing(self) -> None:
        ctx, _ = report_q3()
        assert ctx.xbrl is not None
        value = ctx.xbrl.quarter(Metric.REVENUE, 2026, 2)
        assert value is not None
        c = value.citations(ctx.company.cik)[0]
        assert isinstance(c.locator, XbrlLocator)
        assert citation_resolves(c, ctx)
        assert not citation_resolves(
            c.model_copy(update={"accession_number": "0001045810-99-000001"}), ctx
        )
