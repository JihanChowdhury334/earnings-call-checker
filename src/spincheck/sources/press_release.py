"""Earnings press releases (8-K Exhibit 99.1) and NVIDIA's CFO Commentary (Exhibit 99.2).

These are the same-day official sources: they exist the moment the call starts, unlike the
10-Q. We turn their tables into labeled facts (metric, segment, basis, period) and their
Outlook section into guidance items, each with an exact citation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from spincheck.calendar import FiscalCalendar
from spincheck.companies import Company
from spincheck.schema import (
    Basis,
    Citation,
    ComparisonType,
    FiscalPeriod,
    Metric,
    PeriodSpan,
    SourceType,
    TableLocator,
    TextLocator,
    Unit,
    ValueKind,
)
from spincheck.sources.edgar.client import EdgarClient
from spincheck.sources.edgar.filing_index import find_exhibit, list_documents
from spincheck.sources.edgar.submissions import Filing
from spincheck.sources.html_tables import ParsedTable, TableValue, parse_tables
from spincheck.text import html_to_text

# ---- row labels -> metrics ---------------------------------------------------------------

_ROW_METRICS: dict[str, Metric] = {
    "revenue": Metric.REVENUE,
    "revenues": Metric.REVENUE,
    "total revenue": Metric.REVENUE,
    "net revenue": Metric.REVENUE,
    "net sales": Metric.REVENUE,
    "total net sales": Metric.REVENUE,
    "gross margin": Metric.GROSS_MARGIN,
    "gross profit": Metric.GROSS_PROFIT,
    "operating expenses": Metric.OPERATING_EXPENSES,
    "total operating expenses": Metric.OPERATING_EXPENSES,
    "operating income": Metric.OPERATING_INCOME,
    "income from operations": Metric.OPERATING_INCOME,
    "operating income (loss)": Metric.OPERATING_INCOME,
    "net income": Metric.NET_INCOME,
    "diluted earnings per share": Metric.EPS_DILUTED,
    "net income per diluted share": Metric.EPS_DILUTED,
    "diluted net income per share": Metric.EPS_DILUTED,
    "net cash provided by operating activities": Metric.OPERATING_CASH_FLOW,
    "free cash flow": Metric.FREE_CASH_FLOW,
}

_Q_LABEL = re.compile(r"\bQ([1-4])\s*(?:FY|fiscal)\s*'?(\d{2}|\d{4})\b", re.IGNORECASE)
_MONTHS_ENDED = re.compile(
    r"\b(Three|Six|Nine|Twelve)\s+Months\s+Ended\s+([A-Z][a-z]+\.?\s+\d{1,2}),?\s+(\d{4})", re.I
)
_YEAR_ENDED = re.compile(
    r"\b(?:Fiscal\s+)?Year\s+Ended\s+([A-Z][a-z]+\.?\s+\d{1,2}),?\s+(\d{4})", re.I
)


def _parse_month_day_year(md: str, year: str) -> date:
    md = md.replace(".", "")
    for fmt in ("%B %d %Y", "%b %d %Y"):
        try:
            return datetime.strptime(f"{md} {year}", fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unrecognized date: {md} {year}")


@dataclass(frozen=True)
class ReleaseFact:
    """One number from an earnings release table, labeled and citable."""

    metric: Metric
    segment: str | None
    basis: Basis
    period: FiscalPeriod
    kind: ValueKind
    comparison: ComparisonType  # for change values: what the change is measured against
    value: float  # base units: dollars, dollars/share, percent, or percentage points
    unit: Unit
    precision: float  # half of the last printed digit, in base units: "$115.8B" -> 0.05e9
    raw: str
    table_title: str
    row_label: str
    column_label: str


@dataclass(frozen=True)
class GuidanceItem:
    """One forecast from an Outlook section, e.g. 'Revenue is expected to be $65.0B ±2%'."""

    metric: Metric
    basis: Basis
    target: FiscalPeriod
    low: float  # base units (dollars or percent)
    high: float
    midpoint: float
    unit: Unit
    approximate: bool  # "approximately", no stated range
    sentence: str
    char_start: int
    char_end: int


@dataclass(frozen=True)
class EarningsDocument:
    """A parsed exhibit: press release (EX-99.1) or CFO commentary (EX-99.2)."""

    company: Company
    filing: Filing
    filename: str
    doc_type: str
    html: str
    text: str
    tables: list[ParsedTable]
    facts: list[ReleaseFact]
    guidance: list[GuidanceItem]

    @property
    def url(self) -> str:
        return self.filing.document_url(self.filename)

    @property
    def source_type(self) -> SourceType:
        return SourceType.CFO_COMMENTARY if self.doc_type == "EX-99.2" else SourceType.PRESS_RELEASE

    def _citation(self, locator: TableLocator | TextLocator) -> Citation:
        return Citation(
            source_type=self.source_type,
            cik=f"{self.company.cik:010d}",
            form=self.filing.form,
            accession_number=self.filing.accession,
            filed=self.filing.filed,
            document_url=self.url,
            locator=locator,
        )

    def fact_citation(self, fact: ReleaseFact) -> Citation:
        return self._citation(
            TableLocator(
                table_title=fact.table_title,
                row_label=fact.row_label,
                column_label=fact.column_label,
            )
        )

    def guidance_citation(self, item: GuidanceItem) -> Citation:
        return self._citation(
            TextLocator(quote=item.sentence, char_start=item.char_start, char_end=item.char_end)
        )

    def find_cell(
        self, title_contains: str, row_label: str, column_contains: str
    ) -> tuple[ParsedTable, TableValue]:
        """Look up one table cell directly, e.g. ('BALANCE SHEETS', 'Inventories', 'October 26')."""
        for table in self.tables:
            if title_contains.casefold() not in table.title.casefold():
                continue
            hits = table.find(row_label, column_contains)
            if hits:
                return table, hits[0]
        raise KeyError(
            f"no cell {row_label!r} / {column_contains!r} in a table like {title_contains!r}"
        )

    def cell_value(self, table: ParsedTable, v: TableValue) -> float:
        """The cell in base units: tables 'in millions' are scaled; percents and EPS are not."""
        if (
            v.suffix in ("%", "pts", "pt")
            or table.scale is None
            or "per share" in v.row_label.lower()
        ):
            return v.number
        return v.number * table.scale

    def cell_citation(self, table: ParsedTable, v: TableValue) -> Citation:
        return self._citation(
            TableLocator(
                table_title=table.title, row_label=v.row_label, column_label=v.column_label
            )
        )

    def find(
        self,
        metric: Metric,
        period: FiscalPeriod,
        *,
        basis: Basis | None = None,
        segment: str | None = None,
        kind: ValueKind = ValueKind.LEVEL,
        comparison: ComparisonType = ComparisonType.NONE,
    ) -> list[ReleaseFact]:
        return [
            f
            for f in self.facts
            if f.metric == metric
            and f.period == period
            and f.segment == segment
            and f.kind == kind
            and f.comparison == comparison
            and (basis is None or f.basis == basis)
        ]


# ---- table facts -------------------------------------------------------------------------


def _column_period(label: str, calendar: FiscalCalendar) -> FiscalPeriod | None:
    m = _Q_LABEL.search(label)
    if m:
        fy = int(m[2]) + (2000 if len(m[2]) == 2 else 0)
        return FiscalPeriod(fiscal_year=fy, fiscal_quarter=int(m[1]))
    m = _MONTHS_ENDED.search(label)
    if m:
        end = _parse_month_day_year(m[2], m[3])
        q = calendar.quarter_ending(end)
        if q is None:
            return None
        months = m[1].lower()
        if months == "three":
            return FiscalPeriod(fiscal_year=q.fiscal_year, fiscal_quarter=q.fiscal_quarter)
        if months == "twelve" and q.fiscal_quarter == 4:
            return FiscalPeriod(fiscal_year=q.fiscal_year, span=PeriodSpan.ANNUAL)
        return FiscalPeriod(
            fiscal_year=q.fiscal_year, fiscal_quarter=q.fiscal_quarter, span=PeriodSpan.YTD
        )
    m = _YEAR_ENDED.search(label)
    if m:
        q = calendar.quarter_ending(_parse_month_day_year(m[1], m[2]))
        if q is not None and q.fiscal_quarter == 4:
            return FiscalPeriod(fiscal_year=q.fiscal_year, span=PeriodSpan.ANNUAL)
    return None


_DATE = re.compile(r"\b([A-Z][a-z]+\.?\s+\d{1,2}),?\s+(\d{4})\b")


def column_period(label: str, calendar: FiscalCalendar) -> FiscalPeriod | None:
    """Like the table parser's column reading, plus bare balance-sheet dates.

    "October 26, 2025" (an instant: the balance on that day) maps to the quarter ending then.
    """
    p = _column_period(label, calendar)
    if p is not None:
        return p
    m = _DATE.search(label)
    if m:
        try:
            q = calendar.quarter_ending(_parse_month_day_year(m[1], m[2]))
        except ValueError:
            return None
        if q is not None:
            return FiscalPeriod(fiscal_year=q.fiscal_year, fiscal_quarter=q.fiscal_quarter)
    return None


def half_last_digit(raw: str) -> float:
    return _half_last_digit(raw)


def _change_comparison(label: str) -> ComparisonType | None:
    norm = label.replace(" ", "").replace("*", "").upper()
    if norm in ("Q/Q", "QOQ"):
        return ComparisonType.QOQ
    if norm in ("Y/Y", "YOY"):
        return ComparisonType.YOY
    return None


def _table_basis(table: ParsedTable) -> Basis | None:
    """GAAP unless the table says Non-GAAP; None for reconciliations (row decides)."""
    title = table.title.upper()
    if "RECONCILIATION" in title:
        return None
    if any(c.strip().upper() in ("NON-GAAP",) for c in table.captions) or "NON-GAAP" in title:
        return Basis.NON_GAAP
    return Basis.GAAP


def _row_metric(
    v: TableValue, table: ParsedTable, company: Company
) -> tuple[Metric, str | None, Basis | None] | None:
    label = v.row_label.strip()
    low = label.casefold()
    basis: Basis | None = None
    if low.startswith("non-gaap "):
        basis, low = Basis.NON_GAAP, low.removeprefix("non-gaap ")
    elif low.startswith("gaap "):
        basis, low = Basis.GAAP, low.removeprefix("gaap ")
    if low in ("gaap", "non-gaap") and v.parent_label:
        basis = Basis.GAAP if low == "gaap" else Basis.NON_GAAP
        low = v.parent_label.casefold()
    low = low.rstrip("*").strip()
    if low == "diluted" and v.parent_label and "per share" in v.parent_label.casefold():
        return Metric.EPS_DILUTED, None, basis
    if low in _ROW_METRICS:
        return _ROW_METRICS[low], None, basis
    seg = company.segment_for_label(label)
    if seg is not None and "revenue" in table.title.casefold():
        return Metric.REVENUE, seg, basis
    return None


def extract_facts(
    tables: list[ParsedTable], company: Company, calendar: FiscalCalendar
) -> list[ReleaseFact]:
    facts: list[ReleaseFact] = []
    for table in tables:
        table_basis = _table_basis(table)
        current: FiscalPeriod | None = None
        for v in table.values:
            mapped = _row_metric(v, table, company)
            if mapped is None:
                continue
            metric, segment, row_basis = mapped
            basis = row_basis or table_basis
            if metric is Metric.FREE_CASH_FLOW:
                basis = Basis.NON_GAAP  # free cash flow is a non-GAAP measure by definition
            if basis is None:
                continue  # reconciliation adjustment lines, not a GAAP/non-GAAP total
            if metric is Metric.REVENUE and row_basis is None:
                basis = Basis.GAAP  # revenue is the same on both bases
            period = _column_period(v.column_label, calendar)
            comparison = _change_comparison(v.column_label)
            if period is not None:
                current = current or period
                kind, cmp_type = ValueKind.LEVEL, ComparisonType.NONE
            elif comparison is not None and current is not None:
                period = current
                kind = ValueKind.CHANGE_PP if v.suffix in ("pts", "pt") else ValueKind.CHANGE_PCT
                cmp_type = comparison
            else:
                continue
            value, unit = _value_and_unit(v, metric, kind, table.scale)
            if value is None:
                continue
            factor = table.scale if unit is Unit.USD and table.scale else 1.0
            facts.append(
                ReleaseFact(
                    metric=metric,
                    segment=segment,
                    basis=basis,
                    period=period,
                    kind=kind,
                    comparison=cmp_type,
                    value=value,
                    unit=unit,
                    precision=_half_last_digit(v.raw) * factor,
                    raw=v.raw,
                    table_title=table.title,
                    row_label=v.row_label,
                    column_label=v.column_label,
                )
            )
    return facts


def _half_last_digit(raw: str) -> float:
    """'$115.8' -> 0.05; '57,006' -> 0.5; '73.4%' -> 0.05."""
    m = re.search(r"\d[\d,]*(?:\.(\d+))?", raw)
    decimals = len(m.group(1)) if m and m.group(1) else 0
    return 0.5 * 10.0**-decimals


def _value_and_unit(
    v: TableValue, metric: Metric, kind: ValueKind, scale: float | None
) -> tuple[float | None, Unit]:
    if kind is ValueKind.CHANGE_PP:
        return v.number, Unit.PERCENTAGE_POINTS
    if kind is ValueKind.CHANGE_PCT or v.suffix == "%":
        return v.number, Unit.PERCENT
    if metric is Metric.EPS_DILUTED:
        return v.number, Unit.USD_PER_SHARE
    if scale is None:
        return None, Unit.USD  # unknown units: refuse rather than guess
    return v.number * scale, Unit.USD


# ---- outlook / guidance ------------------------------------------------------------------

_OUTLOOK_HEAD = re.compile(
    r"outlook for the (first|second|third|fourth) quarter of fiscal (\d{4})", re.IGNORECASE
)
_ORDINAL = {"first": 1, "second": 2, "third": 3, "fourth": 4}
_EXPECTED = re.compile(
    r"^(?:[•·▪]\s*)?(?P<subject>.+?)\s+(?:is|are)\s+expected\s+to\s+be\s+(?P<rest>.+)$",
    re.IGNORECASE,
)
_EXPECTS = re.compile(
    r"^(?:[•·▪]\s*)?(?:For the full year fiscal (?P<fy>\d{4}),\s*)?[^,]*?\bexpects\s+"
    r"(?P<subject>.+?)\s+to\s+be\s+(?P<rest>.+)$",
    re.IGNORECASE,
)
_AMOUNT = re.compile(
    r"(?P<cur>\$)?(?P<num>\d[\d,]*(?:\.\d+)?)\s*(?P<unit>%|billion|million|thousand)?",
    re.IGNORECASE,
)
_BETWEEN = re.compile(
    r"\bbetween\s+(?P<a>.+?)\s+and\s+(?P<b>.+?)(?:,|;|\.(?=\s|$)|$)", re.IGNORECASE
)
_PLUS_MINUS = re.compile(
    r"plus or minus (?P<num>\d+(?:\.\d+)?)\s*(?P<unit>%|basis points?|percent)", re.IGNORECASE
)
_SUBJECT_METRICS: list[tuple[str, Metric]] = [
    ("gross margin", Metric.GROSS_MARGIN),
    ("operating expense", Metric.OPERATING_EXPENSES),
    ("tax rate", Metric.TAX_RATE),
    ("revenue", Metric.REVENUE),
]
_SCALE_WORDS = {"billion": 1e9, "million": 1e6, "thousand": 1e3}


def _amounts(text: str) -> list[tuple[float, Unit]]:
    out: list[tuple[float, Unit]] = []
    for a in _AMOUNT.finditer(text):
        if not (a["cur"] or a["unit"]):
            continue
        num = float(a["num"].replace(",", ""))
        word = (a["unit"] or "").lower()
        if word == "%":
            out.append((num, Unit.PERCENT))
        else:
            out.append((num * _SCALE_WORDS.get(word, 1.0), Unit.USD))
    return out


def _subject_bases(subject: str) -> list[Basis]:
    s = subject.lower()
    if "gaap and non-gaap" in s:
        return [Basis.GAAP, Basis.NON_GAAP]
    if s.startswith("non-gaap"):
        return [Basis.NON_GAAP]
    return [Basis.GAAP]


def parse_outlook(text: str) -> list[GuidanceItem]:
    """Parse forecasts like:
    - "Revenue is expected to be $65.0 billion, plus or minus 2%."
    - "GAAP and non-GAAP gross margins are expected to be 74.8% and 75.0%, respectively,
       plus or minus 50 basis points."
    - "GAAP and non-GAAP gross margins are expected to be between 71.0% and 72.0%."
    - "For the full year fiscal 2027, NVIDIA expects GAAP and non-GAAP tax rates to be
       between 16.0% and 18.0%, ..."
    """
    head = _OUTLOOK_HEAD.search(text)
    if head is None:
        return []
    quarter_target = FiscalPeriod(
        fiscal_year=int(head[2]), fiscal_quarter=_ORDINAL[head[1].lower()]
    )
    items: list[GuidanceItem] = []
    pos = head.end()
    for line in text[pos:].split("\n")[:15]:
        start = text.index(line, pos) if line else pos
        pos = start + len(line)
        sentence = line.strip()
        m = _EXPECTED.match(sentence) or _EXPECTS.match(sentence)
        if m is None:
            continue
        subject = m["subject"].lower()
        metric = next((mt for key, mt in _SUBJECT_METRICS if key in subject), None)
        if metric is None:
            continue
        prefix = sentence[: m.start("rest")]  # only the part before the forecast decides
        full_year = re.search(r"full year (?:of )?fiscal (\d{4})", prefix, re.IGNORECASE)
        fy_override = full_year[1] if full_year else None
        target = (
            FiscalPeriod(fiscal_year=int(fy_override), span=PeriodSpan.ANNUAL)
            if fy_override
            else quarter_target
        )
        # Keep only the forecast itself: drop trailing qualifiers and other sentences.
        rest = re.split(r"(?<=[\d%a-z])\.\s", m["rest"], maxsplit=1)[0]
        bases = _subject_bases(subject)
        s_start = text.index(sentence, start)
        ranges: list[tuple[Basis, float, float, float, Unit, bool]] = []

        between = _BETWEEN.search(rest)
        if between is not None:
            a, b = _amounts(between["a"]), _amounts(between["b"])
            if not (a and b):
                continue
            lo, hi, unit = a[0][0], b[0][0], b[0][1]
            ranges = [(basis, lo, (lo + hi) / 2, hi, unit, False) for basis in bases]
        else:
            main = re.split(
                r",?\s*plus or minus|,\s*(?:excluding|inclusive of|including)|,?\s*respectively",
                rest,
                maxsplit=1,
                flags=re.I,
            )[0]
            values = _amounts(main)
            if not values:
                continue
            if len(bases) == 2 and len(values) >= 2:
                pairs = list(zip(bases, values[:2], strict=True))
            else:
                pairs = [(basis, values[0]) for basis in bases]
            pm = _PLUS_MINUS.search(rest)
            approximate = pm is None and "approximately" in rest.lower()
            for basis, (mid, unit) in pairs:
                lo, hi = mid, mid
                if pm is not None:
                    tol = float(pm["num"])
                    if pm["unit"].lower().startswith("basis point"):
                        lo, hi = mid - tol / 100, mid + tol / 100
                    elif unit is Unit.PERCENT:
                        # "17.0%, plus or minus 1%" on a rate = percentage points (D-025).
                        lo, hi = mid - tol, mid + tol
                    else:
                        lo, hi = mid * (1 - tol / 100), mid * (1 + tol / 100)
                ranges.append((basis, lo, mid, hi, unit, approximate))

        for basis, lo, mid, hi, unit, approximate in ranges:
            items.append(
                GuidanceItem(
                    metric=metric,
                    basis=basis,
                    target=target,
                    low=lo,
                    high=hi,
                    midpoint=mid,
                    unit=unit,
                    approximate=approximate,
                    sentence=sentence,
                    char_start=s_start,
                    char_end=s_start + len(sentence),
                )
            )
    return items


# ---- loading -----------------------------------------------------------------------------


def parse_earnings_document(
    html: str,
    *,
    company: Company,
    calendar: FiscalCalendar,
    filing: Filing,
    filename: str,
    doc_type: str,
) -> EarningsDocument:
    tables = parse_tables(html)
    text = html_to_text(html)
    return EarningsDocument(
        company=company,
        filing=filing,
        filename=filename,
        doc_type=doc_type,
        html=html,
        text=text,
        tables=tables,
        facts=extract_facts(tables, company, calendar),
        guidance=parse_outlook(text),
    )


def find_earnings_filing(
    filings: list[Filing], calendar: FiscalCalendar, fiscal_year: int, fiscal_quarter: int
) -> Filing | None:
    """The earnings 8-K for a quarter: the first Item 2.02 8-K within 70 days after it ends."""
    q = calendar.quarter(fiscal_year, fiscal_quarter)
    window_end = q.end + timedelta(days=70)
    candidates = [f for f in filings if f.is_earnings_release and q.end < f.filed <= window_end]
    return min(candidates, key=lambda f: f.filed) if candidates else None


def load_earnings_document(
    client: EdgarClient,
    company: Company,
    calendar: FiscalCalendar,
    filing: Filing,
    doc_type: str = "EX-99.1",
) -> EarningsDocument | None:
    doc = find_exhibit(list_documents(client, filing), doc_type)
    if doc is None:
        return None
    html = client.get_text(filing.document_url(doc.filename))
    return parse_earnings_document(
        html,
        company=company,
        calendar=calendar,
        filing=filing,
        filename=doc.filename,
        doc_type=doc_type,
    )
