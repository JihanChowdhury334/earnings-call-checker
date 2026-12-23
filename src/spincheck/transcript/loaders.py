"""Build Transcripts from NVIDIA CFO Commentary filings and from plain-text transcripts."""

from __future__ import annotations

import re
from dataclasses import dataclass

from spincheck.companies import Company
from spincheck.schema import FiscalPeriod, Section, Speaker
from spincheck.sources.press_release import EarningsDocument
from spincheck.text import html_to_text, normalize_text
from spincheck.transcript.model import (
    SourceKind,
    Transcript,
    TranscriptSource,
    Turn,
    make_call_id,
)

# ---- CFO Commentary (SEC filing) ----------------------------------------------------------

_CFO_START = re.compile(r"^CFO Commentary on .+$", re.MULTILINE)
_CFO_END = re.compile(
    r"^(?:_{3,}|For further information, contact:|Non-GAAP Measures)\s*$", re.MULTILINE
)


def transcript_from_cfo_commentary(
    doc: EarningsDocument, fiscal_year: int, fiscal_quarter: int
) -> Transcript:
    """The narrative of NVIDIA's CFO Commentary (tables removed) as one prepared-remarks turn.

    Boilerplate after the outlook (contacts, non-GAAP definitions, safe harbor) is left out:
    it contains no claims about results.
    """
    if doc.doc_type != "EX-99.2":
        raise ValueError("CFO commentary is filed as Exhibit 99.2")
    text = html_to_text(doc.html, drop_tables=True)
    start_m = _CFO_START.search(text)
    start = start_m.start() if start_m else 0
    end_m = _CFO_END.search(text, start)
    end = end_m.start() if end_m else len(text)
    body = text[start:end].rstrip()
    company = doc.company
    speaker = Speaker(name=company.cfo_name or "Chief Financial Officer", role="CFO")
    return Transcript(
        call_id=make_call_id(company.ticker, fiscal_year, fiscal_quarter),
        ticker=company.ticker,
        period=_period(fiscal_year, fiscal_quarter),
        source=TranscriptSource(
            kind=SourceKind.SEC_FILING,
            reference=doc.url,
            note="CFO Commentary (8-K Exhibit 99.2): written prepared remarks, tables removed",
        ),
        text=body,
        turns=[
            Turn(
                index=0,
                speaker=speaker,
                section=Section.PREPARED_REMARKS,
                char_start=0,
                char_end=len(body),
            )
        ],
    )


def _period(fy: int, fq: int) -> FiscalPeriod:
    return FiscalPeriod(fiscal_year=fy, fiscal_quarter=fq)


# ---- plain-text transcripts ---------------------------------------------------------------

# "Colette Kress -- Executive Vice President and Chief Financial Officer"
_HEADER_WITH_ROLE = re.compile(
    r"^(?P<name>[A-Z][A-Za-z.'\u2019\- ]{1,60}?)\s+(?:--|\u2014|\u2013|-)\s+(?P<role>\S.{1,100})$"
)
# "Operator" or "Jensen Huang:" alone on a line
_HEADER_NAME_ONLY = re.compile(r"^(?P<name>Operator|[A-Z][A-Za-z.'\u2019\- ]{1,60}?):?$")
_QA_MARKER = re.compile(
    r"^(?:Questions?\s*(?:&|and)\s*Answers?|Question-and-Answer Session|Q&A)\s*:?\s*$",
    re.IGNORECASE,
)
_PREPARED_MARKER = re.compile(r"^(?:Prepared Remarks|Presentation)\s*:?\s*$", re.IGNORECASE)
_OPERATOR_QA_HINT = re.compile(
    r"\b(?:question-and-answer|q&a|first question|questions? (?:will )?come from|"
    r"open (?:up )?the (?:call|line) for questions)\b",
    re.IGNORECASE,
)
_CFO_ROLE = re.compile(r"\b(?:CFO|Chief Financial Officer)\b", re.IGNORECASE)
_CEO_ROLE = re.compile(r"\b(?:CEO|Chief Executive Officer)\b", re.IGNORECASE)


@dataclass
class _PendingTurn:
    name: str
    role: str | None
    section: Section
    body_start: int | None = None
    body_end: int | None = None


