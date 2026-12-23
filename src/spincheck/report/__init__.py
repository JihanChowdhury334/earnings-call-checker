"""Stage 10: the post-call report."""

from __future__ import annotations

from dataclasses import dataclass

from spincheck.report.citations import citation_resolves
from spincheck.report.markdown import CheckedClaim, Resolves, render_report
from spincheck.resolve import CallContext, resolve
from spincheck.schema import Claim
from spincheck.transcript import Transcript


@dataclass(frozen=True)
class ClaimInput:
    claim: Claim
    transcript: Transcript | None  # where the claim's offsets point
    synthetic: bool = False


@dataclass(frozen=True)
class Report:
    markdown: str
    checked: list[CheckedClaim]
    resolves: Resolves

    @property
    def unresolved_citations(self) -> int:
        return sum(1 for ok in self.resolves.values() if not ok)


def build_report(
    ctx: CallContext, inputs: list[ClaimInput], *, claims_source: str, transcript_source: str
) -> Report:
    checked = [
        CheckedClaim(i.claim, resolve(i.claim, ctx, i.transcript), i.synthetic) for i in inputs
    ]
    resolves: Resolves = {
        (cc.verdict.claim_id, n): citation_resolves(c, ctx)
        for cc in checked
        for n, c in enumerate(cc.verdict.citations)
    }
    md = render_report(
        ctx,
        checked,
        claims_source=claims_source,
        transcript_source=transcript_source,
        resolves=resolves,
    )
    return Report(md, checked, resolves)


__all__ = ["ClaimInput", "Report", "build_report"]
