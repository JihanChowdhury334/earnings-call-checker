"""The Transcript: normalized call text split into speaker turns with exact offsets."""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Self

from pydantic import Field, model_validator

from spincheck.schema import FiscalPeriod, Section, Speaker
from spincheck.schema.common import StrictModel
from spincheck.text import NORMALIZATION_VERSION

_CALL_ID = re.compile(r"^(?P<ticker>[A-Z.]{1,6})-FY(?P<fy>\d{4})-Q(?P<fq>[1-4])$")


def make_call_id(ticker: str, fiscal_year: int, fiscal_quarter: int) -> str:
    return f"{ticker.upper()}-FY{fiscal_year}-Q{fiscal_quarter}"


def parse_call_id(call_id: str) -> tuple[str, FiscalPeriod]:
    """'NVDA-FY2026-Q3' -> ('NVDA', FY2026 Q3)."""
    m = _CALL_ID.match(call_id)
    if m is None:
        raise ValueError(f"call id must look like NVDA-FY2026-Q3, got {call_id!r}")
    return m["ticker"], FiscalPeriod(fiscal_year=int(m["fy"]), fiscal_quarter=int(m["fq"]))


class SourceKind(StrEnum):
    SEC_FILING = "sec_filing"  # e.g. NVIDIA's CFO Commentary (8-K Exhibit 99.2): public
    THIRD_PARTY = "third_party"  # licensed/copyrighted transcript: data/ only, never committed
    ASR = "asr"  # our own speech-to-text of the webcast audio
    SYNTHETIC = "synthetic"  # written by us to test spin rules; never said on a call


class TranscriptSource(StrictModel):
    kind: SourceKind
    reference: str  # URL for filings, a description or local path otherwise
    note: str | None = None


class Turn(StrictModel):
    index: int = Field(ge=0)
    speaker: Speaker
    section: Section
    char_start: int = Field(ge=0)
    char_end: int = Field(gt=0)


class Transcript(StrictModel):
    call_id: str
    ticker: str
    period: FiscalPeriod
    source: TranscriptSource
    normalization: str = NORMALIZATION_VERSION
    text: str
    turns: list[Turn]

    @model_validator(mode="after")
    def _turns_are_valid(self) -> Self:
        parse_call_id(self.call_id)
        prev_end = 0
        for i, t in enumerate(self.turns):
            if t.index != i:
                raise ValueError("turn indexes must be 0, 1, 2, ...")
            if t.char_start < prev_end or t.char_end > len(self.text) or t.char_end <= t.char_start:
                raise ValueError(f"turn {i} offsets are out of order or out of range")
            if not self.text[t.char_start : t.char_end].strip():
                raise ValueError(f"turn {i} is empty")
            prev_end = t.char_end
        return self

    def turn_text(self, index: int) -> str:
        t = self.turns[index]
        return self.text[t.char_start : t.char_end]

    def turn_at(self, char_pos: int) -> Turn | None:
        """The turn containing a character position (to attribute a quote to a speaker)."""
        for t in self.turns:
            if t.char_start <= char_pos < t.char_end:
                return t
        return None

    def locate(self, quote: str, start: int = 0) -> tuple[int, int] | None:
        """Exact (char_start, char_end) of a quote, or None if it isn't verbatim in the text."""
        pos = self.text.find(quote, start)
        return None if pos < 0 else (pos, pos + len(quote))
