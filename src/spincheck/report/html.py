"""The interactive report: the transcript with every checked sentence highlighted.

One self-contained HTML file. Python prepares the data; the page only displays it.
"""

from __future__ import annotations

import json
from importlib.resources import files
from typing import Any

from spincheck.report.markdown import (
    DISCLAIMER,
    FLAG_HELP,
    FLAG_NAMES,
    STATUS_NAMES,
    CheckedClaim,
    citation_place,
    citation_source,
    fmt_value,
)
from spincheck.resolve import CallContext
from spincheck.transcript import Transcript


def call_data(ctx: CallContext, t: Transcript, checked: list[CheckedClaim]) -> dict[str, Any]:
    """Everything the page shows for one call."""
    claims = []
    for cc in checked:
        v, span = cc.verdict, cc.claim.source_span
        official = (
            fmt_value(v.official_value, v.official_unit)
            if v.official_value is not None and v.official_unit is not None
            else ""
        )
        claims.append(
            {
                "start": span.char_start,
                "end": span.char_end,
                "what": _describe(cc),
                "status": v.status.value,
                "flags": [f.value for f in v.flags],
                "official": official,
                "why": v.explanation,
                "sources": [
                    {
                        "name": citation_source(c),
                        "url": c.document_url,
                        "place": citation_place(c).replace("`", ""),
                    }
                    for c in v.citations
                ],
            }
        )
    return {
        "id": t.call_id,
        "label": f"Q{ctx.period.fiscal_quarter} FY{ctx.period.fiscal_year}",
        "date": f"{ctx.call_date:%B} {ctx.call_date.day}, {ctx.call_date.year}",
        "url": t.source.reference,
        "text": t.text,
        "claims": claims,
    }


def _describe(cc: CheckedClaim) -> str:
    """'Networking revenue: up 13% vs. prior quarter'."""
    c = cc.claim
    bits: list[str] = []
    if c.direction is not None:
        bits.append(c.direction.value)
    if c.value is not None:
        v = c.value
        number = f"{abs(v.number):,g}"
        if v.unit.value.startswith("usd"):
            scale = "" if v.scale.value == "one" else f" {v.scale.value}"
            bits.append(f"${number}{scale}")
        else:
            bits.append(f"{number}%" if v.unit.value == "percent" else f"{number} points")
    if c.guidance_range is not None:
        bits.append(f"{c.guidance_range.low:g} to {c.guidance_range.high:g}%")
    comparison = {"yoy": "vs. a year ago", "qoq": "vs. prior quarter", "vs_record": "a record"}
    if c.comparison.type.value in comparison:
        bits.append(comparison[c.comparison.type.value])
    p = c.period
    period = f"Q{p.fiscal_quarter} FY{p.fiscal_year}" if p.fiscal_quarter else f"FY{p.fiscal_year}"
    kind = "forecast " if c.claim_type.value == "guidance" else ""
    name = c.metric_raw[:1].upper() + c.metric_raw[1:]
    if c.metric.value == "capital_returned":
        name = "Returned to shareholders"
    return f"{name}, {kind}{period}: {' '.join(bits)}"


# The page is public and about real people, so it states what was found and claims no intent:
# "Flagged" and "Outlook lowered without saying so" instead of "Misleading" and "Quiet cut".
def render_site(calls: list[dict[str, Any]]) -> str:
    payload = json.dumps(
        {
            "calls": calls,
            "statusNames": {s.value: n for s, n in STATUS_NAMES.items()}
            | {"misleading": "Flagged"},
            "flagNames": FLAG_NAMES | {"guidance_cut": "Outlook lowered without saying so"},
            "flagHelp": FLAG_HELP,
            "disclaimer": DISCLAIMER,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    ).replace("</", "<\\/")
    template = files("spincheck.report").joinpath("site.html").read_text(encoding="utf-8")
    return template.replace("/*DATA*/null", payload)
