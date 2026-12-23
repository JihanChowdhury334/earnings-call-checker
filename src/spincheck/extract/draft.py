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
    WRONG_UNIT = "wrong_unit"
    WRONG_PERIOD = "annual_figure_as_quarterly"
    HYPOTHETICAL = "hypothetical"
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
_TOKEN = re.compile(r"\d[\d,]*(?:\.\d+)?|\w+")


# What the quote must say for a claim to be about each metric. `other` needs nothing: its
# figure is looked up by the speaker's own words.
_NAMES = {
    Metric.REVENUE: r"revenues?|sales",
    Metric.GROSS_MARGIN: r"gross margins?",
    Metric.GROSS_PROFIT: r"gross profit",
    Metric.OPERATING_EXPENSES: r"operating expenses?|opex",
    Metric.OPERATING_INCOME: r"operating income",
    Metric.OPERATING_MARGIN: r"operating margins?",
    Metric.NET_INCOME: r"net income",
    Metric.EPS_DILUTED: r"earnings per|EPS|per (?:diluted )?share",
    Metric.OPERATING_CASH_FLOW: r"operating activities|operating cash flow",
    Metric.FREE_CASH_FLOW: r"free cash flow",
    Metric.CAPITAL_RETURNED: r"returned|shareholder returns",
    Metric.TAX_RATE: r"tax rates?",
}
_RATES = (Metric.GROSS_MARGIN, Metric.OPERATING_MARGIN, Metric.TAX_RATE)
# Words that may surround "revenue" without changing whose revenue it is.
_PLAIN = re.compile(
    r"\b(?:non-GAAP|GAAP|revenues?|sales|total|our|company|the|for|in|of|and|record|quarterly"
    r"|(?:first|second|third|fourth) quarter|quarter|full[- ]year|fiscal|year|\d{4})\b",
    re.IGNORECASE,
)
_ANNUAL = re.compile(r"\b(?:full[- ]year|fiscal[- ]year|fiscal \d{4})\b", re.IGNORECASE)
_QUARTER = re.compile(r"\bquarter\b|\bsequential", re.IGNORECASE)
_QUARTERS = (PeriodRef.THIS_QUARTER, PeriodRef.PRIOR_QUARTER, PeriodRef.YEAR_AGO_QUARTER)


def _tidy(d: DraftClaim, company: Company) -> DraftClaim:
    """Drop what the quote doesn't support when the rest of the claim still stands."""
    changes: dict[str, object] = {}
    said = numbers_in(d.quote)
    number, low, high = d.number, d.range_low, d.range_high
    if number in said and low is not None and high is not None and not {low, high} <= said:
        changes |= {"range_low": None, "range_high": None}  # "$32.5 billion, plus or minus 2%"
        low = high = None
    if number == 0 and d.direction is Direction.FLAT and 0 not in said:
        number = None  # "flat sequentially"
    if number is None and low is None and high is None:
        changes |= {"number": None, "value_kind": None, "unit": None, "scale": Scale.ONE}
        if d.claim_type is ClaimType.ACTUAL and d.comparison is not ComparisonType.VS_RECORD:
            changes["claim_type"] = ClaimType.QUALITATIVE
    if d.metric is not Metric.OTHER and not _names_metric(d, company):
        # `other` is looked up by the speaker's own words, so nothing rests on the label.
        changes |= {"metric": Metric.OTHER, "segment": None}
    return d.model_copy(update=changes)


def _names_metric(d: DraftClaim, company: Company) -> bool:
    name = re.compile(rf"\b(?:{_NAMES[d.metric]})\b", re.IGNORECASE)
    if not name.search(d.quote):
        return False
    if d.metric is Metric.CAPITAL_RETURNED:
        # "We utilized cash of $8.1 billion towards shareholder returns": the name comes later.
        return not re.search(r"repurchase|dividend", d.metric_raw, re.IGNORECASE)
    if not name.search(d.metric_raw):
        return False
    return d.metric is not Metric.REVENUE or _names_segment(d, company)


