"""Render gold records as a Markdown review sheet a person can check by hand.

Each claim gets: the quote, what we think it says (in plain words), the verdict we expect,
and step-by-step instructions to find the official number in the SEC filing.
"""

from __future__ import annotations

from spincheck.evaluation.gold import GoldRecord
from spincheck.schema import (
    Approximation,
    Citation,
    Claim,
    ClaimType,
    ComparisonType,
    FiscalPeriod,
    Unit,
    ValueKind,
)
from spincheck.schema.verdict import TableLocator, TextLocator, XbrlLocator

PRIMER = """\
## How to review

For each claim below:

1. Read the **quote**. Is it really one checkable fact? (If not, mark it *reject*.)
2. Read **What we think it says**. Does it match the quote: right metric, period,
   number, comparison? (If not, mark it *correct* and say what is wrong.)
3. Follow **Check it** to find the official number yourself, and decide whether the
   **Expected verdict** is right.
4. Tick one box. If anything is wrong, write a short note. I'll apply your marks to the
   JSONL file (`review` → `verified` / `corrected` / `rejected`).

Tips:
- Links open the exact SEC document. On a phone, use your browser's *Find in page*.
- Press-release tables are in **millions of dollars** unless the table says otherwise,
  so `$57,006` means $57.006 billion.
- "Rounds to" uses normal rounding to the precision the speaker used: 62.49% said as
  "62%" is fine; said as "63%" it would be a rounding-up flag.
- **Y/Y** (year over year) compares with the same quarter last year; **Q/Q** (sequential)
  compares with the previous quarter.
- **GAAP** is the official accounting standard; **non-GAAP** is the company's adjusted
  version (usually leaving out stock pay and acquisition costs). Always check which one
  the speaker meant.
- **Guidance** is the company's forecast for next quarter; we check that the call
  repeats the forecast printed in the same-day press release ("Outlook" section).
"""


def _period(p: FiscalPeriod | None) -> str:
    if p is None:
        return "?"
    if p.fiscal_quarter is None:
        return f"FY{p.fiscal_year}"
    return f"Q{p.fiscal_quarter} FY{p.fiscal_year}"


def _number(claim: Claim) -> str:
    v = claim.value
    if v is None:
        return ""
    n = f"{v.number:g}"
    unit = v.unit
    scale = "" if v.scale.value == "one" else f" {v.scale.value}"
    if unit is Unit.USD:
        return f"${n}{scale}"
    if unit is Unit.USD_PER_SHARE:
        return f"${n} per share"
    if unit is Unit.PERCENTAGE_POINTS:
        return f"{n} percentage points"
    if unit is Unit.PERCENT:
        return f"{n}%"
    return f"{n}{scale}"


def describe_claim(claim: Claim) -> str:
    """One plain-English sentence for what the structured claim says."""
    what = claim.metric_raw
    if claim.segment:
        what += f" [segment: {claim.segment}]"
    if claim.basis.value != "unspecified":
        what += " (GAAP)" if claim.basis.value == "gaap" else " (non-GAAP)"
    when = _period(claim.period)
    v = claim.value
    hedge = ""
    if claim.approximation is not Approximation.EXACT:
        hedge = f", hedged: {', '.join(repr(h) for h in claim.hedge_words) or 'approximate'}"
    if claim.claim_type is ClaimType.GUIDANCE:
        if claim.guidance_range is not None:
            g = claim.guidance_range
            sc = "" if g.scale.value == "one" else f" {g.scale.value}"
            if g.unit is Unit.PERCENT:
                lo, hi = f"{g.low:g}%", f"{g.high:g}%"
            elif g.unit is Unit.USD:
                lo, hi = f"${g.low:g}{sc}", f"${g.high:g}{sc}"
            else:
                lo, hi = f"{g.low:g}{sc}", f"{g.high:g}{sc}"
            return f"Forecast: {what} for {when} between {lo} and {hi}{hedge}."
        return f"Forecast: {what} for {when} of {_number(claim)}{hedge}."
    cmp = claim.comparison
    if cmp.type is ComparisonType.VS_RECORD:
        return f"{what} in {when} was a record (highest of any quarter so far){hedge}."
    if v is not None and v.kind in (
        ValueKind.CHANGE_PCT,
        ValueKind.CHANGE_ABS,
        ValueKind.CHANGE_PP,
    ):
        word = {"up": "rose", "down": "fell", "flat": "was flat"}.get(
            claim.direction.value if claim.direction else "", "changed"
        )
        vs = {
            ComparisonType.YOY: "year over year",
            ComparisonType.QOQ: "quarter over quarter",
        }.get(cmp.type, cmp.type.value)
        base = f" (vs {_period(cmp.baseline_period)})" if cmp.baseline_period else ""
        return f"{what} {word} {_number(claim)} {vs}{base} in {when}{hedge}."
    return f"{what} in {when} was {_number(claim)}{hedge}."


