"""The post-call report: what was said, what the filings say, and where to look.

Spin and errors come first; the full claim table and method notes follow. Every number in
the report links to the exact place in an SEC filing it came from.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from spincheck.resolve.context import CallContext
from spincheck.schema import Citation, Claim, FiscalPeriod, SourceType, Unit, Verdict, VerdictStatus
from spincheck.schema.verdict import TableLocator, TextLocator, XbrlLocator

DISCLAIMER = (
    "SpinCheck compares what executives said with the company's SEC filings. It does not "
    "predict stock prices and is not investment advice."
)

FLAG_NAMES = {
    "rounding_up": "Rounded up",
    "non_gaap_gap": "Adjusted number presented as if official",
    "cherry_picked_comparison": "Cherry-picked comparison",
    "guidance_cut": "Quiet guidance cut",
}

FLAG_HELP = {
    "rounding_up": "The number said is higher than the official figure rounds to.",
    "non_gaap_gap": (
        "The number matches the company's adjusted (non-GAAP) figure, which looks better than "
        "the official (GAAP) one, and wasn't labeled as adjusted."
    ),
    "cherry_picked_comparison": (
        "Only the flattering comparison was given; the other standard comparison went the "
        "opposite way."
    ),
    "guidance_cut": "The new forecast is lower than the previous one, and that wasn't mentioned.",
}

STATUS_NAMES = {
    VerdictStatus.VERIFIED: "Verified",
    VerdictStatus.MISLEADING: "Misleading",
    VerdictStatus.FALSE: "False",
    VerdictStatus.UNVERIFIABLE: "Couldn't verify",
    VerdictStatus.NOT_CHECKABLE: "Not checkable",
}


@dataclass(frozen=True)
class CheckedClaim:
    claim: Claim
    verdict: Verdict
    synthetic: bool = False


def fmt_value(value: float, unit: Unit) -> str:
    if unit is Unit.USD:
        if abs(value) >= 1e9:
            return f"${value / 1e9:,.2f}B"
        return f"${value / 1e6:,.0f}M"
    if unit is Unit.USD_PER_SHARE:
        return f"${value:.2f}"
    if unit is Unit.PERCENTAGE_POINTS:
        return f"{value:+.1f} pts"
    if unit is Unit.PERCENT:
        return f"{value:.1f}%"
    return f"{value:g}"


def _short_title(title: str) -> str:
    parts = [
        p.strip()
        for p in title.split("/")
        if p.strip() and not p.strip().startswith("(") and "CORPORATION" not in p.upper()
    ]
    return " / ".join(parts[:2]).title() if parts and parts[0].isupper() else " / ".join(parts[:2])


_SOURCE_NAMES = {
    SourceType.PRESS_RELEASE: "Press release",
    SourceType.CFO_COMMENTARY: "CFO commentary",
    SourceType.XBRL: "XBRL",
}


def citation_source(c: Citation) -> str:
    return f"{_SOURCE_NAMES.get(c.source_type, c.source_type.value)} ({c.form}, filed {c.filed})"


def citation_place(c: Citation) -> str:
    loc = c.locator
    if isinstance(loc, TableLocator):
        return (
            f'table "{_short_title(loc.table_title)}", row "{loc.row_label}", '
            f'column "{loc.column_label}"'
        )
    if isinstance(loc, TextLocator):
        return f'"{loc.quote.lstrip(chr(0x2022)).strip()[:80]}"'
    assert isinstance(loc, XbrlLocator)
    span = f"{loc.period_start} to {loc.period_end}" if loc.period_start else str(loc.period_end)
    return f"`{loc.concept}`, {span}"


def citation_text(c: Citation) -> str:
    """'Press release (8-K, 2025-11-19): "Summary / GAAP", row "Revenue", column "Q3 FY26"'."""
    return f"[{citation_source(c)}]({c.document_url}): {citation_place(c)}"


Resolves = dict[tuple[str, int], bool]  # (claim_id, citation index) -> found in the filing


def _sources(v: Verdict, resolves: Resolves) -> list[str]:
    out = []
    for i, c in enumerate(v.citations):
        ok = resolves.get((v.claim_id, i), True)
        mark = "" if ok else " **(citation did not resolve)**"
        out.append(f"  - {citation_text(c)}{mark}")
    return out


def _speaker(claim: Claim) -> str:
    s = claim.speaker
    return f"{s.name} ({s.role})" if s.role else s.name


def _official(v: Verdict) -> str:
    if v.official_value is None or v.official_unit is None:
        return ""
    return fmt_value(v.official_value, v.official_unit)


def _company_line(ctx: CallContext) -> str:
    c = ctx.company
    return f"{c.name} ({c.ticker})"


def render_report(
    ctx: CallContext,
    checked: list[CheckedClaim],
    *,
    claims_source: str,
    transcript_source: str,
    resolves: Resolves | None = None,
) -> str:
    """`resolves`: whether each citation was found in its filing (see citations.py)."""
    resolves = resolves or {}
    assert ctx.period.fiscal_quarter is not None
    quarter = f"Q{ctx.period.fiscal_quarter} FY{ctx.period.fiscal_year}"
    statuses = Counter(cc.verdict.status for cc in checked)
    flags = Counter(f.value for cc in checked for f in cc.verdict.flags)
    n_cites = sum(len(cc.verdict.citations) for cc in checked)
    bad_cites = sum(1 for ok in resolves.values() if not ok)

    lines = [
        f"# SpinCheck: {_company_line(ctx)} {quarter} earnings call",
        "",
        f"Call date: {ctx.call_date} · Transcript: {transcript_source} · Claims: {claims_source}",
        "",
        f"> {DISCLAIMER}",
        "",
        "## Summary",
        "",
        f"{len(checked)} claims checked: "
        + ", ".join(
            f"{statuses[s]} {STATUS_NAMES[s].lower()}" for s in VerdictStatus if statuses[s]
        )
        + ".",
        "",
    ]
    if flags:
        lines.append("Spin found:")
        lines += [f"- {FLAG_NAMES[f]}: {n}" for f, n in flags.most_common()]
    else:
        lines.append("No spin found.")
    lines += [
        "",
        f"Citations: {n_cites - bad_cites} of {n_cites} point to a real place in a filing"
        + (" (all checked)." if resolves else " (not checked)."),
        "",
    ]
    if any(cc.synthetic for cc in checked):
        lines += [
            "**Includes synthetic test sentences** (marked *synthetic*): written by the "
            "SpinCheck project to test the spin rules, checked against real filings. Nobody "
            "said them on the call.",
            "",
        ]

    # ---- spin and errors first --------------------------------------------------------
    serious = [
        cc for cc in checked if cc.verdict.status in (VerdictStatus.MISLEADING, VerdictStatus.FALSE)
    ]
    lines += ["## Read these first", ""]
    if not serious:
        lines += ["Nothing misleading or false was found.", ""]
    for i, cc in enumerate(serious, 1):
        v = cc.verdict
        label = STATUS_NAMES[v.status]
        if v.flags:
            label += ": " + ", ".join(FLAG_NAMES[f.value].lower() for f in v.flags)
        lines += [
            f"### {i}. {label}" + (" *(synthetic)*" if cc.synthetic else ""),
            "",
            f"> {cc.claim.source_span.quote}",
            ">",
            f"> {_speaker(cc.claim)}, {cc.claim.section.value.replace('_', ' ')}",
            "",
        ]
        for f in v.flags:
            lines.append(f"*{FLAG_NAMES[f.value]}*: {FLAG_HELP[f.value]}")
            lines.append("")
        lines += [f"**What the filings say:** {v.explanation}", "", "Sources:"]
        lines += _sources(v, resolves)
        lines.append("")

    # ---- guidance context ---------------------------------------------------------------
    lines += _guidance_section(ctx)

    # ---- every claim --------------------------------------------------------------------
    lines += [
        "## Every claim",
        "",
        "| # | What was said | Verdict | Official figure | Source |",
        "|---|---|---|---|---|",
    ]
    for i, cc in enumerate(checked, 1):
        v = cc.verdict
        quote = cc.claim.source_span.quote.replace("|", "/")
        if len(quote) > 110:
            quote = quote[:107] + "..."
        what = f"{cc.claim.metric_raw}: {quote}"
        verdict = STATUS_NAMES[v.status] + ("".join(f" ({f.value})" for f in v.flags))
        src = ""
        if v.citations:
            first = v.citations[0]
            src = f"[{_SOURCE_NAMES.get(first.source_type, 'filing')}]({first.document_url})"
        lines.append(f"| {i} | {what} | {verdict} | {_official(v)} | {src} |")
    lines.append("")

    unchecked = [
        cc
        for cc in checked
        if cc.verdict.status in (VerdictStatus.UNVERIFIABLE, VerdictStatus.NOT_CHECKABLE)
    ]
    if unchecked:
        lines += ["## Couldn't check", ""]
        lines += [f"- {cc.claim.source_span.quote} {cc.verdict.explanation}" for cc in unchecked]
        lines.append("")

    lines += [
        "## How this was checked",
        "",
        "Each claim is a single fact taken from the transcript. Code (not AI) looks up the "
        "official number in what was public on the call date: the same-day press release and "
        "CFO commentary, earlier releases, and XBRL data from 10-Q and 10-K filings. A number "
        'is checked at the precision it was said ("$57.0 billion" must be within $0.05B). '
        "Spin rules and their thresholds are documented in DECISIONS.md (D-039 to D-045).",
        "",
        "GAAP is the official accounting standard; non-GAAP is the company's adjusted version. "
        "Y/Y compares with the same quarter a year earlier; Q/Q (sequential) with the quarter "
        "before.",
        "",
    ]
    return "\n".join(lines)


def _guidance_section(ctx: CallContext) -> list[str]:
    outcomes = [
        o for o in ctx.guidance.outcomes(ctx.releases) if o.record.item.target == ctx.period
    ]
    lines: list[str] = []
    if outcomes:
        lines += [
            "## Last quarter's outlook vs. this quarter's results",
            "",
            "| Metric | Basis | Forecast | Actual | Result |",
            "|---|---|---|---|---|",
        ]
        for o in outcomes:
            g = o.record.item
            guided = (
                f"{fmt_value(g.low, g.unit)} to {fmt_value(g.high, g.unit)}"
                if g.low != g.high
                else f"about {fmt_value(g.midpoint, g.unit)}"
            )
            actual = fmt_value(o.actual, g.unit) if o.actual is not None else "n/a"
            lines.append(
                f"| {g.metric.value.replace('_', ' ')} | {_basis(g.basis.value)} | "
                f"[{guided}]({o.record.citation.document_url}) | {actual} | {o.position} |"
            )
        lines.append("")
    steps = [
        s
        for s in ctx.guidance.steps()
        if s.current.issued_in == ctx.period and s.current.item.target.fiscal_quarter is not None
    ]
    if steps:
        lines += [
            "## New outlook vs. the previous one",
            "",
            "| Metric | Basis | Previous forecast | New forecast | Change |",
            "|---|---|---|---|---|",
        ]
        for s in steps:
            p, c = s.previous.item, s.current.item
            change = (
                f"{s.midpoint_change:+.1f} pts"
                if c.unit is Unit.PERCENT
                else f"{s.midpoint_change:+.1f}%"
            )
            lines.append(
                f"| {c.metric.value.replace('_', ' ')} | {_basis(c.basis.value)} | "
                f"{fmt_value(p.midpoint, p.unit)} for {_period(p.target)} | "
                f"{fmt_value(c.midpoint, c.unit)} for {_period(c.target)} | "
                f"{change} |"
            )
        lines.append("")
    return lines


def _period(p: FiscalPeriod) -> str:
    return f"Q{p.fiscal_quarter} FY{p.fiscal_year}" if p.fiscal_quarter else f"FY{p.fiscal_year}"


def _basis(b: str) -> str:
    return {"gaap": "GAAP", "non_gaap": "non-GAAP"}.get(b, b)
