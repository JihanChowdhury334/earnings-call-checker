"""The Verdict: output of deterministic resolution. Every verdict cites its sources."""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from spincheck.schema.claim import Unit
from spincheck.schema.common import StrictModel


class SourceType(StrEnum):
    XBRL = "xbrl"  # tagged data from a 10-Q / 10-K
    PRESS_RELEASE = "press_release"  # 8-K Exhibit 99.1
    CFO_COMMENTARY = "cfo_commentary"  # 8-K Exhibit 99.2 (NVIDIA)
    PRIOR_CALL = "prior_call"  # an earlier transcript (guidance history)
    OTHER_FILING = "other_filing"


class XbrlLocator(StrictModel):
    kind: Literal["xbrl"] = "xbrl"
    concept: str  # e.g. "us-gaap:Revenues"
    unit: str  # e.g. "USD"
    period_start: date | None  # None for instant facts (balance sheet)
    period_end: date
    dimensions: dict[str, str] = Field(default_factory=dict)  # segment axis -> member


class TableLocator(StrictModel):
    kind: Literal["table"] = "table"
    table_title: str
    row_label: str
    column_label: str


class TextLocator(StrictModel):
    kind: Literal["text"] = "text"
    quote: str = Field(min_length=1)
    char_start: int = Field(ge=0)
    char_end: int = Field(gt=0)


Locator = Annotated[XbrlLocator | TableLocator | TextLocator, Field(discriminator="kind")]


class Citation(StrictModel):
    """Points at one exact place in one official document."""

    source_type: SourceType
    cik: str = Field(pattern=r"^\d{10}$")  # SEC company ID, zero-padded
    form: str  # "8-K", "10-Q", "10-K"
    accession_number: str = Field(pattern=r"^\d{10}-\d{2}-\d{6}$")
    filed: date
    document_url: str = Field(pattern=r"^https://www\.sec\.gov/")
    locator: Locator


class VerdictStatus(StrEnum):
    VERIFIED = "verified"  # matches official data within the stated hedge
    MISLEADING = "misleading"  # technically defensible, but spun (see flags)
    FALSE = "false"  # contradicted by official data
    UNVERIFIABLE = "unverifiable"  # checkable in principle; data not found
    NOT_CHECKABLE = "not_checkable"  # opinion or forward-looking beyond guidance


class SpinFlag(StrEnum):
    ROUNDING_UP = "rounding_up"
    CHERRY_PICKED_COMPARISON = "cherry_picked_comparison"
    NON_GAAP_GAP = "non_gaap_gap"
    GUIDANCE_CUT = "guidance_cut"


class Verdict(StrictModel):
    claim_id: str = Field(min_length=1)
    status: VerdictStatus
    flags: list[SpinFlag] = Field(default_factory=list)
    official_value: float | None = None  # base units (dollars, percent, ...)
    official_unit: Unit | None = None
    rule_ids: list[str] = Field(default_factory=list)  # which deterministic rules fired
    explanation: str = Field(min_length=1)
    citations: list[Citation] = Field(default_factory=list)

    @model_validator(mode="after")
    def _evidence_required(self) -> Self:
        needs_citation = self.status in (
            VerdictStatus.VERIFIED,
            VerdictStatus.MISLEADING,
            VerdictStatus.FALSE,
        )
        if (needs_citation or self.flags) and not self.citations:
            raise ValueError("verified/misleading/false verdicts and all flags need a citation")
        if self.status == VerdictStatus.MISLEADING and not self.flags:
            raise ValueError("misleading verdicts must name at least one spin flag")
        if (self.official_value is None) != (self.official_unit is None):
            raise ValueError("official_value and official_unit go together")
        return self
