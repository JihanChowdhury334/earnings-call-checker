"""The gold set: hand-checked claims with their correct verdicts.

One JSON object per line (JSONL), in the production schema, so the same files serve as
the evaluation answer key in V1 and as labeled training data in V2.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Self

from pydantic import Field, model_validator

from spincheck.companies import Company
from spincheck.schema import Claim, Verdict
from spincheck.schema.common import StrictModel
from spincheck.transcript import SourceKind, Transcript, parse_call_id, parse_plain_transcript


class ReviewStatus(StrEnum):
    DRAFT = "draft"  # proposed, not yet checked by a person
    VERIFIED = "verified"  # a person checked every field and the verdict against the source
    CORRECTED = "corrected"  # a person changed something; see reviewer_notes
    REJECTED = "rejected"  # not a real or useful claim; excluded from scoring


class GoldRecord(StrictModel):
    gold_id: str = Field(min_length=1)
    claim: Claim
    expected: Verdict
    synthetic: bool = False  # sentence written by us to exercise a spin rule; never said on a call
    # Where source_span offsets point. None: the call's real transcript (data/transcripts/).
    # Synthetic records point at a committed file under eval/synthetic/.
    transcript_ref: str | None = None
    how_to_verify: str = Field(min_length=1)  # plain-English steps for the human checker
    review: ReviewStatus = ReviewStatus.DRAFT
    reviewer_notes: str | None = None

    @model_validator(mode="after")
    def _ids_match(self) -> Self:
        if self.expected.claim_id != self.claim.claim_id:
            raise ValueError("expected.claim_id must equal claim.claim_id")
        if self.synthetic and self.transcript_ref is None:
            raise ValueError("synthetic records must name the transcript they quote")
        return self

    @property
    def scored(self) -> bool:
        return self.review in (ReviewStatus.VERIFIED, ReviewStatus.CORRECTED)


def load_gold(path: Path) -> list[GoldRecord]:
    records = [
        GoldRecord.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    ids = [r.gold_id for r in records]
    if len(ids) != len(set(ids)):
        raise ValueError(f"duplicate gold_id in {path}")
    return records


def save_gold(path: Path, records: list[GoldRecord]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(r.model_dump_json(exclude_none=True) + "\n" for r in records), encoding="utf-8"
    )


def synthetic_transcript(record: GoldRecord, company: Company, root: Path = Path()) -> Transcript:
    """The committed text a synthetic record quotes, parsed like any transcript."""
    assert record.transcript_ref is not None
    _, period = parse_call_id(record.claim.call_id)
    assert period.fiscal_quarter is not None
    return parse_plain_transcript(
        (root / record.transcript_ref).read_text(encoding="utf-8"),
        company=company,
        fiscal_year=period.fiscal_year,
        fiscal_quarter=period.fiscal_quarter,
        reference=record.transcript_ref,
        source_kind=SourceKind.SYNTHETIC,
    )
