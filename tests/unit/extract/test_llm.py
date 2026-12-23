"""Grounding and the LLM extractor, against a fake endpoint: no network, no key."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from spincheck.companies import get_company
from spincheck.extract import ChatCompletionsClient, LLMError, extract_with_llm
from spincheck.extract.draft import DraftBatch
from spincheck.extract.llm import passages
from spincheck.schema import Direction
from spincheck.transcript import Transcript, parse_plain_transcript

SENTENCE = "Gaming revenue was down 13% sequentially."
DRAFT: dict[str, Any] = {
    "quote": SENTENCE,
    "claim_type": "actual",
    "metric": "revenue",
    "metric_raw": "Gaming revenue",
    "segment": "gaming",
    "basis": "unspecified",
    "period": "this_quarter",
    "value_kind": "change_pct",
    "number": 13,
    "unit": "percent",
    "scale": "one",
    "range_low": None,
    "range_high": None,
    "comparison": "qoq",
    "direction": "down",
    "approximation": "exact",
    "hedge_words": [],
}


def transcript() -> Transcript:
    return parse_plain_transcript(
        "Operator\nRevenue was $1 billion, says the operator.\n\n"
        f"Colette Kress -- Chief Financial Officer\n{SENTENCE}",
        company=get_company("NVDA"),
        fiscal_year=2026,
        fiscal_quarter=1,
        reference="test",
    )


class FakeLLM:
    def __init__(self, *replies: tuple[int, Any]) -> None:
        self.replies = list(replies)
        self.requests: list[dict[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(json.loads(request.content))
        status, claims = self.replies.pop(0)
        message = {"content": json.dumps({"claims": claims})}
        body = {
            "choices": [{"message": message, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 20},
        }
        return httpx.Response(status, json=body)


def client(fake: FakeLLM, cache: Path | None = None) -> ChatCompletionsClient:
    return ChatCompletionsClient(
        "https://openrouter.ai/api/v1",
        "test-key",
        "test-model",
        cache_dir=cache,
        transport=httpx.MockTransport(fake),
        sleep=lambda s: None,
    )


def test_draft_becomes_a_grounded_claim() -> None:
    fake = FakeLLM((200, [DRAFT]))
    t = transcript()
    [claim] = extract_with_llm(t, get_company("NVDA"), client(fake)).claims
    span = claim.source_span
    assert t.text[span.char_start : span.char_end] == SENTENCE
    assert claim.value is not None and claim.value.number == -13
    assert claim.direction is Direction.DOWN
    # Q1's prior quarter is Q4 of the year before: worked out by code, not the model.
    base = claim.comparison.baseline_period
    assert base is not None and (base.fiscal_year, base.fiscal_quarter) == (2025, 4)
    assert claim.extraction_meta is not None and claim.extraction_meta.model == "test-model"


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"quote": "Gaming revenue fell 13% sequentially."}, "quote_not_in_transcript"),
        ({"quote": "Revenue was $1 billion, says the operator."}, "quote_not_in_transcript"),
        ({"number": 14}, "number_not_in_quote"),
        ({"segment": "robotics"}, "unknown_segment"),
        ({"unit": "usd"}, "fails_schema"),
        ({}, "duplicate"),
    ],
)
def test_unsupported_drafts_are_rejected(change: dict[str, Any], reason: str) -> None:
    fake = FakeLLM((200, [DRAFT, {**DRAFT, **change}]))
    got = extract_with_llm(transcript(), get_company("NVDA"), client(fake))
    assert len(got.claims) == 1
    assert got.reject_counts == {reason: 1}


def test_request_asks_for_strict_json_and_private_hosts() -> None:
    fake = FakeLLM((200, []))
    extract_with_llm(transcript(), get_company("NVDA"), client(fake))
    [body] = fake.requests  # the operator's turn is never sent
    assert body["response_format"]["json_schema"]["strict"] is True
    assert body["provider"] == {"require_parameters": True, "data_collection": "deny"}


def test_schema_is_valid_for_strict_mode() -> None:
    schema = DraftBatch.model_json_schema()
    for obj in (schema, schema["$defs"]["DraftClaim"]):
        assert obj["additionalProperties"] is False
        assert set(obj["required"]) == set(obj["properties"])


def test_retries_then_caches(tmp_path: Path) -> None:
    fake = FakeLLM((429, []), (200, [DRAFT]))
    c = client(fake, tmp_path)
    for _ in range(2):
        assert len(extract_with_llm(transcript(), get_company("NVDA"), c).claims) == 1
    assert (c.usage.requests, c.usage.cache_hits, c.usage.input_tokens) == (2, 1, 100)


def test_bad_key_fails_at_once() -> None:
    fake = FakeLLM((401, []))
    with pytest.raises(LLMError, match="401"):
        extract_with_llm(transcript(), get_company("NVDA"), client(fake))
    assert len(fake.requests) == 1


def test_passages_keep_paragraphs_whole() -> None:
    text = "\n\n".join(["a" * 40, "b" * 40, "c" * 40])
    assert passages(text, limit=90) == ["a" * 40 + "\n\n" + "b" * 40, "c" * 40]
