"""Deterministic resolution: one Claim in, one cited Verdict out. No AI here.

The resolver answers two questions for each claim:
1. Is the number right? (verified / false / unverifiable / not_checkable)
2. Is it spun? (rounding_up, non_gaap_gap, cherry_picked_comparison, guidance_cut)

Rule ids (Verdict.rule_ids) name every check that decided the outcome, so a wrong verdict
can be traced to one rule. Thresholds are module constants, recorded in DECISIONS.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from spincheck.guidance import GuidanceRecord
from spincheck.resolve.context import CallContext
from spincheck.resolve.lookup import Figure, level, levels
from spincheck.resolve.numbers import (
    FAVORABLE,
    Match,
    compare,
    pct_change,
    pct_change_precision,
    stated_step,
)
from spincheck.schema import (
    Basis,
    Citation,
    Claim,
    ClaimType,
    ComparisonType,
    Direction,
    FiscalPeriod,
    Metric,
    SpinFlag,
    Unit,
    ValueKind,
    Verdict,
    VerdictStatus,
)
from spincheck.sources.press_release import GuidanceItem
from spincheck.transcript import Transcript

NON_GAAP_GAP_RELATIVE = 0.05  # D-041: non-GAAP must differ from GAAP by 5%+ to flag ...
NON_GAAP_GAP_POINTS = 1.0  # ... or by 1+ point for margins and rates
CHERRY_PICK_MIN_PCT = 2.0  # D-039
CHERRY_PICK_MIN_PTS = 0.5  # D-039
GUIDANCE_STEP_MIN_PTS = 0.5  # D-040: margin outlook this much below last quarter's
FLAT_PCT = 0.5  # "flat" means within half a percent ...
FLAT_PTS = 0.1  # ... or a tenth of a point
RECORD_MIN_HISTORY = 4  # need a year of earlier quarters to call something a record
STEP_METRICS = {Metric.GROSS_MARGIN, Metric.OPERATING_MARGIN}

_YOY_WORDS = ("year ago", "year-over-year", "year over year", "y/y", "last year", "prior year")
_QOQ_WORDS = (
    "sequential",
    "quarter ago",
    "prior quarter",
    "last quarter",
    "q/q",
    "previous quarter",
)
_ACK_WORDS = ("lower", "down", "declin", "below", "reduc", "compress", "headwind", "cut", "less")

PERCENT_UNITS = (Unit.PERCENT, Unit.PERCENTAGE_POINTS)


@dataclass
class _Draft:
    status: VerdictStatus
    explanation: list[str]
    official: float | None = None
    unit: Unit | None = None
    citations: list[Citation] = field(default_factory=list)
    flags: list[SpinFlag] = field(default_factory=list)
    rules: list[str] = field(default_factory=list)
    item: GuidanceItem | None = None  # guidance claims: the matched outlook line

    def cite(self, *figs: Figure) -> None:
        for f in figs:
            for c in f.citations:
                if c not in self.citations:
                    self.citations.append(c)

    def verdict(self, claim: Claim) -> Verdict:
        status = self.status
        if self.flags and status is VerdictStatus.VERIFIED:
            status = VerdictStatus.MISLEADING
        return Verdict(
            claim_id=claim.claim_id,
            status=status,
            flags=self.flags,
            official_value=self.official,
            official_unit=self.unit if self.official is not None else None,
            rule_ids=self.rules,
            explanation=" ".join(self.explanation),
            citations=self.citations,
        )


def _is_money(unit: Unit) -> bool:
    return unit in (Unit.USD, Unit.USD_PER_SHARE)


def _unverifiable(why: str, rule: str) -> _Draft:
    return _Draft(VerdictStatus.UNVERIFIABLE, [why], rules=[rule])


def surroundings(claim: Claim, transcript: Transcript | None) -> str:
    """The paragraph holding the claim (D-042): what else the speaker said right there.

    Without a transcript, only the quote itself.
    """
    span = claim.source_span
    if transcript is None or transcript.text[span.char_start : span.char_end] != span.quote:
        return span.quote
    text = transcript.text
    start = text.rfind("\n\n", 0, span.char_start)
    end = text.find("\n\n", span.char_end)
    turn = transcript.turn_at(span.char_start)
    lo = max(start + 2 if start >= 0 else 0, turn.char_start if turn else 0)
    hi = min(end if end >= 0 else len(text), turn.char_end if turn else len(text))
    return text[lo:hi]


def resolve(claim: Claim, ctx: CallContext, transcript: Transcript | None = None) -> Verdict:
    """`transcript`: the call's text, so rules can see what was said around the quote."""
    nearby = surroundings(claim, transcript)
    if claim.claim_type is ClaimType.GUIDANCE:
        d = _guidance(claim, ctx)
    elif claim.comparison.type is ComparisonType.VS_RECORD:
        d = _record(claim, ctx)
    elif claim.value is None or claim.value.kind is ValueKind.LEVEL:
        if claim.value is None and claim.direction is not None:
            d = _change(claim, ctx)
        elif claim.value is None:
            d = _Draft(VerdictStatus.NOT_CHECKABLE, ["No number or direction to check."])
        else:
            d = _level(claim, ctx)
    else:
        d = _change(claim, ctx)
    if d.status is VerdictStatus.VERIFIED or d.status is VerdictStatus.MISLEADING:
        _cherry_pick(claim, ctx, d, nearby)
    if d.status is VerdictStatus.VERIFIED and claim.claim_type is ClaimType.GUIDANCE:
        _guidance_cut(claim, ctx, d, nearby)
    return d.verdict(claim)


