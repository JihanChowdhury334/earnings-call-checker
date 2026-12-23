"""The committed gold set: valid records, verbatim quotes, citations that resolve."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from spincheck.evaluation.gold import GoldRecord, ReviewStatus, load_gold, save_gold
from spincheck.evaluation.review import describe_claim, render_sheet
from spincheck.schema import SpinFlag, VerdictStatus
from spincheck.schema.verdict import TableLocator, TextLocator
from spincheck.sources.press_release import EarningsDocument
from spincheck.text import normalize_text
from spincheck.transcript import transcript_from_cfo_commentary
from tests.helpers import release, release_manifest

ROOT = Path(__file__).resolve().parents[3]
REAL = ROOT / "eval/gold/NVDA-FY2026-Q3.jsonl"
SYNTHETIC = ROOT / "eval/gold/NVDA-synthetic.jsonl"


def doc_for_url(url: str) -> EarningsDocument:
    entry = next(m for m in release_manifest() if url.endswith("/" + m["filename"]))
    return release("NVDA", entry["fiscal_year"], entry["fiscal_quarter"], entry["doc_type"])


class TestRealGoldSet:
    def test_loads_with_unique_ids(self) -> None:
        records = load_gold(REAL)
        assert len(records) >= 40
        assert all(not r.synthetic for r in records)

    def test_quotes_are_verbatim_at_their_offsets(self) -> None:
        t = transcript_from_cfo_commentary(release("NVDA", 2026, 3, "EX-99.2"), 2026, 3)
        for r in load_gold(REAL):
            span = r.claim.source_span
            assert t.text[span.char_start : span.char_end] == span.quote, r.gold_id

    def test_table_and_text_citations_resolve(self) -> None:
        for r in load_gold(REAL) + load_gold(SYNTHETIC):
            for c in r.expected.citations:
                loc = c.locator
                if isinstance(loc, TableLocator):
                    doc = doc_for_url(c.document_url)
                    table, v = doc.find_cell(loc.table_title, loc.row_label, loc.column_label)
                    assert (table.title, v.column_label) == (loc.table_title, loc.column_label)
                elif isinstance(loc, TextLocator):
                    text = doc_for_url(c.document_url).text
                    assert text[loc.char_start : loc.char_end] == loc.quote, r.gold_id


class TestSyntheticGoldSet:
    def test_every_spin_flag_has_a_case_and_controls_exist(self) -> None:
        records = load_gold(SYNTHETIC)
        assert all(r.synthetic for r in records)
        flags = {f for r in records for f in r.expected.flags}
        assert flags == set(SpinFlag)
        assert any(r.expected.status is VerdictStatus.FALSE for r in records)
        assert sum(1 for r in records if r.expected.status is VerdictStatus.VERIFIED) >= 2

    def test_quotes_are_verbatim_in_committed_transcripts(self) -> None:
        for r in load_gold(SYNTHETIC):
            assert r.transcript_ref is not None
            text = normalize_text((ROOT / r.transcript_ref).read_text(encoding="utf-8"))
            span = r.claim.source_span
            assert text[span.char_start : span.char_end] == span.quote, r.gold_id


class TestGoldRecord:
    def test_ids_must_match(self) -> None:
        r = load_gold(REAL)[0]
        data = r.model_dump()
        data["expected"]["claim_id"] = "other"
        with pytest.raises(ValidationError, match="claim_id"):
            GoldRecord.model_validate(data)

    def test_synthetic_needs_transcript_ref(self) -> None:
        data = load_gold(SYNTHETIC)[0].model_dump()
        data["transcript_ref"] = None
        with pytest.raises(ValidationError, match="transcript"):
            GoldRecord.model_validate(data)

    def test_only_reviewed_records_are_scored(self) -> None:
        r = load_gold(REAL)[0]
        assert not r.scored
        assert r.model_copy(update={"review": ReviewStatus.VERIFIED}).scored
        assert not r.model_copy(update={"review": ReviewStatus.REJECTED}).scored

    def test_save_load_round_trip(self, tmp_path: Path) -> None:
        records = load_gold(SYNTHETIC)
        save_gold(tmp_path / "g.jsonl", records)
        assert load_gold(tmp_path / "g.jsonl") == records

    def test_duplicate_ids_rejected(self, tmp_path: Path) -> None:
        r = load_gold(REAL)[0]
        save_gold(tmp_path / "g.jsonl", [r, r])
        with pytest.raises(ValueError, match="duplicate"):
            load_gold(tmp_path / "g.jsonl")


class TestReviewSheet:
    def test_sheet_has_primer_links_and_checkboxes(self) -> None:
        records = load_gold(REAL)
        sheet = render_sheet("NVDA-FY2026-Q3", records)
        assert "## How to review" in sheet
        assert sheet.count("- [ ] Correct") == len(records)
        assert "https://www.sec.gov/Archives/edgar/data/1045810/" in sheet

    def test_plain_english_descriptions(self) -> None:
        by_id = {r.gold_id: r for r in load_gold(SYNTHETIC)}
        assert describe_claim(by_id["NVDA-FY2026-Q2-s05"].claim) == (
            "Gross margin rose 12 percentage points quarter over quarter (vs Q1 FY2026) "
            "in Q2 FY2026, hedged: 'nearly'."
        )
        assert describe_claim(by_id["NVDA-FY2027-Q3-s06"].claim) == (
            "Forecast: Gross margins for Q4 FY2027 between 71% and 72%."
        )
