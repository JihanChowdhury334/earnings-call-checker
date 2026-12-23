"""End-to-end evaluation: transcript in, verdicts out, on real filings.

Three questions, none of which needs hand labels:

- False alarms: CFO commentary is reviewed by lawyers and filed with the SEC, so its numbers
  should be right. A "false" or "rounded up" verdict there is almost surely our mistake.
- Coverage: how many of the dollar and percent figures in the text ended up in a claim.
- Seeded errors: change one number or direction in the text, run the whole pipeline again,
  and see whether that claim is still called verified.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from enum import StrEnum

from spincheck.evaluation.gold import GoldRecord
from spincheck.extract import Grounded, LLMError
from spincheck.resolve import CallContext, resolve
from spincheck.resolve.numbers import FAVORABLE, stated_step
from spincheck.schema import Claim, Metric, SpinFlag, Unit, ValueKind, Verdict, VerdictStatus
from spincheck.transcript import Transcript

Extract = Callable[[Transcript], Grounded]

_FIGURE = re.compile(
    r"(?P<tol>plus or minus )?(?:\$(?P<usd>\d[\d,]*(?:\.\d+)?)|(?P<pct>\d+(?:\.\d+)?)%)"
)
_OPPOSITE = {
    "up": "down", "down": "up", "increased": "decreased", "decreased": "increased",
    "grew": "declined", "declined": "grew", "rose": "fell", "fell": "rose",
}  # fmt: skip


class ErrorKind(StrEnum):
    WRONG_NUMBER = "wrong_number"  # about 10% off
    ROUNDED_UP = "rounded_up"  # one last digit too flattering: 62% said as 63%
    WRONG_DIRECTION = "wrong_direction"  # "up 62%" said as "down 62%"


class Outcome(StrEnum):
    CAUGHT = "caught"  # no longer verified
    MISSED = "missed"  # still verified
    LOST = "lost"  # the claim wasn't extracted from the changed text


@dataclass(frozen=True)
class SeededError:
    claim_id: str
    kind: ErrorKind
    before: str
    after: str
    outcome: Outcome


@dataclass
class CallResult:
    call_id: str
    verdicts: list[tuple[Claim, Verdict]]
    rejected: dict[str, int]
    figures: int
    figures_captured: int
    seeded: list[SeededError] = field(default_factory=list)

    @property
    def statuses(self) -> Counter[VerdictStatus]:
        return Counter(v.status for _, v in self.verdicts)

    @property
    def false_alarms(self) -> list[tuple[Claim, Verdict]]:
        """Number-level flags. Quiet guidance cuts are a finding about wording, not an error."""
        return [
            (c, v)
            for c, v in self.verdicts
            if v.status is VerdictStatus.FALSE
            or any(f is not SpinFlag.GUIDANCE_CUT for f in v.flags)
        ]


def figure_coverage(t: Transcript, claims: list[Claim]) -> tuple[int, int]:
    """(captured, all) dollar and percent figures. "Plus or minus 2%" is part of a forecast."""
    captured = total = 0
    for m in _FIGURE.finditer(t.text):
        if m["tol"]:
            continue
        total += 1
        money = m["usd"] is not None
        number = float((m["usd"] or m["pct"]).replace(",", ""))
        for c in claims:
            s = c.source_span
            if not s.char_start <= m.start() < s.char_end:
                continue
            unit = c.value.unit if c.value else c.guidance_range.unit if c.guidance_range else None
            if unit is None or (unit in (Unit.USD, Unit.USD_PER_SHARE)) is not money:
                continue
            said = (
                {abs(c.value.number)}
                if c.value
                else {c.guidance_range.low, c.guidance_range.high}
                if c.guidance_range
                else set()
            )
            if number in said:
                captured += 1
                break
    return captured, total


def _same_claim(a: Claim, b: Claim) -> bool:
    kind_a = a.value.kind if a.value else None
    kind_b = b.value.kind if b.value else None
    fields = ["metric", "segment", "basis", "period", "claim_type"]
    if a.metric is Metric.OTHER:
        fields.append("metric_raw")
    return (
        kind_a is kind_b
        and a.comparison.type is b.comparison.type
        and all(getattr(a, f) == getattr(b, f) for f in fields)
    )


def _number_span(claim: Claim) -> tuple[int, int, str] | None:
    """Where the claim's number sits in its quote; None if it appears more than once."""
    v = claim.value
    if v is None or v.unit is Unit.PERCENTAGE_POINTS:
        return None
    money = v.unit in (Unit.USD, Unit.USD_PER_SHARE)
    hits = [
        m
        for m in _FIGURE.finditer(claim.source_span.quote)
        if not m["tol"]
        and (m["usd"] is not None) is money
        and float((m["usd"] or m["pct"]).replace(",", "")) == abs(v.number)
    ]
    if len(hits) != 1:
        return None
    group = "usd" if money else "pct"
    return hits[0].start(group), hits[0].end(group), hits[0][group]