# ---- levels -------------------------------------------------------------------------------


def _level(claim: Claim, ctx: CallContext) -> _Draft:
    v = claim.value
    assert v is not None
    figs = levels(
        ctx,
        claim.metric,
        claim.period,
        claim.basis,
        segment=claim.segment,
        raw_label=claim.metric_raw,
    )
    if not figs:
        return _unverifiable(
            f"No official {claim.metric_raw} for {claim.period.label()} in the release, "
            "earlier releases or XBRL filed before the call.",
            "R-LEVEL-NOT-FOUND",
        )
    stated = v.base_value
    step = stated_step(
        v.number, claim.source_span.quote, v.scale.multiplier, money=_is_money(v.unit)
    )
    fav = FAVORABLE[claim.metric]

    def check(f: Figure) -> Match:
        return compare(
            stated,
            f.value,
            step=step,
            approximation=claim.approximation,
            favorable=fav,
            official_precision=f.precision,
        ).match

    primary_basis = Basis.GAAP if Basis.GAAP in figs else next(iter(figs))
    primary = figs[primary_basis]
    m = check(primary)
    if claim.metric is Metric.OTHER and stated * primary.value < 0:
        # A cash-flow table prints a gain in parentheses, because it is subtracted there (F-022).
        return _unverifiable(
            f"Official {primary.label} has the opposite sign, which may only be how the table "
            "presents it.",
            "R-LEVEL-SIGN",
        )
    d = _Draft(VerdictStatus.VERIFIED, [], primary.value, primary.unit, rules=["R-LEVEL"])
    d.cite(primary)
    said = claim.source_span.quote
    src = f"Official {primary.label}" + (f" ({primary.how})" if primary.how else "")

    # Unlabeled number that only matches the adjusted (non-GAAP) figure.
    ng = figs.get(Basis.NON_GAAP)
    if (
        m is not Match.OK
        and claim.basis is Basis.UNSPECIFIED
        and primary_basis is Basis.GAAP
        and ng is not None
        and check(ng) is Match.OK
    ):
        d.cite(ng)
        gap = _gap(primary, ng)
        if gap and (ng.value - primary.value) * fav > 0:
            d.flags.append(SpinFlag.NON_GAAP_GAP)
            d.rules.append("S-NON-GAAP-GAP")
            d.explanation.append(
                f"The number said matches the non-GAAP figure {ng.label}, but it wasn't "
                f"labeled non-GAAP; the official GAAP figure is {primary.label}."
            )
        else:
            d.explanation.append(
                f"Matches the non-GAAP figure {ng.label}; GAAP is {primary.label}, close enough "
                "that the label doesn't change the picture."
            )
        return d
    _apply_match(d, m, src, said)
    return d


def _gap(gaap: Figure, ng: Figure) -> bool:
    if gaap.unit in PERCENT_UNITS:
        return abs(ng.value - gaap.value) >= NON_GAAP_GAP_POINTS
    return abs(ng.value - gaap.value) >= NON_GAAP_GAP_RELATIVE * abs(gaap.value)


def _apply_match(d: _Draft, m: Match, src: str, said: str) -> None:
    """`src` states the official figure, e.g. "Official $57,006M"."""
    if m is Match.OK:
        d.explanation.append(f"{src}, which matches what was said at the precision it was said.")
    elif m is Match.ROUNDED_DOWN:
        d.rules.append("R-ROUNDED-DOWN")
        d.explanation.append(f"{src}; the speaker rounded down (cautious, not spin).")
    elif m is Match.ROUNDED_UP:
        d.flags.append(SpinFlag.ROUNDING_UP)
        d.rules.append("S-ROUNDING-UP")
        d.explanation.append(
            f"{src}, which doesn't round to the number said: it was rounded up past the true value."
        )
    else:
        d.status = VerdictStatus.FALSE
        d.rules.append("R-MISMATCH")
        d.explanation.append(f"{src}, which contradicts the number said.")


