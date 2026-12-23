"""What an extractor returns, and the code that turns it into a trusted `Claim`.

An extractor (rules or LLM) only copies what was said into a `DraftClaim`. `ground` then
rejects anything the transcript doesn't support: the quote must be an exact substring, every
number must appear in the quote, and the segment must exist for that company. Relative
periods ("a year ago", "next quarter") become fiscal periods here, by calendar arithmetic, so
the model never works out a date.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from enum import StrEnum

from pydantic import ValidationError

from spincheck.companies import Company
from spincheck.schema import (
    Approximation,
    Basis,
    Claim,
    ClaimType,
    ClaimValue,
    Comparison,
    ComparisonType,
    Direction,
    ExtractionMeta,
    FiscalPeriod,
    GuidanceRange,
    Metric,
    PeriodSpan,
    Scale,
    SourceSpan,
    Unit,
    ValueKind,
)
from spincheck.schema.common import StrictModel
from spincheck.transcript import Transcript, Turn


class PeriodRef(StrEnum):
    """The period a claim is about, relative to the quarter being reported."""

    THIS_QUARTER = "this_quarter"
    PRIOR_QUARTER = "prior_quarter"
    YEAR_AGO_QUARTER = "year_ago_quarter"
    NEXT_QUARTER = "next_quarter"
    THIS_FISCAL_YEAR = "this_fiscal_year"
    PRIOR_FISCAL_YEAR = "prior_fiscal_year"
    NEXT_FISCAL_YEAR = "next_fiscal_year"


class DraftClaim(StrictModel):
    """One claim as said. Every field is required so the schema suits strict JSON output."""

    quote: str
    claim_type: ClaimType
    metric: Metric
    metric_raw: str
    segment: str | None
    basis: Basis
    period: PeriodRef
    value_kind: ValueKind | None
    number: float | None
    unit: Unit | None
    scale: Scale
    range_low: float | None
    range_high: float | None
    comparison: ComparisonType
    direction: Direction | None
    approximation: Approximation
    hedge_words: list[str]


class DraftBatch(StrictModel):
    claims: list[DraftClaim]


class Reject(StrEnum):
    QUOTE_NOT_FOUND = "quote_not_in_transcript"
    NUMBER_NOT_IN_QUOTE = "number_not_in_quote"
    UNKNOWN_SEGMENT = "unknown_segment"
    INVALID = "fails_schema"
    DUPLICATE = "duplicate"


@dataclass
class Grounded:
    claims: list[Claim] = field(default_factory=list)
    rejected: list[tuple[DraftClaim, Reject]] = field(default_factory=list)

    @property
    def reject_counts(self) -> dict[str, int]:
        return dict(Counter(r.value for _, r in self.rejected))


_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers_in(text: str) -> set[float]:
    return {float(m.group().replace(",", "")) for m in _NUMBER.finditer(text)}


def resolve_period(ref: PeriodRef, call: FiscalPeriod) -> FiscalPeriod:
    fy, fq = call.fiscal_year, call.fiscal_quarter
    assert fq is not None
    index = fy * 4 + fq - 1
    shift = {
        PeriodRef.THIS_QUARTER: 0,
        PeriodRef.PRIOR_QUARTER: -1,
        PeriodRef.YEAR_AGO_QUARTER: -4,
        PeriodRef.NEXT_QUARTER: 1,
    }
    if ref in shift:
        y, q = divmod(index + shift[ref], 4)
        return FiscalPeriod(fiscal_year=y, fiscal_quarter=q + 1)
    years = {
        PeriodRef.THIS_FISCAL_YEAR: 0,
        PeriodRef.PRIOR_FISCAL_YEAR: -1,
        PeriodRef.NEXT_FISCAL_YEAR: 1,
    }
    return FiscalPeriod(fiscal_year=fy + years[ref], span=PeriodSpan.ANNUAL)


def _baseline(comparison: ComparisonType, period: FiscalPeriod) -> FiscalPeriod | None:
    if comparison is ComparisonType.YOY:
        if period.fiscal_quarter is None:
            return FiscalPeriod(fiscal_year=period.fiscal_year - 1, span=PeriodSpan.ANNUAL)
        return resolve_period(PeriodRef.YEAR_AGO_QUARTER, period)
    if comparison is ComparisonType.QOQ and period.fiscal_quarter is not None:
        return resolve_period(PeriodRef.PRIOR_QUARTER, period)
    return None


def _signed(d: DraftClaim) -> float | None:
    """'down 1%' is said with a positive number; claims store the signed change."""
    if d.number is None:
        return None
    if d.value_kind is not ValueKind.LEVEL and d.direction is Direction.DOWN:
        return -abs(d.number)
    return d.number


def ground(
    drafts: list[tuple[DraftClaim, Turn]],
    transcript: Transcript,
    company: Company,
    meta: ExtractionMeta,
) -> Grounded:
    """Each draft comes with the turn it was extracted from; its quote must be in that turn."""
    out = Grounded()
    seen: set[tuple[object, ...]] = set()
    for d, turn in drafts:
        start = transcript.text.find(d.quote, turn.char_start, turn.char_end) if d.quote else -1
        if start < 0:
            out.rejected.append((d, Reject.QUOTE_NOT_FOUND))
            continue
        said = numbers_in(d.quote)
        stated = [abs(n) for n in (d.number, d.range_low, d.range_high) if n is not None]
        if any(n not in said for n in stated):
            out.rejected.append((d, Reject.NUMBER_NOT_IN_QUOTE))
            continue
        if d.segment is not None and d.segment not in company.segments:
            out.rejected.append((d, Reject.UNKNOWN_SEGMENT))
            continue
        key = (
            start, d.metric, d.segment, d.basis, d.period, d.value_kind, d.number, d.unit,
            d.comparison, d.direction, d.range_low,
            d.metric_raw.casefold() if d.metric is Metric.OTHER else "",
        )  # fmt: skip
        if key in seen:
            out.rejected.append((d, Reject.DUPLICATE))
            continue
        try:
            claim = _to_claim(d, turn, start, transcript, len(out.claims) + 1, meta)
        except (ValidationError, ValueError):
            out.rejected.append((d, Reject.INVALID))
            continue
        seen.add(key)
        out.claims.append(claim)
    return out


def _to_claim(
    d: DraftClaim, turn: Turn, start: int, t: Transcript, n: int, meta: ExtractionMeta
) -> Claim:
    period = resolve_period(d.period, t.period)
    number = _signed(d)
    value = None
    if number is not None:
        if d.value_kind is None or d.unit is None:
            raise ValueError("a number needs a kind and a unit")
        value = ClaimValue(kind=d.value_kind, number=number, unit=d.unit, scale=d.scale)
    guidance = None
    if d.range_low is not None and d.range_high is not None:
        if d.unit is None:
            raise ValueError("a range needs a unit")
        guidance = GuidanceRange(low=d.range_low, high=d.range_high, unit=d.unit, scale=d.scale)
    return Claim(
        claim_id=f"{t.call_id}-x{n:02d}",
        call_id=t.call_id,
        speaker=turn.speaker,
        source_span=SourceSpan(quote=d.quote, char_start=start, char_end=start + len(d.quote)),
        section=turn.section,
        claim_type=d.claim_type,
        metric=d.metric,
        metric_raw=d.metric_raw,
        segment=d.segment,
        basis=d.basis,
        period=period,
        value=value,
        comparison=Comparison(type=d.comparison, baseline_period=_baseline(d.comparison, period)),
        direction=d.direction,
        guidance_range=guidance,
        hedge_words=d.hedge_words,
        approximation=d.approximation,
        extraction_meta=meta,
    )
