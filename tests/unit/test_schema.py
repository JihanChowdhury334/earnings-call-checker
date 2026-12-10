"""Schema contract tests. Values are synthetic; they are not real filing data."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError

from spincheck.schema import (
    Approximation,
    Citation,
    Claim,
    ClaimType,
    ClaimValue,
    FiscalPeriod,
    GuidanceRange,
    Metric,
    PeriodSpan,
    Scale,
    SourceSpan,
    SourceType,
    SpinFlag,
    TableLocator,
    Unit,
    ValueKind,
    Verdict,
    VerdictStatus,
)

TRANSCRIPT = "Operator: welcome. CFO: Revenue was nearly $10 billion, up 20% year over year."
QUOTE = "Revenue was nearly $10 billion, up 20% year over year"


def claim_kwargs(**overrides: Any) -> dict[str, Any]:
    start = TRANSCRIPT.index(QUOTE)
    base: dict[str, Any] = {
        "claim_id": "acme-fy2026-q3-c001",
        "call_id": "ACME-FY2026-Q3",
        "speaker": {"name": "Jane Doe", "role": "CFO"},
        "source_span": {"quote": QUOTE, "char_start": start, "char_end": start + len(QUOTE)},
        "section": "prepared_remarks",
        "claim_type": "actual",
        "metric": "revenue",
        "metric_raw": "Revenue",
        "period": {"fiscal_year": 2026, "fiscal_quarter": 3},
        "value": {"kind": "level", "number": 10, "unit": "usd", "scale": "billion"},
        "hedge_words": ["nearly"],
        "approximation": "approx",
    }
    base.update(overrides)
    return base


def citation() -> Citation:
    return Citation(
        source_type=SourceType.PRESS_RELEASE,
        cik="0000000001",
        form="8-K",
        accession_number="0000000001-26-000001",
        filed=date(2026, 11, 1),
        document_url="https://www.sec.gov/Archives/edgar/data/1/000000000126000001/ex991.htm",
        locator=TableLocator(
            table_title="Condensed Consolidated Statements of Income",
            row_label="Revenue",
            column_label="Three Months Ended",
        ),
    )


class TestClaim:
    def test_valid_claim_parses_and_offsets_point_at_quote(self) -> None:
        claim = Claim(**claim_kwargs())
        span = claim.source_span
        assert TRANSCRIPT[span.char_start : span.char_end] == span.quote
        assert claim.metric is Metric.REVENUE
        assert claim.value is not None
        assert claim.value.base_value == 10e9

    def test_json_round_trip_is_lossless(self) -> None:
        claim = Claim(**claim_kwargs())
        assert Claim.model_validate_json(claim.model_dump_json()) == claim

    def test_unknown_fields_rejected(self) -> None:
        with pytest.raises(ValidationError):
            Claim(**claim_kwargs(official_value=9.4))

    def test_unknown_metric_rejected(self) -> None:
        with pytest.raises(ValidationError):
            Claim(**claim_kwargs(metric="vibes"))

    def test_offsets_must_match_quote_length(self) -> None:
        with pytest.raises(ValidationError, match="len\\(quote\\)"):
            SourceSpan(quote="abc", char_start=0, char_end=5)

    def test_hedge_words_require_non_exact_approximation(self) -> None:
        with pytest.raises(ValidationError, match="hedge_words"):
            Claim(**claim_kwargs(approximation="exact"))

    def test_actual_claim_needs_value(self) -> None:
        with pytest.raises(ValidationError, match="need a value"):
            Claim(**claim_kwargs(value=None))

    def test_record_claim_may_omit_value(self) -> None:
        claim = Claim(
            **claim_kwargs(
                value=None,
                hedge_words=[],
                approximation="exact",
                comparison={"type": "vs_record"},
            )
        )
        assert claim.value is None

    def test_guidance_with_range(self) -> None:
        claim = Claim(
            **claim_kwargs(
                claim_type="guidance",
                value=None,
                hedge_words=["plus or minus"],
                guidance_range={"low": 9.8, "high": 10.2, "unit": "usd", "scale": "billion"},
            )
        )
        assert claim.claim_type is ClaimType.GUIDANCE
        assert claim.guidance_range is not None
        assert claim.guidance_range.midpoint == pytest.approx(10.0)
        assert claim.approximation is Approximation.APPROX

    def test_guidance_range_only_on_guidance_claims(self) -> None:
        rng = {"low": 1, "high": 2, "unit": "usd"}
        with pytest.raises(ValidationError, match="guidance_range"):
            Claim(**claim_kwargs(guidance_range=rng))

    def test_direction_matching_the_change(self) -> None:
        change = {"kind": "change_pct", "number": 20, "unit": "percent"}
        claim = Claim(**claim_kwargs(value=change, direction="up"))
        assert claim.direction is not None and claim.direction.value == "up"

    def test_direction_contradicting_the_change_rejected(self) -> None:
        change = {"kind": "change_pct", "number": 20, "unit": "percent"}
        with pytest.raises(ValidationError, match="direction"):
            Claim(**claim_kwargs(value=change, direction="down"))

    def test_inverted_guidance_range_rejected(self) -> None:
        with pytest.raises(ValidationError):
            GuidanceRange(low=2, high=1, unit=Unit.USD)


class TestClaimValue:
    @pytest.mark.parametrize(
        ("kind", "unit"),
        [
            (ValueKind.CHANGE_PCT, Unit.USD),
            (ValueKind.CHANGE_PP, Unit.PERCENT),
            (ValueKind.LEVEL, Unit.PERCENTAGE_POINTS),
        ],
    )
    def test_kind_unit_mismatch_rejected(self, kind: ValueKind, unit: Unit) -> None:
        with pytest.raises(ValidationError):
            ClaimValue(kind=kind, number=1, unit=unit)

    def test_scale_multiplier(self) -> None:
        v = ClaimValue(kind=ValueKind.LEVEL, number=1.5, unit=Unit.USD, scale=Scale.MILLION)
        assert v.base_value == 1.5e6


class TestFiscalPeriod:
    def test_quarter_requires_quarter_number(self) -> None:
        with pytest.raises(ValidationError):
            FiscalPeriod(fiscal_year=2026, span=PeriodSpan.QUARTER)

    def test_annual_forbids_quarter_number(self) -> None:
        with pytest.raises(ValidationError):
            FiscalPeriod(fiscal_year=2026, fiscal_quarter=4, span=PeriodSpan.ANNUAL)

    def test_labels(self) -> None:
        assert FiscalPeriod(fiscal_year=2026, span=PeriodSpan.ANNUAL).label() == "FY2026"
        assert FiscalPeriod(fiscal_year=2026, fiscal_quarter=3).label() == "FY2026 Q3 (quarter)"


class TestVerdict:
    def test_flag_without_citation_rejected(self) -> None:
        with pytest.raises(ValidationError, match="citation"):
            Verdict(
                claim_id="c1",
                status=VerdictStatus.MISLEADING,
                flags=[SpinFlag.ROUNDING_UP],
                explanation="Said nearly $10B; official was $9.4B.",
            )

    def test_verified_without_citation_rejected(self) -> None:
        with pytest.raises(ValidationError, match="citation"):
            Verdict(claim_id="c1", status=VerdictStatus.VERIFIED, explanation="ok")

    def test_misleading_needs_a_flag(self) -> None:
        with pytest.raises(ValidationError, match="spin flag"):
            Verdict(
                claim_id="c1",
                status=VerdictStatus.MISLEADING,
                explanation="x",
                citations=[citation()],
            )

    def test_unverifiable_may_have_no_citation(self) -> None:
        v = Verdict(claim_id="c1", status=VerdictStatus.UNVERIFIABLE, explanation="not found")
        assert v.citations == []

    def test_cited_flagged_verdict_round_trips(self) -> None:
        v = Verdict(
            claim_id="c1",
            status=VerdictStatus.MISLEADING,
            flags=[SpinFlag.ROUNDING_UP],
            official_value=9.4e9,
            official_unit=Unit.USD,
            rule_ids=["rounding.approx.v1"],
            explanation="Said nearly $10B; official was $9.4B, outside the 'nearly' tolerance.",
            citations=[citation()],
        )
        assert Verdict.model_validate_json(v.model_dump_json()) == v

    def test_bad_accession_number_rejected(self) -> None:
        with pytest.raises(ValidationError):
            Citation.model_validate({**citation().model_dump(), "accession_number": "123"})


def test_json_schema_exports_for_structured_output() -> None:
    """The extractor sends this JSON Schema to the LLM provider as response_format."""
    schema = Claim.model_json_schema()
    assert schema["additionalProperties"] is False
    assert "revenue" in json.dumps(schema)