def _check_steps(c: Citation) -> list[str]:
    loc = c.locator
    doc = f"[{c.form} filed {c.filed}]({c.document_url})"
    if isinstance(loc, TableLocator):
        return [
            f"Open {doc}.",
            f'Find the table **"{loc.table_title}"** (find in page: `{loc.row_label}`).',
            f'Row **"{loc.row_label}"**, column **"{loc.column_label}"**.',
        ]
    if isinstance(loc, TextLocator):
        quote = loc.quote.lstrip("\u2022\u00b7-* ")[:90]
        return [f"Open {doc}.", f'Find in page: "{quote}"']
    assert isinstance(loc, XbrlLocator)
    span = f"{loc.period_start} to {loc.period_end}" if loc.period_start else f"{loc.period_end}"
    index = c.document_url
    return [
        f"Open the filing index [{c.form} filed {c.filed}]({index}) and click the main "
        f"{c.form} document.",
        f"Find the cash flow / income statement line for `{loc.concept}` covering {span} "
        "(XBRL: the machine-readable tag behind that line).",
    ]


def render_record(r: GoldRecord) -> str:
    c = r.claim
    e = r.expected
    short_id = r.gold_id.rsplit("-", 1)[-1]
    flags = f" — spin flags: {', '.join(f.value for f in e.flags)}" if e.flags else ""
    lines = [
        f"### {short_id} · {c.metric_raw} · {_period(c.period)}"
        + (" · SYNTHETIC" if r.synthetic else ""),
        "",
        f"> {c.source_span.quote}",
        "",
        f"**What we think it says:** {describe_claim(c)}",
        "",
        f"**Expected verdict:** `{e.status.value}`{flags}. {e.explanation}",
        "",
    ]
    if e.citations:
        lines.append("**Check it:**")
        seen: set[str] = set()
        for i, cit in enumerate(e.citations, 1):
            steps = _check_steps(cit)
            if cit.document_url in seen and steps[0].startswith("Open "):
                steps = ["Same document.", *steps[1:]]
            seen.add(cit.document_url)
            lines.append(f"{i}. " + " ".join(steps))
    else:
        lines.append("**Check it:** no official source in V1's data set; confirm that's right.")
    lines += [
        "",
        "- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)",
        "",
    ]
    return "\n".join(lines)


def render_sheet(title: str, records: list[GoldRecord], intro: str = "") -> str:
    counts: dict[str, int] = {}
    for r in records:
        counts[r.expected.status.value] = counts.get(r.expected.status.value, 0) + 1
    summary = ", ".join(f"{n} {s}" for s, n in sorted(counts.items()))
    parts = [f"# Review sheet: {title}", "", f"{len(records)} claims ({summary}).", ""]
    if intro:
        parts += [intro, ""]
    parts += [PRIMER, "## Claims", ""]
    parts += [render_record(r) for r in records]
    return "\n".join(parts)