def _variants(claim: Claim) -> list[tuple[ErrorKind, str]]:
    """The claim's sentence with one thing changed."""
    span = _number_span(claim)
    v = claim.value
    if span is None or v is None:
        return []
    start, end, text = span
    quote = claim.source_span.quote
    decimals = len(text.split(".")[1]) if "." in text else 0
    step = stated_step(v.number, text)
    size = abs(v.number)

    def with_number(n: float) -> str:
        return f"{quote[:start]}{n:.{decimals}f}{quote[end:]}"

    out = [(ErrorKind.WRONG_NUMBER, with_number(size + max(3 * step, 0.1 * size)))]
    favorable = FAVORABLE[claim.metric]
    if favorable and v.kind is not ValueKind.LEVEL and v.number < 0:
        favorable = -favorable  # a smaller decline is the flattering version
    if favorable and claim.claim_type.value == "actual" and size - step > 0:
        out.append((ErrorKind.ROUNDED_UP, with_number(size + favorable * step)))
    if v.kind is ValueKind.CHANGE_PCT:
        before = re.search(r"(\w+)( by)? $", quote[:start])
        if before and before[1].casefold() in _OPPOSITE:
            word = _OPPOSITE[before[1].casefold()]
            swapped = quote[: before.start(1)] + word + quote[before.end(1) :]
            out.append((ErrorKind.WRONG_DIRECTION, swapped))
    return out


def _replace(t: Transcript, claim: Claim, sentence: str) -> Transcript:
    s = claim.source_span
    shift = len(sentence) - len(s.quote)
    data = t.model_dump()
    data["text"] = t.text[: s.char_start] + sentence + t.text[s.char_end :]
    for turn in data["turns"]:
        if turn["char_start"] > s.char_start:
            turn["char_start"] += shift
        if turn["char_end"] >= s.char_end:
            turn["char_end"] += shift
    return Transcript.model_validate(data)


def seed_errors(
    ctx: CallContext, t: Transcript, verified: list[Claim], extract: Extract, workers: int = 1
) -> list[SeededError]:
    def check(claim: Claim, kind: ErrorKind, sentence: str) -> SeededError:
        changed = _replace(t, claim, sentence)
        try:
            claims = extract(changed).claims
        except LLMError:  # an unusable reply finds nothing
            claims = []
        found = next(
            (
                c
                for c in claims
                if c.source_span.quote == sentence and _same_claim(c, claim)
                and c.value != claim.value
            ),
            None,
        )  # fmt: skip
        if found is None:
            outcome = Outcome.LOST
        elif resolve(found, ctx, changed).status is VerdictStatus.VERIFIED:
            outcome = Outcome.MISSED
        else:
            outcome = Outcome.CAUGHT
        return SeededError(claim.claim_id, kind, claim.source_span.quote, sentence, outcome)

    jobs = [(c, kind, sentence) for c in verified for kind, sentence in _variants(c)]
    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(lambda job: check(*job), jobs))


def evaluate_call(
    ctx: CallContext, t: Transcript, extract: Extract, *, seed: bool, workers: int = 1
) -> CallResult:
    grounded = extract(t)
    verdicts = [(c, resolve(c, ctx, t)) for c in grounded.claims]
    captured, figures = figure_coverage(t, grounded.claims)
    result = CallResult(t.call_id, verdicts, grounded.reject_counts, figures, captured)
    if seed:
        verified = [c for c, v in verdicts if v.status is VerdictStatus.VERIFIED]
        result.seeded = seed_errors(ctx, t, verified, extract, workers)
    return result


def gold_recall(records: list[GoldRecord], claims: list[Claim]) -> tuple[int, list[str]]:
    """How many gold claims were extracted with the right metric, period, number and comparison.

    Basis isn't compared: the draft gold set labels it inconsistently for revenue forecasts.
    """

    def key(c: Claim) -> tuple[object, ...]:
        v = c.value
        number = (v.kind, v.number, v.unit, v.scale) if v else None
        return c.claim_type, c.metric, c.segment, c.period, number, c.comparison.type, c.direction

    missed: list[str] = []
    for r in records:
        s = r.claim.source_span
        if not any(
            key(c) == key(r.claim)
            and c.source_span.char_start < s.char_end
            and s.char_start < c.source_span.char_end
            for c in claims
        ):
            missed.append(r.gold_id)
    return len(records) - len(missed), missed


def summarize(results: list[CallResult]) -> dict[str, object]:
    statuses: Counter[str] = Counter()
    flags: Counter[str] = Counter()
    rejected: Counter[str] = Counter()
    seeded: dict[ErrorKind, Counter[str]] = {k: Counter() for k in ErrorKind}
    for r in results:
        statuses.update(s.value for s in r.statuses.elements())
        flags.update(f.value for _, v in r.verdicts for f in v.flags)
        rejected.update(r.rejected)
        for e in r.seeded:
            seeded[e.kind][e.outcome.value] += 1
    return {
        "calls": [r.call_id for r in results],
        "claims": sum(len(r.verdicts) for r in results),
        "verdicts": dict(statuses),
        "flags": dict(flags),
        "false_alarms": sum(len(r.false_alarms) for r in results),
        "figures": sum(r.figures for r in results),
        "figures_captured": sum(r.figures_captured for r in results),
        "drafts_rejected": dict(rejected),
        "seeded_errors": {
            k.value: {"n": c.total(), **{o.value: c[o.value] for o in Outcome}}
            for k, c in seeded.items()
        },
    }
