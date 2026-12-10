"""Transcript loading. The plain-text sample is invented; no real transcript is committed."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from spincheck.companies import get_company
from spincheck.schema import FiscalPeriod, Section
from spincheck.transcript import (
    SourceKind,
    Transcript,
    make_call_id,
    parse_call_id,
    parse_plain_transcript,
    transcript_from_cfo_commentary,
)
from tests.helpers import release

SAMPLE = """\
ACME Corp (ACME) Q3 2026 Earnings Call

Prepared Remarks:

Operator

Good afternoon. Welcome to the ACME third quarter call.

Jane Roe -- Vice President, Investor Relations

Thank you. With me today are John Doe, CEO, and Mary Major, CFO.

John Doe -- Chief Executive Officer

Demand is strong. Revenue grew nearly 30% from a year ago.

We shipped record volumes.

Mary Major -- Executive Vice President and Chief Financial Officer

Revenue was $10.2 billion, up 28% year over year. Gross margin was 71.5%.

Operator

We will now begin the question-and-answer session. Our first question comes from Sam Lee with Big Bank.

Sam Lee -- Big Bank -- Analyst

Thanks. Can you talk about margins?

Mary Major -- Executive Vice President and Chief Financial Officer

Sure. We expect margins in the low 70s next quarter.
"""


def sample() -> Transcript:
    return parse_plain_transcript(
        SAMPLE,
        company=get_company("NVDA"),
        fiscal_year=2026,
        fiscal_quarter=3,
        reference="synthetic test sample",
    )


class TestCallIds:
    def test_round_trip(self) -> None:
        assert make_call_id("nvda", 2026, 3) == "NVDA-FY2026-Q3"
        assert parse_call_id("NVDA-FY2026-Q3") == (
            "NVDA",
            FiscalPeriod(fiscal_year=2026, fiscal_quarter=3),
        )

    @pytest.mark.parametrize("bad", ["NVDA-2026-Q3", "NVDA-FY26-Q3", "NVDA-FY2026-Q5"])
    def test_rejects_bad_ids(self, bad: str) -> None:
        with pytest.raises(ValueError):
            parse_call_id(bad)


class TestPlainText:
    def test_speakers_and_roles(self) -> None:
        t = sample()
        assert [(x.speaker.name, x.speaker.role) for x in t.turns] == [
            ("Operator", None),
            ("Jane Roe", "Vice President, Investor Relations"),
            ("John Doe", "CEO"),
            ("Mary Major", "CFO"),
            ("Operator", None),
            ("Sam Lee", "Big Bank -- Analyst"),
            ("Mary Major", "CFO"),
        ]

    def test_sections_switch_when_operator_opens_questions(self) -> None:
        sections = [x.section for x in sample().turns]
        assert sections[:5] == [Section.PREPARED_REMARKS] * 5
        assert sections[5:] == [Section.QA, Section.QA]

    def test_turn_offsets_are_exact(self) -> None:
        t = sample()
        assert t.turn_text(2) == (
            "Demand is strong. Revenue grew nearly 30% from a year ago.\n\nWe shipped record volumes."
        )
        for i in range(len(t.turns)):
            assert t.turn_text(i).strip() == t.turn_text(i)

    def test_locate_quote_and_attribute_speaker(self) -> None:
        t = sample()
        span = t.locate("Revenue was $10.2 billion, up 28% year over year")
        assert span is not None
        turn = t.turn_at(span[0])
        assert turn is not None and turn.speaker.name == "Mary Major"
        assert t.locate("Revenue was $10.3 billion") is None

    def test_explicit_qa_marker(self) -> None:
        raw = "Operator\n\nHello.\n\nQuestions & Answers:\n\nOperator\n\nGo ahead.\n"
        t = parse_plain_transcript(
            raw, company=get_company("NVDA"), fiscal_year=2026, fiscal_quarter=3, reference="x"
        )
        assert [x.section for x in t.turns] == [Section.PREPARED_REMARKS, Section.QA]

    def test_roles_map_for_bare_names(self) -> None:
        raw = "Jensen Huang:\n\nThank you.\n"
        t = parse_plain_transcript(
            raw,
            company=get_company("NVDA"),
            fiscal_year=2026,
            fiscal_quarter=3,
            reference="x",
            roles={"Jensen Huang": "President and Chief Executive Officer"},
        )
        assert t.turns[0].speaker.role == "CEO"

    def test_sentence_inside_a_paragraph_is_not_a_speaker(self) -> None:
        raw = "John Doe -- CEO\n\nWe grew.\nStrong Demand\nContinued.\n"
        t = parse_plain_transcript(
            raw, company=get_company("NVDA"), fiscal_year=2026, fiscal_quarter=3, reference="x"
        )
        assert len(t.turns) == 1

    def test_no_speakers_is_an_error(self) -> None:
        with pytest.raises(ValueError, match="no speaker turns"):
            parse_plain_transcript(
                "just some text.",
                company=get_company("NVDA"),
                fiscal_year=2026,
                fiscal_quarter=3,
                reference="x",
            )

    def test_json_round_trip(self) -> None:
        t = sample()
        assert Transcript.model_validate_json(t.model_dump_json()) == t


class TestCfoCommentary:
    def test_nvidia_q3_fy26(self) -> None:
        t = transcript_from_cfo_commentary(release("NVDA", 2026, 3, "EX-99.2"), 2026, 3)
        assert t.call_id == "NVDA-FY2026-Q3"
        assert t.source.kind is SourceKind.SEC_FILING
        assert t.source.reference.endswith("/q3fy26cfocommentary.htm")
        assert len(t.turns) == 1
        assert (t.turns[0].speaker.name, t.turns[0].speaker.role) == ("Colette Kress", "CFO")
        assert t.turns[0].section is Section.PREPARED_REMARKS

    def test_text_is_narrative_only(self) -> None:
        t = transcript_from_cfo_commentary(release("NVDA", 2026, 3, "EX-99.2"), 2026, 3)
        assert t.text.startswith("CFO Commentary on Third Quarter Fiscal 2026 Results")
        assert "$57,006" not in t.text  # tables removed
        assert "safe harbor" not in t.text  # boilerplate removed
        assert t.locate(
            "Revenue for the third quarter was a record $57.0 billion, up 62% from a year ago and up 22% sequentially."
        )
        assert t.locate("Revenue is expected to be $65.0 billion, plus or minus 2%.")

    def test_wrong_exhibit_rejected(self) -> None:
        with pytest.raises(ValueError, match=r"99\.2"):
            transcript_from_cfo_commentary(release("NVDA", 2026, 3), 2026, 3)


class TestValidation:
    def test_overlapping_turns_rejected(self) -> None:
        t = sample()
        bad = t.model_dump()
        bad["turns"][1]["char_start"] = bad["turns"][0]["char_start"]
        with pytest.raises(ValidationError, match="out of order"):
            Transcript.model_validate(bad)
