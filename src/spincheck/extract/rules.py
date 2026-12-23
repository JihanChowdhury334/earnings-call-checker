"""The rules extractor: finds claims with patterns, no model and no API key.

It is the baseline an LLM has to beat, and what the offline demo runs on. It works one
sentence at a time:

1. Find subjects: a known metric followed by a verb ("Networking revenue was ...").
2. Cut the sentence into one clause per subject, dropping explanations ("driven by ...").
3. Read the claims in each clause: levels, changes, directions, records and forecasts.

It would rather miss a claim than misread one, so unfamiliar phrasing is skipped.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from spincheck.companies import Company
from spincheck.extract.draft import DraftClaim, PeriodRef
from spincheck.schema import (
    Approximation,
    Basis,
    ClaimType,
    ComparisonType,
    Direction,
    Metric,
    Scale,
    Unit,
    ValueKind,
)
from spincheck.transcript import Transcript, Turn

RULES_VERSION = "rules-v1"

_FLAGS = re.IGNORECASE

# ---- vocabulary ---------------------------------------------------------------------------

_METRICS: list[tuple[str, Metric]] = [
    (r"gross margins?", Metric.GROSS_MARGIN),
    (r"gross profit", Metric.GROSS_PROFIT),
    (r"operating expenses?", Metric.OPERATING_EXPENSES),
    (r"operating income", Metric.OPERATING_INCOME),
    (r"operating margins?", Metric.OPERATING_MARGIN),
    (r"net income", Metric.NET_INCOME),
    (r"(?:diluted )?(?:earnings|EPS)(?: per (?:diluted )?share)?", Metric.EPS_DILUTED),
    (r"(?:effective )?tax rates?", Metric.TAX_RATE),
    (r"free cash flow", Metric.FREE_CASH_FLOW),
    (r"(?:net )?cash (?:flow )?(?:from|provided by) operating activities",
     Metric.OPERATING_CASH_FLOW),
    (r"operating cash flow", Metric.OPERATING_CASH_FLOW),
    (r"interest income", Metric.OTHER),
    (r"interest expense", Metric.OTHER),
    (r"net other income", Metric.OTHER),
    (r"other income and expense", Metric.OTHER),
    (r"cash, cash equivalents,? and marketable securities", Metric.OTHER),
    (r"accounts receivable", Metric.OTHER),
    (r"inventor(?:y|ies)", Metric.OTHER),
]  # fmt: skip

_ORDINAL = r"(?:first|second|third|fourth)"
_ANNUAL = (
    r"(?:the )?(?:full[- ]year(?: of)?(?: fiscal)?(?: \d{4})?"
    r"|fiscal[- ]year(?: \d{4})?|fiscal \d{4}|year)"
)
_QUARTERLY = rf"(?:the )?(?:{_ORDINAL} quarter(?: of fiscal(?: year)? \d{{4}})?|quarter)"
_PERIOD = rf"(?:{_QUARTERLY}|{_ANNUAL})"
_ANNUAL_RE = re.compile(r"\b(?:full[- ]year|fiscal[- ]year|fiscal \d{4})\b", _FLAGS)
_QUARTER_RE = re.compile(r"\bquarter(?: of fiscal(?: year)? \d{4})?\b(?! ago)", _FLAGS)

_HEDGE = (
    r"(?:approximately|about|around|roughly|nearly|almost|over|more than|at least"
    r"|under|less than|up to|just under|just over)"
)
_HEDGE_KIND = {
    "over": Approximation.AT_LEAST,
    "more than": Approximation.AT_LEAST,
    "at least": Approximation.AT_LEAST,
    "just over": Approximation.AT_LEAST,
    "under": Approximation.AT_MOST,
    "less than": Approximation.AT_MOST,
    "up to": Approximation.AT_MOST,
    "just under": Approximation.AT_MOST,
}
_VERB = (
    r"(?:was|were|is|are|came in at|totaled|increased|decreased|declined|grew|rose|fell|expanded)"
)

_MONEY = r"\$(?P<{0}>\d[\d,]*(?:\.\d+)?)(?: (?P<{0}s>thousand|million|billion|trillion))?"
_AMOUNT = r"(?:" + _MONEY + r"|(?P<{0}p>\d+(?:\.\d+)?)(?:%| percent\b)(?! range))"

_UP = r"up|increased|grew|rose|expanded|higher|an increase"
_DOWN = r"down|decreased|declined|fell|lower|a decrease"
_MOVE = rf"(?P<up>{_UP})|(?P<down>{_DOWN})"
_PAST = r"(?:from |versus |compared (?:to|with) )?(?:a|one|the prior|last|the previous)"
_YOY = rf"{_PAST} year(?: ago| earlier)?|year[- ]o(?:ver|n)[- ]year"
_QOQ = rf"sequentially|quarter[- ](?:over|on)[- ]quarter|{_PAST} quarter(?: ago)?"
_CMP = rf"(?:(?P<yoy>{_YOY})|(?P<qoq>{_QOQ}))"

# Where a statement ends and its explanation starts.
_STOP = re.compile(
    r"(?:,? (?:primarily |largely |mainly |partially )*(?:driven by|due to|reflecting|reflects?|"
    r"offset by|including|excluding|compared with|comprised of|led by|associated with|"
    r"related to|as a result of|benefiting from)\b|, (?:as|which|while|with|to support)\b"
    r"|;(?! it (?:was|were)\b)"
    r"| as (?!said|expected)\b| while\b"
    # a new subject we don't know: "..., and total supply-related commitments were $50.3 billion"
    r"|,? and (?!(?:for )?(?:the )?(?:fiscal|full|year))"
    r"(?:[a-z][\w-]* ){1,6}(?:was|were|is|are)\b)",
    _FLAGS,
)

# ---- claims inside a clause ----------------------------------------------------------------

_CHANGE = re.compile(
    rf"\b(?:{_MOVE})(?: by)?(?: (?P<hedge>{_HEDGE}))? "
    r"(?P<n>\d+(?:\.\d+)?)(?P<u>%| percent\b(?!age)| (?:percentage )?points?\b| basis points\b)"
    r"(?! range)(?: and (?P<n2>\d+(?:\.\d+)?)%)?"
    rf"(?:,? {_CMP})?",
    _FLAGS,
)
_MOVED = re.compile(
    rf"\b(?:{_MOVE}|(?P<flat>flat))(?: (?:significantly|slightly|substantially))?,? "
    rf"(?:both )?{_CMP}(?: and (?:(?P<same>up|down) )?(?P<second>{_YOY}|{_QOQ}))?",
    _FLAGS,
)
_FROM_LEVEL = re.compile(
    rf"(?:from|and) (?:(?P<hedge>{_HEDGE}) )?{_AMOUNT.format('a')} (?:in )?{_CMP}", _FLAGS
)
_LEVEL = re.compile(
    rf"\b(?:was|were|is|are|came in at|totaled|to be|at|and)(?: (?:a|an))?"
    rf"(?: (?:new |all-time )*(?P<record>record))?(?: income of)?"
    rf"(?: (?P<hedge>{_HEDGE}))? {_AMOUNT.format('a')}(?: and {_AMOUNT.format('b')})?",
    _FLAGS,
)
_RECORD = re.compile(
    r"\b(?:was|were|is|are|reached|set) (?:a|an)(?: new| all-time)* record\b", _FLAGS
)
_BETWEEN = re.compile(rf"\bbetween {_AMOUNT.format('a')} and {_AMOUNT.format('b')}", _FLAGS)
_PLUS_MINUS = re.compile(
    r"plus or minus (?:\d+(?:\.\d+)?)(?:%| basis points| points?| percent)", _FLAGS
)
_EXPECT = re.compile(r"\b(?:expected to|expect|forecast|outlook)\b", _FLAGS)
_RETURNED = re.compile(
    rf"\b(?P<raw>returned|utilized cash of) {_AMOUNT.format('a')} "
    r"(?:to shareholders|(?:towards?|for|in) shareholder returns)",
    _FLAGS,
)
_RESPECTIVELY = re.compile(r"\brespectively\b", _FLAGS)
_SENTENCE_END = re.compile(r"(?<!U\.S)(?<!Inc)(?<!Corp)[.!?](?=\s+[A-Z\u2022])|\n+")


@dataclass(frozen=True)
class _Subject:
    metric: Metric
    raw: str
    segment: str | None
    bases: tuple[Basis, ...]
    start: int
    end: int


def extract_rules(transcript: Transcript, company: Company) -> list[tuple[DraftClaim, Turn]]:
    subject_re = _subject_pattern(company)
    out: list[tuple[DraftClaim, Turn]] = []
    for turn in transcript.turns:
        if turn.speaker.name == "Operator" or (turn.speaker.role or "").startswith("Analyst"):
            continue
        for paragraph in transcript.turn_text(turn.index).split("\n\n"):
            topic: _Subject | None = None  # "Fiscal year revenue" under Gaming means Gaming's
            for sentence in _sentences(paragraph):
                drafts, topic = _read_sentence(sentence, topic, subject_re, company)
                out += [(d, turn) for d in drafts]
    return out


def _sentences(paragraph: str) -> list[str]:
    out, pos = [], 0
    for m in _SENTENCE_END.finditer(paragraph):
        out.append(paragraph[pos : m.end()])
        pos = m.end()
    out.append(paragraph[pos:])
    return [s.strip().lstrip("\u2022*").strip() for s in out if s.strip()]


def _subject_pattern(company: Company) -> re.Pattern[str]:
    labels = sorted(company.segments.values(), key=len, reverse=True)
    segments = "|".join(re.escape(x) for x in labels)
    metrics = "|".join(p for p, _ in _METRICS)
    return re.compile(
        r"(?P<both>GAAP and non-GAAP )?(?P<basis>non-GAAP |GAAP )?"
        rf"(?:(?P<parent>(?:{segments}) )?(?P<seg>{segments}) (?P<segrev>revenues?|sales)"
        rf"|(?P<metric>{metrics})"
        r"|(?:(?P<total>total |our |company )|(?P<other>\b[\w-]+ ))?(?P<rev>revenues?))\b"
        rf"(?=(?:,? (?:for|in) {_PERIOD}(?: and {_PERIOD})?)?(?: sequentially)?,? {_VERB}\b)",
        _FLAGS,
    )


def _find_subjects(
    sentence: str, topic: _Subject | None, pattern: re.Pattern[str], company: Company
) -> list[_Subject]:
    out: list[_Subject] = []
    for m in pattern.finditer(sentence):
        raw = m.group().strip()
        start = m.start()
        segment: str | None = None
        if m["segrev"]:
            metric = Metric.REVENUE
            segment = company.segment_for_label(m["seg"])
        elif m["rev"]:
            metric = Metric.REVENUE
            before = (m["other"] or "").strip().casefold()
            start = m.start("rev")
            if before in ("year", "quarter"):  # "Fiscal year revenue was up 15%"
                segment = topic.segment if topic is not None else None
                raw = m["rev"]
            elif before and not re.fullmatch(r"\d{4}|and|the|quarterly|sequentially", before):
                continue  # "Blackwell revenue", "H20 revenue": not the company total
        else:
            text = m["metric"]
            metric = next(k for p, k in _METRICS if re.fullmatch(p, text, _FLAGS))
        if m["both"]:
            name = m.group()[len(m["both"]) :]
            bases: tuple[Basis, ...] = (Basis.GAAP, Basis.NON_GAAP)
            raw = name.strip()
        elif m["basis"]:
            bases = (Basis.NON_GAAP if m["basis"].casefold().startswith("non") else Basis.GAAP,)
        else:
            bases = (Basis.UNSPECIFIED,)
        out.append(_Subject(metric, raw, segment, bases, start, m.end()))
    return out


def _read_sentence(
    sentence: str, topic: _Subject | None, pattern: re.Pattern[str], company: Company
) -> tuple[list[DraftClaim], _Subject | None]:
    out: list[DraftClaim] = []
    if m := _RETURNED.search(sentence):
        base = _blank(sentence, _Subject(Metric.CAPITAL_RETURNED, m["raw"], None,
                                         (Basis.UNSPECIFIED,), m.start(), m.end()))  # fmt: skip
        if _ANNUAL_RE.search(sentence[: m.start()]):
            base = _edit(base, period=PeriodRef.THIS_FISCAL_YEAR)
        out.append(_with_amount(base, m, "a"))
        return out, topic
    subjects = _find_subjects(sentence, topic, pattern, company)
    for i, s in enumerate(subjects):
        # Words before the first subject ("Sequentially, ...", "Fiscal 2025 ...") belong to it.
        lead = sentence[: s.start] if i == 0 else sentence[subjects[i - 1].end : s.start]
        end = subjects[i + 1].start if i + 1 < len(subjects) else len(sentence)
        clause = sentence[s.end : end]
        if stop := _STOP.search(clause):
            clause = clause[: stop.start()]
        # "respectively" pairs numbers with bases; it may sit after the cut.
        paired = bool(_RESPECTIVELY.search(sentence[s.end : end]))
        reader = _Clause(sentence, s, lead if i == 0 else lead[-25:], clause, paired)
        if "would have been" in clause or " not " in clause:
            continue
        out += reader.guidance() if _EXPECT.search(clause) else reader.results()
    return out, topic or (subjects[0] if subjects else None)


def _edit(d: DraftClaim, **changes: object) -> DraftClaim:
    """A changed copy, validated again (`model_copy` wouldn't)."""
    return DraftClaim.model_validate({**d.model_dump(), **changes})


def _blank(quote: str, s: _Subject) -> DraftClaim:
    return DraftClaim(
        quote=quote,
        claim_type=ClaimType.ACTUAL,
        metric=s.metric,
        metric_raw=s.raw,
        segment=s.segment,
        basis=s.bases[0],
        period=PeriodRef.THIS_QUARTER,
        value_kind=None,
        number=None,
        unit=None,
        scale=Scale.ONE,
        range_low=None,
        range_high=None,
        comparison=ComparisonType.NONE,
        direction=None,
        approximation=Approximation.EXACT,
        hedge_words=[],
    )


def _amount(m: re.Match[str], key: str, metric: Metric) -> tuple[float, Unit, Scale] | None:
    if m[key]:
        unit = Unit.USD_PER_SHARE if metric is Metric.EPS_DILUTED else Unit.USD
        scale = Scale((m[key + "s"] or "one").casefold())
        return float(m[key].replace(",", "")), unit, scale
    if m[key + "p"]:
        return float(m[key + "p"]), Unit.PERCENT, Scale.ONE
    return None


def _with_amount(d: DraftClaim, m: re.Match[str], key: str) -> DraftClaim:
    amount = _amount(m, key, d.metric)
    assert amount is not None
    number, unit, scale = amount
    return _edit(d, value_kind=ValueKind.LEVEL, number=number, unit=unit, scale=scale)


def _hedged(d: DraftClaim, hedge: str | None) -> DraftClaim:
    if not hedge:
        return d
    kind = _HEDGE_KIND.get(hedge.casefold(), Approximation.APPROX)
    return _edit(d, approximation=kind, hedge_words=[*d.hedge_words, hedge])


def _comparison(m: re.Match[str]) -> ComparisonType | None:
    if m["yoy"]:
        return ComparisonType.YOY
    return ComparisonType.QOQ if m["qoq"] else None


def _direction(m: re.Match[str]) -> Direction:
    return Direction.UP if m["up"] else Direction.DOWN


@dataclass
class _Clause:
    """One subject and the words about it."""

    quote: str
    subject: _Subject
    lead: str
    text: str
    paired: bool

    def _annual_at(self, start: int, end: int) -> bool:
        """Is the claim at text[start:end] about the fiscal year rather than the quarter?

        The nearest period named before it wins; "... 244% in the fiscal year" names it after.
        """
        after = self.text[end:]
        if m := re.match(rf",? (?:for|in) ({_PERIOD})", after, _FLAGS):
            return bool(_ANNUAL_RE.search(m[1]))
        before = f"{self.lead} {self.text[:start]}"
        annual = [m.start() for m in _ANNUAL_RE.finditer(before)]
        quarter = [m for m in _QUARTER_RE.finditer(before)]
        # "third quarter of fiscal 2026" is one quarterly mention, not an annual one.
        annual = [a for a in annual if not any(q.start() <= a < q.end() for q in quarter)]
        if not annual:
            return False
        return not quarter or annual[-1] > quarter[-1].start()

    def _periods(self) -> tuple[PeriodRef, PeriodRef] | None:
        """ "for the fourth quarter and fiscal year was A and B, respectively"."""
        m = re.search(rf"(?:for|in) {_QUARTERLY} and {_ANNUAL}\b", self.text, _FLAGS)
        return (PeriodRef.THIS_QUARTER, PeriodRef.THIS_FISCAL_YEAR) if m else None

    def _emit(self, d: DraftClaim) -> list[DraftClaim]:
        """One claim per accounting basis: "GAAP and non-GAAP gross margins increased"."""
        if len(self.subject.bases) == 1:
            return [d]
        return [self._for_basis(d, b) for b in self.subject.bases]

    def _for_basis(self, d: DraftClaim, basis: Basis) -> DraftClaim:
        name = "non-GAAP" if basis is Basis.NON_GAAP else "GAAP"
        return _edit(d, basis=basis, metric_raw=f"{name} {self.subject.raw}")

    def results(self) -> list[DraftClaim]:
        out: list[DraftClaim] = []
        base = _blank(self.quote, self.subject)
        used: list[tuple[int, int]] = []

        def free(m: re.Match[str]) -> bool:
            return all(m.end() <= a or m.start() >= b for a, b in used)

        def at(m: re.Match[str]) -> DraftClaim:
            annual = self._annual_at(m.start(), m.end())
            return _edit(
                base, period=PeriodRef.THIS_FISCAL_YEAR if annual else PeriodRef.THIS_QUARTER
            )

        for m in _CHANGE.finditer(self.text):
            used.append(m.span())
            out += self._change(at(m), m)
        for m in _FROM_LEVEL.finditer(self.text):  # "up from $17.6 billion a year ago"
            if not free(m):
                continue
            used.append(m.span())
            annual = self._annual_at(m.start(), m.end())
            cmp = _comparison(m)
            if annual:
                ref = PeriodRef.PRIOR_FISCAL_YEAR
            elif cmp is ComparisonType.YOY:
                ref = PeriodRef.YEAR_AGO_QUARTER
            else:
                ref = PeriodRef.PRIOR_QUARTER
            out.append(_hedged(_with_amount(_edit(base, period=ref), m, "a"), m["hedge"]))
        for m in _MOVED.finditer(self.text):
            if free(m):
                used.append(m.span())
                out += self._moved(at(m), m)
        for m in _LEVEL.finditer(self.text):
            if free(m):
                used.append(m.span())
                out += self._level(at(m), m)
        if record := _RECORD.search(self.text):
            out.append(_edit(at(record), comparison=ComparisonType.VS_RECORD))
        return out

    def _change(self, d: DraftClaim, m: re.Match[str]) -> list[DraftClaim]:
        cmp = _comparison(m)
        if cmp is None:
            before = f"{self.lead} {self.text[: m.start()]}"
            if re.search(r"\bsequentially\b", before[-40:], _FLAGS):
                cmp = ComparisonType.QOQ
            elif d.period is PeriodRef.THIS_FISCAL_YEAR:
                cmp = ComparisonType.YOY
            else:
                return []  # up 5% compared with what?
        points = "point" in m["u"]
        number = float(m["n"])
        if "basis" in m["u"]:
            return []  # the number said (50) isn't the number of points (0.5)
        d = _hedged(
            _edit(
                d,
                value_kind=ValueKind.CHANGE_PP if points else ValueKind.CHANGE_PCT,
                unit=Unit.PERCENTAGE_POINTS if points else Unit.PERCENT,
                number=number,
                comparison=cmp,
                direction=_direction(m),
            ),
            m["hedge"],
        )
        if m["n2"] and self.paired and len(self.subject.bases) == 2:
            pair = (d, _edit(d, number=float(m["n2"])))
            return [self._for_basis(x, b) for x, b in zip(pair, self.subject.bases, strict=True)]
        return self._emit(d)

    def _moved(self, d: DraftClaim, m: re.Match[str]) -> list[DraftClaim]:
        direction = Direction.FLAT if m["flat"] else _direction(m)
        d = _edit(d, claim_type=ClaimType.QUALITATIVE, direction=direction)
        first = _comparison(m)
        assert first is not None
        out = self._emit(_edit(d, comparison=first))
        if m["second"]:
            is_yoy = re.fullmatch(_YOY, m["second"], _FLAGS) is not None
            second = ComparisonType.YOY if is_yoy else ComparisonType.QOQ
            if m["same"]:
                d = _edit(d, direction=Direction(m["same"].casefold()))
            out += self._emit(_edit(d, comparison=second))
        # "sequentially" is always about the quarter, even after "quarter and fiscal year".
        return [
            _edit(x, period=PeriodRef.THIS_QUARTER) if x.comparison is ComparisonType.QOQ else x
            for x in out
        ]

    def _level(self, d: DraftClaim, m: re.Match[str]) -> list[DraftClaim]:
        first = _hedged(_with_amount(d, m, "a"), m["hedge"])
        if first.unit is Unit.PERCENT and first.metric not in (
            Metric.GROSS_MARGIN,
            Metric.OPERATING_MARGIN,
            Metric.TAX_RATE,
        ):
            return []  # "revenue was 50% of ...": a share, not a level
        if _amount(m, "b", d.metric) is None or not self.paired:
            return self._emit(first)
        second = _with_amount(first, m, "b")
        if len(self.subject.bases) == 2:
            return [
                self._for_basis(x, b)
                for x, b in zip((first, second), self.subject.bases, strict=True)
            ]
        if periods := self._periods():
            return [_edit(x, period=p) for x, p in zip((first, second), periods, strict=True)]
        return [first]

    def guidance(self) -> list[DraftClaim]:
        m = _BETWEEN.search(self.text) or _LEVEL.search(self.text)
        if m is None:
            return []
        annual = self._annual_at(m.start(), m.end())
        d = _edit(
            _blank(self.quote, self.subject),
            claim_type=ClaimType.GUIDANCE,
            period=PeriodRef.THIS_FISCAL_YEAR if annual else PeriodRef.NEXT_QUARTER,
        )
        first = _with_amount(d, m, "a")
        second = _with_amount(d, m, "b") if _amount(m, "b", d.metric) else None
        if m.re is _BETWEEN:
            assert second is not None
            return self._emit(
                _edit(
                    first,
                    value_kind=None,
                    number=None,
                    range_low=first.number,
                    range_high=second.number,
                )
            )

        hedge = m["hedge"]

        def finish(x: DraftClaim) -> DraftClaim:
            x = _hedged(x, hedge)
            if tolerance := _PLUS_MINUS.search(self.quote, self.subject.end):
                x = _edit(
                    x,
                    approximation=Approximation.APPROX,
                    hedge_words=[*x.hedge_words, tolerance.group()],
                )
            return x

        if second is not None and self.paired and len(self.subject.bases) == 2:
            return [
                self._for_basis(finish(x), b)
                for x, b in zip((first, second), self.subject.bases, strict=True)
            ]
        return self._emit(finish(first))
