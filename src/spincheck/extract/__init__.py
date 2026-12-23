"""Stage 8: transcript in, grounded claims out."""

from __future__ import annotations

from spincheck.companies import Company
from spincheck.extract.draft import DraftClaim, Grounded, PeriodRef, Reject, ground
from spincheck.extract.rules import RULES_VERSION, extract_rules
from spincheck.schema import ExtractionMeta
from spincheck.transcript import Transcript


def extract_with_rules(transcript: Transcript, company: Company) -> Grounded:
    meta = ExtractionMeta(provider="local", model="rules", prompt_version=RULES_VERSION)
    return ground(extract_rules(transcript, company), transcript, company, meta)


__all__ = ["DraftClaim", "Grounded", "PeriodRef", "Reject", "extract_with_rules", "ground"]