def short_role(role: str | None) -> str | None:
    """'Executive Vice President and Chief Financial Officer' -> 'CFO'. Others kept as-is."""
    if role is None:
        return None
    if _CFO_ROLE.search(role):
        return "CFO"
    if _CEO_ROLE.search(role):
        return "CEO"
    return role.strip()


def parse_plain_transcript(
    raw: str,
    *,
    company: Company,
    fiscal_year: int,
    fiscal_quarter: int,
    reference: str,
    roles: dict[str, str] | None = None,
    source_kind: SourceKind = SourceKind.THIRD_PARTY,
) -> Transcript:
    """Parse a plain-text transcript.

    Expected layout (the common one for published transcripts):

        Prepared Remarks:            <- optional section marker
        Operator                     <- speaker line: a name alone, or "Name -- Role"
        Good afternoon...            <- what they said (one or more paragraphs)

        Colette Kress -- Executive Vice President and Chief Financial Officer
        Thanks, Toshiya...

        Questions & Answers:         <- optional; otherwise Q&A starts when the
                                        operator introduces the first question

    `roles` adds roles for speakers listed without one ({"Jensen Huang": "CEO"}).
    Speaker lines are only recognized right after a blank line (or at the start), so a
    sentence that happens to look like a name inside a paragraph is not mistaken for one.
    """
    text = normalize_text(raw)
    roles = roles or {}
    known_names = set(roles)
    turns: list[_PendingTurn] = []
    section = Section.PREPARED_REMARKS
    seen_executive = False

    pos = 0
    prev_blank = True
    for line in text.split("\n"):
        line_start = pos
        pos += len(line) + 1
        stripped = line.strip()
        if not stripped:
            prev_blank = True
            continue
        if _QA_MARKER.match(stripped):
            section = Section.QA
            prev_blank = True
            continue
        if _PREPARED_MARKER.match(stripped):
            section = Section.PREPARED_REMARKS
            prev_blank = True
            continue
        header = None
        if prev_blank and len(stripped) <= 120:
            header = _HEADER_WITH_ROLE.match(stripped) or _HEADER_NAME_ONLY.match(stripped)
            if header is not None and header.re is _HEADER_NAME_ONLY:
                name = header["name"]
                # A bare name line must be followed by speech, not be a short sentence.
                if not (
                    name == "Operator"
                    or name in known_names
                    or stripped.endswith(":")
                    or _looks_like_name(name)
                ):
                    header = None
        if header is not None:
            name = header["name"].strip().rstrip(":")
            role = header.groupdict().get("role") or roles.get(name)
            turns.append(_PendingTurn(name=name, role=role, section=section))
            prev_blank = False
            continue
        prev_blank = False
        if not turns:
            continue  # title lines before the first speaker
        cur = turns[-1]
        if cur.body_start is None:
            cur.body_start = line_start
        cur.body_end = line_start + len(line)
        # Operator handing over to questions: Q&A starts with the next turn.
        if cur.name == "Operator" and seen_executive and _OPERATOR_QA_HINT.search(stripped):
            section = Section.QA
        if cur.name != "Operator":
            seen_executive = True

    out: list[Turn] = []
    for t in turns:
        if t.body_start is None or t.body_end is None:
            continue
        out.append(
            Turn(
                index=len(out),
                speaker=Speaker(name=t.name, role=short_role(t.role)),
                section=t.section,
                char_start=t.body_start,
                char_end=t.body_end,
            )
        )
    if not out:
        raise ValueError("no speaker turns found; see parse_plain_transcript() for the layout")
    return Transcript(
        call_id=make_call_id(company.ticker, fiscal_year, fiscal_quarter),
        ticker=company.ticker,
        period=_period(fiscal_year, fiscal_quarter),
        source=TranscriptSource(kind=source_kind, reference=reference),
        text=text,
        turns=out,
    )


def _looks_like_name(s: str) -> bool:
    """2-4 capitalized words, no sentence punctuation: 'Jensen Huang', 'C.J. Muse'."""
    words = s.split()
    return 2 <= len(words) <= 4 and all(w[0].isupper() for w in words) and not s.endswith(".")