# ---- changes ------------------------------------------------------------------------------


def _baseline(claim: Claim, ctx: CallContext, cmp: ComparisonType) -> FiscalPeriod | None:
    if cmp is claim.comparison.type and claim.comparison.baseline_period is not None:
        return claim.comparison.baseline_period
    p = claim.period
    if p.fiscal_quarter is None:
        return FiscalPeriod(fiscal_year=p.fiscal_year - 1, span=p.span)
    if cmp is ComparisonType.YOY:
        return FiscalPeriod(
            fiscal_year=p.fiscal_year - 1, fiscal_quarter=p.fiscal_quarter, span=p.span
        )
    if cmp is ComparisonType.QOQ:
        q = ctx.calendar.previous_quarter(p.fiscal_year, p.fiscal_quarter)
        return FiscalPeriod(fiscal_year=q.fiscal_year, fiscal_quarter=q.fiscal_quarter)
    return None


@dataclass(frozen=True)
class _Change:
    value: float  # percent or points
    unit: Unit
    precision: float
    new: Figure
    old: Figure


def _compute_change(
    claim: Claim, ctx: CallContext, cmp: ComparisonType, basis: Basis, kind: ValueKind
) -> _Change | None:
    base = _baseline(claim, ctx, cmp)
    if base is None:
        return None
    new = level(
        ctx, claim.metric, claim.period, basis, segment=claim.segment, raw_label=claim.metric_raw
    )
    old = level(ctx, claim.metric, base, basis, segment=claim.segment, raw_label=claim.metric_raw)
    if new is None or old is None or old.value == 0:
        return None
    if new.unit in PERCENT_UNITS or kind is ValueKind.CHANGE_PP:
        return _Change(
            new.value - old.value, Unit.PERCENTAGE_POINTS, new.precision + old.precision, new, old
        )
    if kind is ValueKind.CHANGE_ABS:
        return _Change(new.value - old.value, new.unit, new.precision + old.precision, new, old)
    return _Change(
        pct_change(new.value, old.value),
        Unit.PERCENT,
        pct_change_precision(new.value, old.value, new.precision, old.precision),
        new,
        old,
    )


def _bases(claim: Claim) -> list[Basis]:
    return [Basis.GAAP, Basis.NON_GAAP] if claim.basis is Basis.UNSPECIFIED else [claim.basis]


def _change(claim: Claim, ctx: CallContext) -> _Draft:
    cmp = claim.comparison.type
    if (
        cmp not in (ComparisonType.YOY, ComparisonType.QOQ)
        and claim.comparison.baseline_period is None
    ):
        return _unverifiable(
            "The comparison period isn't clear enough to check.", "R-CHANGE-NO-BASE"
        )
    kind = claim.value.kind if claim.value is not None else ValueKind.CHANGE_PCT
    changes = [
        (b, c)
        for b in _bases(claim)
        if (c := _compute_change(claim, ctx, cmp, b, kind)) is not None
    ]
    if not changes:
        return _unverifiable(
            f"Couldn't find both official values for {claim.metric_raw} to compute the change.",
            "R-CHANGE-NOT-FOUND",
        )
    fav = FAVORABLE[claim.metric]
    best: _Draft | None = None
    for _, ch in changes:
        d = _Draft(VerdictStatus.VERIFIED, [], ch.value, ch.unit, rules=["R-CHANGE"])
        d.cite(ch.new, ch.old)
        src = f"{ch.new.label} vs {ch.old.label} is a change of {ch.value:+.2f}" + (
            "%"
            if ch.unit is Unit.PERCENT
            else (" pts" if ch.unit is Unit.PERCENTAGE_POINTS else "")
        )
        if claim.value is None:
            _direction_only(d, claim, ch, src)
        else:
            stated = claim.value.number * (
                1.0 if ch.unit in PERCENT_UNITS else claim.value.scale.multiplier
            )
            if claim.direction is Direction.DOWN and stated > 0:
                stated = -stated  # "down 1%" said with a positive number
            step = stated_step(
                claim.value.number, claim.source_span.quote, money=_is_money(claim.value.unit)
            )
            if ch.unit not in PERCENT_UNITS:
                step *= claim.value.scale.multiplier
            result = compare(
                stated,
                ch.value,
                step=step,
                approximation=claim.approximation,
                favorable=fav,
                official_precision=ch.precision,
            )
            _apply_match(d, result.match, src, claim.source_span.quote)
        if d.status is VerdictStatus.VERIFIED and not d.flags:
            return d
        best = best or d
    assert best is not None
    return best


