"""The end-to-end quality gate: runs the real pipeline on real filings, offline.

If a change to extraction or the resolver starts calling true statements false, or stops
catching planted errors, this fails.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from spincheck.cli import main
from spincheck.evaluation.gold import load_gold
from spincheck.evaluation.pipeline import CallResult, ErrorKind, Outcome, evaluate_call, gold_recall
from spincheck.extract import extract_with_rules
from spincheck.official import OfficialData
from spincheck.pipeline import load_call
from spincheck.report import ClaimInput, build_report
from spincheck.report.html import call_data, render_site
from spincheck.sample import DEV_CALLS, HELD_OUT_CALLS, sample_client
from spincheck.schema import SpinFlag, VerdictStatus

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture(scope="module")
def data(tmp_path_factory: pytest.TempPathFactory) -> OfficialData:
    return OfficialData(sample_client(tmp_path_factory.mktemp("sample")), "NVDA")


def run(data: OfficialData, call_id: str, *, seed: bool = False) -> CallResult:
    ctx, t = load_call(data.client, call_id, data)
    assert t is not None
    return evaluate_call(ctx, t, lambda x: extract_with_rules(x, data.company), seed=seed)


@pytest.mark.parametrize("call_id", DEV_CALLS + HELD_OUT_CALLS)
def test_no_false_alarms_on_filed_numbers(data: OfficialData, call_id: str) -> None:
    result = run(data, call_id)
    assert len(result.verdicts) >= 30
    assert [v.explanation for _, v in result.false_alarms] == []


def test_planted_errors_are_caught(data: OfficialData) -> None:
    seeded = run(data, "NVDA-FY2026-Q4", seed=True).seeded
    big = [e for e in seeded if e.kind is not ErrorKind.ROUNDED_UP]
    assert len(big) > 40
    assert all(e.outcome is Outcome.CAUGHT for e in big)


def test_every_gold_claim_is_extracted(data: OfficialData) -> None:
    claims = [c for c, _ in run(data, "NVDA-FY2026-Q3").verdicts]
    assert gold_recall(load_gold(ROOT / "eval/gold/NVDA-FY2026-Q3.jsonl"), claims) == (47, [])


def test_lowered_margin_outlook_is_flagged(data: OfficialData) -> None:
    """Guided 74.0% for FY2027 Q3, then 71% to 72% for Q4, with no mention of the drop."""
    flagged = [
        c.source_span.quote
        for c, v in run(data, "NVDA-FY2027-Q3").verdicts
        if SpinFlag.GUIDANCE_CUT in v.flags
    ]
    assert set(flagged) == {
        "GAAP and non-GAAP gross margins are expected to be between 71.0% and 72.0%."
    }


def test_site_data_is_embedded_safely(data: OfficialData) -> None:
    ctx, t = load_call(data.client, "NVDA-FY2026-Q3", data)
    assert t is not None
    claims = extract_with_rules(t, data.company).claims
    report = build_report(
        ctx, [ClaimInput(c, t) for c in claims], claims_source="", transcript_source=""
    )
    call = call_data(ctx, t, report.checked)
    call["text"] = "</script>" + call["text"]
    page = render_site([call])
    assert page.count("</script>") == 1
    payload = page.split("const D=", 1)[1].split(";\nconst $", 1)[0]
    assert len(json.loads(payload)["calls"][0]["claims"]) == len(claims)


def test_check_command(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--sample", "check", "Revenue was $59.0 billion."]) == 0
    out = capsys.readouterr().out
    assert out.startswith(VerdictStatus.FALSE.value.upper())
    assert "https://www.sec.gov/" in out
