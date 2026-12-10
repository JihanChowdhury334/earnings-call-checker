"""Company registry, loaded from config/companies.yaml."""

from __future__ import annotations

from enum import StrEnum
from functools import cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "config" / "companies.yaml"


class Weekday(StrEnum):
    MONDAY = "monday"
    TUESDAY = "tuesday"
    WEDNESDAY = "wednesday"
    THURSDAY = "thursday"
    FRIDAY = "friday"
    SATURDAY = "saturday"
    SUNDAY = "sunday"

    @property
    def number(self) -> int:
        """Python's date.weekday() numbering: Monday=0 ... Sunday=6."""
        return list(Weekday).index(self)


class WeeksCalendarRule(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    type: Literal["weeks_52_53"]
    year_end_month: int = Field(ge=1, le=12)
    year_end_weekday: Weekday
    extra_week_quarter: int = Field(default=4, ge=1, le=4)  # gets 14 weeks in 53-week years


class MonthEndCalendarRule(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    type: Literal["month_end"]
    year_end_month: int = Field(ge=1, le=12)


CalendarRule = WeeksCalendarRule | MonthEndCalendarRule


class Company(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    ticker: str
    name: str
    cik: int = Field(gt=0)
    cfo_name: str | None = None
    fiscal_calendar: CalendarRule = Field(discriminator="type")
    segments: dict[str, str] = Field(default_factory=dict)

    def segment_for_label(self, label: str) -> str | None:
        """Map a table row label (e.g. 'Data Center') to a canonical segment id."""
        wanted = label.strip().casefold()
        for seg_id, seg_label in self.segments.items():
            if seg_label.casefold() == wanted:
                return seg_id
        return None


def load_companies(path: Path = DEFAULT_PATH) -> dict[str, Company]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {ticker: Company(ticker=ticker, **body) for ticker, body in raw.items()}


@cache
def _default_companies() -> dict[str, Company]:
    return load_companies()


def get_company(ticker: str) -> Company:
    try:
        return _default_companies()[ticker.upper()]
    except KeyError:
        raise KeyError(f"unknown ticker {ticker!r}; add it to config/companies.yaml") from None
