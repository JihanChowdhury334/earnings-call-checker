"""The Claim: structured output of the extraction stage.

A Claim records what an executive *said*, never what is true. Official numbers live in
Verdicts, produced by deterministic resolution code.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Self

from pydantic import Field, model_validator

from spincheck.schema.common import SCHEMA_VERSION, FiscalPeriod, StrictModel


class Metric(StrEnum):
    """Canonical metrics. Mapped to XBRL concepts and press-release rows in config."""

    REVENUE = "revenue"
    GROSS_MARGIN = "gross_margin"
    GROSS_PROFIT = "gross_profit"
    OPERATING_EXPENSES = "operating_expenses"
    OPERATING_INCOME = "operating_income"
    OPERATING_MARGIN = "operating_margin"
    NET_INCOME = "net_income"
    EPS_DILUTED = "eps_diluted"
    OPERATING_CASH_FLOW = "operating_cash_flow"
    FREE_CASH_FLOW = "free_cash_flow"
    CAPITAL_RETURNED = "capital_returned"  # buybacks + dividends
    TAX_RATE = "tax_rate"
    OTHER = "other"  # checkable in principle, but not in the registry yet


class ClaimType(StrEnum):
    ACTUAL = "actual"  # a reported result: "revenue was $57 billion"
    GUIDANCE = "guidance"  # a forecast: "we expect revenue of $65 billion"
    QUALITATIVE = "qualitative"  # checkable without a number: "record revenue"


class Basis(StrEnum):
    """Accounting basis. Executives often don't say, so `unspecified` is first-class."""

    GAAP = "gaap"
    NON_GAAP = "non_gaap"
    UNSPECIFIED = "unspecified"


class ValueKind(StrEnum):
    LEVEL = "level"  # the amount itself: $57.0B, 73.5%
    CHANGE_PCT = "change_pct"  # relative change: up 62%
    CHANGE_ABS = "change_abs"  # absolute change: up $10B
    CHANGE_PP = "change_pp"  # change in percentage points: margin up 1.4 points


class Unit(StrEnum):
    USD = "usd"
    USD_PER_SHARE = "usd_per_share"
    PERCENT = "percent"
    PERCENTAGE_POINTS = "percentage_points"
    COUNT = "count"
    RATIO = "ratio"


class Scale(StrEnum):
    """The spoken magnitude word. Kept separate so the model copies, not multiplies."""

    ONE = "one"
    THOUSAND = "thousand"
    MILLION = "million"
    BILLION = "billion"
    TRILLION = "trillion"

    @property
    def multiplier(self) -> float:
        return {
            Scale.ONE: 1.0,
            Scale.THOUSAND: 1e3,
            Scale.MILLION: 1e6,
            Scale.BILLION: 1e9,
            Scale.TRILLION: 1e12,
        }[self]


class ComparisonType(StrEnum):
    NONE = "none"
    YOY = "yoy"  # vs same period last year
    QOQ = "qoq"  # vs immediately preceding quarter ("sequential")
    VS_GUIDANCE = "vs_guidance"
    VS_RECORD = "vs_record"
    OTHER = "other"


class Approximation(StrEnum):
    """How the speaker hedged the number. Drives rounding tolerance in resolution."""

    EXACT = "exact"  # "$57.0 billion"
    APPROX = "approx"  # "about", "roughly", "nearly", "almost"
    AT_LEAST = "at_least"  # "over", "more than", "north of"
    AT_MOST = "at_most"  # "under", "less than", "up to"


class Direction(StrEnum):
    """Stated direction of a change: "increased sequentially", "down 1%"."""

    UP = "up"
    DOWN = "down"
    FLAT = "flat"


class Section(StrEnum):
    PREPARED_REMARKS = "prepared_remarks"
    QA = "qa"


class Speaker(StrictModel):
    name: str = Field(min_length=1)
    role: str | None = None  # "CFO", "CEO", "Analyst (Firm)"