def _direction_of(value: float, unit: Unit) -> Direction:
    flat = FLAT_PTS if unit is Unit.PERCENTAGE_POINTS else FLAT_PCT
    if abs(value) <= flat:
        return Direction.FLAT
    return Direction.UP if value > 0 else Direction.DOWN


def _direction_only(d: _Draft, claim: Claim, ch: _Change, src: str) -> None:
    actual = _direction_of(ch.value, ch.unit)
    d.rules.append("R-DIRECTION")
    if actual is claim.direction:
        d.explanation.append(f"{src}: {actual.value}, as said.")
    elif actual is Direction.FLAT and abs(ch.value) <= ch.precision:
        # Both figures print the same; the move is hidden by their rounding (F-018).
        d.status = VerdictStatus.UNVERIFIABLE
        d.rules.append("R-DIRECTION-WITHIN-ROUNDING")
        d.explanation.append(f"{src}: too small to see at the precision the filings print.")
    else:
        d.status = VerdictStatus.FALSE
        d.explanation.append(
            f"{src}: {actual.value}, not {claim.direction.value if claim.direction else '?'}."
        )


# ---- records ------------------------------------------------------------------------------


def _record(claim: Claim, ctx: CallContext) -> _Draft:
    if claim.period.fiscal_quarter is None:
        return _unverifiable(
            "Record full years aren't checked: only quarterly history is on file.",
            "R-RECORD-ANNUAL",
        )
    basis = Basis.GAAP if claim.basis is Basis.UNSPECIFIED else claim.basis
    current = level(
        ctx, claim.metric, claim.period, basis, segment=claim.segment, raw_label=claim.metric_raw
    )
    if current is None:
        return _unverifiable(
            f"No official {claim.metric_raw} for {claim.period.label()}.", "R-RECORD-NOT-FOUND"
        )
    earlier: list[tuple[FiscalPeriod, Figure]] = []
    for q in ctx.calendar.quarters:
        if (q.fiscal_year, q.fiscal_quarter) >= (
            claim.period.fiscal_year,
            claim.period.fiscal_quarter,
        ):
            continue
        p = FiscalPeriod(fiscal_year=q.fiscal_year, fiscal_quarter=q.fiscal_quarter)
        f = level(ctx, claim.metric, p, basis, segment=claim.segment, raw_label=claim.metric_raw)
        if f is not None:
            earlier.append((p, f))
    if len(earlier) < RECORD_MIN_HISTORY:
        return _unverifiable(
            f"Only {len(earlier)} earlier quarters of {claim.metric_raw} on file; too few to "
            "confirm a record.",
            "R-RECORD-SHORT-HISTORY",
        )
    top_p, top = max(earlier, key=lambda pf: pf[1].value)
    d = _Draft(VerdictStatus.VERIFIED, [], current.value, current.unit, rules=["R-RECORD"])
    d.cite(current, top)
    first = earlier[0][0]  # calendar order: oldest first
    span = f"{len(earlier)} earlier quarters back to {first.label().split(' (')[0]}"
    if current.value > top.value:
        d.explanation.append(
            f"{current.label} is above every earlier quarter on file ({span}); the previous "
            f"high was {top.label} in {top_p.label().split(' (')[0]}."
        )
    else:
        d.status = VerdictStatus.FALSE
        d.explanation.append(
            f"Not a record: {top.label} in {top_p.label().split(' (')[0]} was higher than "
            f"{current.label}."
        )
    return d


# ---- guidance -----------------------------------------------------------------------------


def _outlook(claim: Claim, ctx: CallContext) -> list[GuidanceItem]:
    out = []
    for doc in ctx.same_day:
        for g in doc.guidance:
            if g.metric is not claim.metric or g.target != claim.period:
                continue
            if claim.basis is not Basis.UNSPECIFIED and g.basis is not claim.basis:
                continue
            out.append(g)
    return sorted(out, key=lambda g: g.basis is not Basis.GAAP)


