"""Stage 8: transcript in, grounded claims out."""

from __future__ import annotations

from spincheck.companies import Company
from spincheck.extract.client import ChatCompletionsClient, LLMClient, LLMError
from spincheck.extract.draft import DraftClaim, Grounded, PeriodRef, Reject, ground
from spincheck.extract.llm import PROMPT_VERSION, extract_llm
from spincheck.extract.rules import RULES_VERSION, extract_rules
from spincheck.schema import ExtractionMeta
from spincheck.transcript import Transcript


def extract_with_rules(transcript: Transcript, company: Company) -> Grounded:
    meta = ExtractionMeta(provider="local", model="rules", prompt_version=RULES_VERSION)
    return ground(extract_rules(transcript, company), transcript, company, meta)


def extract_with_llm(transcript: Transcript, company: Company, client: LLMClient) -> Grounded:
    meta = ExtractionMeta(provider="llm", model=client.model, prompt_version=PROMPT_VERSION)
    return ground(extract_llm(transcript, company, client), transcript, company, meta)


__all__ = [
    "ChatCompletionsClient",
    "DraftClaim",
    "Grounded",
    "LLMClient",
    "LLMError",
    "PeriodRef",
    "Reject",
    "extract_with_llm",
    "extract_with_rules",
    "ground",
]