class SourceSpan(StrictModel):
    """Where in the transcript the claim was said. `quote` must match the text exactly."""

    quote: str = Field(min_length=1)
    char_start: int = Field(ge=0)
    char_end: int = Field(gt=0)
    timestamp_s: float | None = Field(default=None, ge=0)  # filled by audio/streaming

    @model_validator(mode="after")
    def _offsets_match_quote(self) -> Self:
        if self.char_end - self.char_start != len(self.quote):
            raise ValueError("char_end - char_start must equal len(quote)")
        return self


class ClaimValue(StrictModel):
    kind: ValueKind
    number: float
    unit: Unit
    scale: Scale = Scale.ONE

    @model_validator(mode="after")
    def _kind_matches_unit(self) -> Self:
        if self.kind == ValueKind.CHANGE_PCT and self.unit != Unit.PERCENT:
            raise ValueError("change_pct requires unit=percent")
        if self.kind == ValueKind.CHANGE_PP and self.unit != Unit.PERCENTAGE_POINTS:
            raise ValueError("change_pp requires unit=percentage_points")
        if self.unit == Unit.PERCENTAGE_POINTS and self.kind != ValueKind.CHANGE_PP:
            raise ValueError("percentage_points is only valid for change_pp")
        return self

    @property
    def base_value(self) -> float:
        """The number in base units (e.g. dollars, not billions of dollars)."""
        return self.number * self.scale.multiplier


class Comparison(StrictModel):
    type: ComparisonType = ComparisonType.NONE
    baseline_period: FiscalPeriod | None = None


class GuidanceRange(StrictModel):
    low: float
    high: float
    unit: Unit
    scale: Scale = Scale.ONE

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.low > self.high:
            raise ValueError("guidance low must be <= high")
        return self

    @property
    def midpoint(self) -> float:
        return (self.low + self.high) / 2


class ExtractionMeta(StrictModel):
    provider: str
    model: str
    prompt_version: str
    schema_version: str = SCHEMA_VERSION


class Claim(StrictModel):
    claim_id: str = Field(min_length=1)
    call_id: str = Field(min_length=1)  # e.g. "NVDA-FY2026-Q3"
    speaker: Speaker
    source_span: SourceSpan
    section: Section
    claim_type: ClaimType
    metric: Metric
    metric_raw: str  # the phrase as spoken: "data center revenue"
    segment: str | None = None  # company-specific; None = whole company
    basis: Basis = Basis.UNSPECIFIED
    period: FiscalPeriod
    period_raw: str | None = None  # "this quarter", "the fourth quarter"
    value: ClaimValue | None = None
    comparison: Comparison = Field(default_factory=Comparison)
    direction: Direction | None = None  # for changes, with or without a number
    guidance_range: GuidanceRange | None = None
    hedge_words: list[str] = Field(default_factory=list)
    approximation: Approximation = Approximation.EXACT
    extraction_meta: ExtractionMeta | None = None  # None for hand-labeled gold claims

    @model_validator(mode="after")
    def _value_present_when_needed(self) -> Self:
        if (
            self.claim_type == ClaimType.ACTUAL
            and self.value is None
            and self.comparison.type != ComparisonType.VS_RECORD
        ):
            raise ValueError("actual claims need a value (unless comparing to a record)")
        if (
            self.claim_type == ClaimType.GUIDANCE
            and self.value is None
            and self.guidance_range is None
        ):
            raise ValueError("guidance claims need a value or a guidance_range")
        if self.guidance_range is not None and self.claim_type != ClaimType.GUIDANCE:
            raise ValueError("guidance_range is only valid on guidance claims")
        if self.hedge_words and self.approximation == Approximation.EXACT:
            raise ValueError("hedge_words present but approximation is exact")
        if (
            self.direction is not None
            and self.value is not None
            and self.value.kind != ValueKind.LEVEL
        ):
            n = self.value.number
            if (self.direction == Direction.UP and n < 0) or (
                self.direction == Direction.DOWN and n > 0
            ):
                raise ValueError("direction contradicts the sign of the change")
        return self