def _guidance(claim: Claim, ctx: CallContext) -> _Draft:
    items = _outlook(claim, ctx)
    if not items:
        return _unverifiable(
            f"No {claim.metric_raw} outlook for {claim.period.label()} in the same-day release.",
            "R-GUIDANCE-NOT-FOUND",
        )
    release = ctx.press_release or ctx.same_day[0]
    fav = FAVORABLE[claim.metric]
    item = items[0]
    d = _Draft(VerdictStatus.VERIFIED, [], item.midpoint, item.unit, rules=["R-GUIDANCE"])
    d.citations.append(release.guidance_citation(item))
    quote = claim.source_span.quote
    if claim.guidance_range is not None:
        g = claim.guidance_range
        mult = g.scale.multiplier
        money = _is_money(g.unit)
        step = min(stated_step(n, quote, mult, money=money) for n in (g.low, g.high))
        ok = all(
            compare(s, o, step=step, approximation=claim.approximation, favorable=0).match
            is Match.OK
            for s, o in ((g.low * mult, item.low), (g.high * mult, item.high))
        )
        m = Match.OK if ok else Match.WRONG
    else:
        assert claim.value is not None
        v = claim.value
        step = stated_step(v.number, quote, v.scale.multiplier, money=_is_money(v.unit))
        m = compare(
            claim.value.base_value,
            item.midpoint,
            step=step,
            approximation=claim.approximation,
            favorable=fav,
        ).match
    _apply_match(d, m, f'The outlook ("{item.sentence.lstrip(chr(0x2022))}")', quote)
    d.item = item
    return d


def _acknowledged(text: str) -> bool:
    t = text.casefold()
    return any(w in t for w in _ACK_WORDS)


def _guidance_cut(claim: Claim, ctx: CallContext, d: _Draft, nearby: str) -> None:
    fav = FAVORABLE[claim.metric]
    item = d.item
    if item is None or fav == 0 or _acknowledged(nearby):
        return
    prior: GuidanceRecord | None = None
    why = ""
    for r in ctx.guidance.revisions():
        if r.later.item == item and (r.later.item.midpoint - r.earlier.item.midpoint) * fav < 0:
            prior, why = r.earlier, "a forecast for the same period, now lower"
    if prior is None and claim.metric in STEP_METRICS:
        for s in ctx.guidance.steps():
            if s.current.item == item and s.midpoint_change * fav <= -GUIDANCE_STEP_MIN_PTS:
                prior, why = s.previous, "last quarter's outlook"
    if prior is None:
        return
    d.flags.append(SpinFlag.GUIDANCE_CUT)
    d.rules.append("S-GUIDANCE-CUT")
    d.citations.append(prior.citation)
    change = item.midpoint - prior.item.midpoint
    unit = " pts" if item.unit is Unit.PERCENT else ""
    d.explanation.append(
        f"Compared with {why} ({prior.item.midpoint:g}{'%' if unit else ''}, issued "
        f"{prior.issued_on}), the midpoint moved {change:+g}{unit}, and the sentence doesn't "
        "say so."
    )


# ---- cherry-picking -----------------------------------------------------------------------


def _cherry_pick(claim: Claim, ctx: CallContext, d: _Draft, nearby: str) -> None:
    cmp = claim.comparison.type
    if claim.claim_type is ClaimType.GUIDANCE or cmp not in (
        ComparisonType.YOY,
        ComparisonType.QOQ,
    ):
        return
    fav = FAVORABLE[claim.metric]
    said = claim.direction
    if said is None and claim.value is not None:
        said = Direction.UP if claim.value.number > 0 else Direction.DOWN
    if fav == 0 or said is None or said is Direction.FLAT:
        return
    if (1 if said is Direction.UP else -1) * fav <= 0:
        return  # the speaker chose the unflattering comparison; nothing hidden
    other = ComparisonType.QOQ if cmp is ComparisonType.YOY else ComparisonType.YOY
    words = _QOQ_WORDS if other is ComparisonType.QOQ else _YOY_WORDS
    if any(w in nearby.casefold() for w in words):
        return  # the other comparison was given in the same paragraph
    kind = claim.value.kind if claim.value is not None else ValueKind.CHANGE_PCT
    basis = _bases(claim)[0]
    ch = _compute_change(claim, ctx, other, basis, kind)
    if ch is None:
        return
    threshold = CHERRY_PICK_MIN_PTS if ch.unit is Unit.PERCENTAGE_POINTS else CHERRY_PICK_MIN_PCT
    if ch.value * fav > -threshold:
        return
    name = "year over year" if other is ComparisonType.YOY else "quarter over quarter"
    unit = " pts" if ch.unit is Unit.PERCENTAGE_POINTS else "%"
    d.flags.append(SpinFlag.CHERRY_PICKED_COMPARISON)
    d.rules.append("S-CHERRY-PICK")
    d.cite(ch.new, ch.old)
    d.explanation.append(
        f"Not mentioned: {name} it moved {ch.value:+.1f}{unit} ({ch.old.label} to "
        f"{ch.new.label}), the opposite direction."
    )