def _contradicts(d: DraftClaim) -> Reject | None:
    """Labels the quote contradicts. A real number under a wrong label would come back as
    "false", so labels are checked against the text just as numbers are."""
    if "would have been" in d.quote:
        return Reject.HYPOTHETICAL
    for n in (d.number, d.range_low, d.range_high):
        if n is not None and not _written_as(n, d.unit, d.quote):
            return Reject.WRONG_UNIT
    if d.metric is not Metric.OTHER and d.value_kind in (ValueKind.LEVEL, ValueKind.CHANGE_ABS):
        allowed = {Metric.EPS_DILUTED: Unit.USD_PER_SHARE, **dict.fromkeys(_RATES, Unit.PERCENT)}
        if d.unit is not allowed.get(d.metric, Unit.USD):
            return Reject.WRONG_UNIT
    if d.period in _QUARTERS and _ANNUAL.search(d.quote) and not _QUARTER.search(d.quote):
        return Reject.WRONG_PERIOD
    return None


def _written_as(number: float, unit: Unit | None, quote: str) -> bool:
    """Is the number written with a dollar or percent sign, to match its unit?"""
    money = unit in (Unit.USD, Unit.USD_PER_SHARE)
    if not money and unit not in (Unit.PERCENT, Unit.PERCENTAGE_POINTS):
        return True
    for m in _NUMBER.finditer(quote):
        if float(m.group().replace(",", "")) != abs(number):
            continue
        dollars = quote[: m.start()].endswith("$")
        after = re.match(r"%| percent| (?:\w+ )?points?\b", quote[m.end() :], re.IGNORECASE)
        cents = re.match(r" cents?\b", quote[m.end() :], re.IGNORECASE)
        if (dollars or cents) if money else after:
            return True
    return False


def _names_segment(d: DraftClaim, company: Company) -> bool:
    """ "Blackwell revenue" is neither the company's revenue nor Data Center's."""
    whose = " ".join(_PLAIN.sub(" ", d.metric_raw).split())
    if not whose:
        return True  # plain "revenue"; the segment can come from the sentence before
    label = company.segments[d.segment] if d.segment else None
    return label is not None and whose.casefold() in (
        label.casefold(),
        *(f"{x} {label}".casefold() for x in company.segments.values()),
    )


def numbers_in(text: str) -> set[float]:
    return {float(m.group().replace(",", "")) for m in _NUMBER.finditer(text)}


def locate(quote: str, text: str, lo: int, hi: int) -> tuple[int, int] | None:
    """Where `quote` is in `text[lo:hi]`, word for word.

    Models that shorten a sentence like to finish it with a full stop the source doesn't have,
    so that one character may be dropped. The match may not cut a word or number short: "up 6"
    is not a quote of "up 62%", and "$4." is not a quote of "$4.5 billion".
    """
    inside = {i for m in _TOKEN.finditer(text, lo, hi) for i in range(m.start() + 1, m.end())}
    for q in (quote, quote.rstrip().removesuffix(".")):
        start = text.find(q, lo, hi) if q.strip() else -1
        while start >= 0:
            if start not in inside and start + len(q) not in inside:
                return start, start + len(q)
            start = text.find(q, start + 1, hi)
    return None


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
        located = locate(d.quote, transcript.text, turn.char_start, turn.char_end)
        if located is None:
            out.rejected.append((d, Reject.QUOTE_NOT_FOUND))
            continue
        start, end = located
        d = d.model_copy(update={"quote": transcript.text[start:end]})
        if d.segment is not None and d.segment not in company.segments:
            out.rejected.append((d, Reject.UNKNOWN_SEGMENT))
            continue
        d = _tidy(d, company)
        said = numbers_in(d.quote)
        stated = [abs(n) for n in (d.number, d.range_low, d.range_high) if n is not None]
        if any(n not in said for n in stated):
            out.rejected.append((d, Reject.NUMBER_NOT_IN_QUOTE))
            continue
        if wrong := _contradicts(d):
            out.rejected.append((d, wrong))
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
