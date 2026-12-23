"""Shared building blocks for claims and verdicts.

Everything that can be a closed set is an enum. Closed sets make evaluation a matter of
exact matching, and give V2's fine-tuned models a fixed target vocabulary.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = "1.0"


class StrictModel(BaseModel):
    """Base for all schema models: reject unknown fields, freeze after creation."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class PeriodSpan(StrEnum):
    QUARTER = "quarter"
    ANNUAL = "annual"
    YTD = "ytd"  # fiscal year-to-date
    TTM = "ttm"  # trailing twelve months


class FiscalPeriod(StrictModel):
    """A period in the *company's* fiscal calendar (not the calendar year).

    NVIDIA's fiscal 2026 Q3 ended in October 2025. Mapping fiscal periods to dates is
    the job of `spincheck.calendar`, never of the LLM.
    """

    fiscal_year: int = Field(ge=1990, le=2100)
    fiscal_quarter: int | None = Field(default=None, ge=1, le=4)
    span: PeriodSpan = PeriodSpan.QUARTER

    @model_validator(mode="after")
    def _quarter_matches_span(self) -> Self:
        if self.span in (PeriodSpan.QUARTER, PeriodSpan.YTD) and self.fiscal_quarter is None:
            raise ValueError(f"span={self.span} requires fiscal_quarter")
        if self.span == PeriodSpan.ANNUAL and self.fiscal_quarter is not None:
            raise ValueError("span=annual must not set fiscal_quarter")
        return self

    def label(self) -> str:
        if self.span == PeriodSpan.ANNUAL:
            return f"FY{self.fiscal_year}"
        return f"FY{self.fiscal_year} Q{self.fiscal_quarter} ({self.span})"
