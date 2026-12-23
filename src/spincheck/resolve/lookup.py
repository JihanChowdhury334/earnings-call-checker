"""Finding the official number for a metric, period and basis, with its citations.

Search order: the same-day press release and CFO commentary, then earlier releases, then
XBRL from 10-Q/10-K filings made before the call. Items without a metric in the registry
(`Metric.OTHER`: "inventory", "interest income") are found by their row label.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from spincheck.resolve.context import CallContext
from spincheck.schema import Basis, Citation, FiscalPeriod, Metric, Unit, ValueKind
from spincheck.schema.common import PeriodSpan
from spincheck.sources.press_release import EarningsDocument, column_period, half_last_digit

# Metrics where GAAP and non-GAAP are the same number, so either basis answers.
BASIS_NEUTRAL = {
    Metric.REVENUE,
    Metric.OPERATING_CASH_FLOW,
    Metric.CAPITAL_RETURNED,
    Metric.OTHER,
}


@dataclass(frozen=True)
class Figure:
    value: float  # base units
    unit: Unit
    basis: Basis
    precision: float  # half the last printed digit, in base units
    citations: tuple[Citation, ...]
    label: str  # how it reads in the source, for explanations: "$57,006M"
    how: str = ""  # for derived numbers: the arithmetic


def _fmt(value: float, unit: Unit) -> str:
    if unit is Unit.USD:
        return f"${value / 1e6:,.0f}M"
    if unit is Unit.USD_PER_SHARE:
        return f"${value:.2f}"
    return f"{value:.2f}%" if unit is Unit.PERCENT else f"{value:g}"


# ---- registered metrics -------------------------------------------------------------------


def _from_documents(
    ctx: CallContext, metric: Metric, period: FiscalPeriod, basis: Basis, segment: str | None
) -> Figure | None:
    for doc in ctx.documents:
        facts = doc.find(metric, period, basis=basis, segment=segment, kind=ValueKind.LEVEL)
        if facts:
            f = facts[0]
            table = next(t for t in doc.tables if t.title == f.table_title)
            cell = next(
                v
                for v in table.values
                if v.row_label == f.row_label and v.column_label == f.column_label
            )
            return Figure(
                f.value,
                f.unit,
                f.basis,
                f.precision,
                (doc.cell_citation(table, cell),),
                f.raw if f.unit is not Unit.USD else _fmt(f.value, f.unit),
            )
    return None


def _from_xbrl(ctx: CallContext, metric: Metric, period: FiscalPeriod) -> Figure | None:
    if ctx.xbrl is None or period.fiscal_quarter is None or period.span != PeriodSpan.QUARTER:
        return None
    try:
        v = ctx.xbrl.quarter(metric, period.fiscal_year, period.fiscal_quarter)
    except (KeyError, ValueError):
        return None
    if v is None:
        return None
    precision = 0.5e6 if v.unit is Unit.USD else 0.005
    if v.derivation != "reported":
        precision *= 3  # each input was rounded (F-011)
    return Figure(
        v.value,
        v.unit,
        Basis.GAAP,
        precision,
        tuple(v.citations(ctx.company.cik)),
        _fmt(v.value, v.unit),
        f"XBRL ({v.derivation})",
    )


def level(
    ctx: CallContext,
    metric: Metric,
    period: FiscalPeriod,
    basis: Basis,
    *,
    segment: str | None = None,
    raw_label: str = "",
) -> Figure | None:
    """The official level for one basis (GAAP or non-GAAP), or None if not found."""
    if metric in DERIVED:
        return DERIVED[metric](ctx, period, basis)
    if metric is Metric.OTHER:
        return find_row(ctx, [raw_label], period) if raw_label else None
    found = _from_documents(ctx, metric, period, basis, segment)
    if found is None and metric in BASIS_NEUTRAL:
        other = Basis.NON_GAAP if basis is Basis.GAAP else Basis.GAAP
        found = _from_documents(ctx, metric, period, other, segment)
    if found is None and basis is Basis.GAAP and segment is None:
        found = _from_xbrl(ctx, metric, period)
    return found


def levels(
    ctx: CallContext,
    metric: Metric,
    period: FiscalPeriod,
    basis: Basis,
    *,
    segment: str | None = None,
    raw_label: str = "",
) -> dict[Basis, Figure]:
    """For an unspecified basis, both GAAP and non-GAAP (when they exist)."""
    wanted = [Basis.GAAP, Basis.NON_GAAP] if basis is Basis.UNSPECIFIED else [basis]
    out: dict[Basis, Figure] = {}
    for b in wanted:
        f = level(ctx, metric, period, b, segment=segment, raw_label=raw_label)
        if f is not None:
            out[b] = f
    return out


# ---- rows by label ------------------------------------------------------------------------


def _stem(word: str) -> str:
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
        return word[:-1]
    return word


def normalize_label(label: str) -> frozenset[str]:
    """'Other income, net' and 'Net other income' -> the same set of word stems."""
    words = re.findall(r"[a-z]+", label.casefold().replace("non-gaap", "nongaap"))
    return frozenset(
        _stem(w) for w in words if w not in ("and", "the", "of", "total", "net", "our")
    )


def _rows(
    ctx: CallContext, label: str, period: FiscalPeriod
) -> Iterator[tuple[EarningsDocument, Figure]]:
    want = normalize_label(label)
    want_text = label.casefold()
    for doc in ctx.documents:
        for table in doc.tables:
            for v in table.values:
                if normalize_label(v.row_label) != want:
                    continue
                if v.parent_label and "change" in v.parent_label.casefold():
                    continue  # cash-flow "changes in" rows are movements, not balances
                if column_period(v.column_label, ctx.calendar) != period:
                    continue
                if table.scale is None and v.suffix != "%" and "per share" not in want_text:
                    continue  # unknown units are refused, not guessed (D-027, F-017)
                value = doc.cell_value(table, v)
                scale = value / v.number if v.number else 1.0
                unit = Unit.PERCENT if v.suffix in ("%",) else Unit.USD
                yield (
                    doc,
                    Figure(
                        value,
                        unit,
                        Basis.NON_GAAP if "non-gaap" in v.row_label.lower() else Basis.GAAP,
                        half_last_digit(v.raw) * abs(scale),
                        (doc.cell_citation(table, v),),
                        f"{v.raw} ({v.row_label}, {v.column_label})",
                    ),
                )


def find_row(ctx: CallContext, labels: list[str], period: FiscalPeriod) -> Figure | None:
    for label in labels:
        for _, fig in _rows(ctx, label, period):
            return fig
    return None


# ---- derived metrics ----------------------------------------------------------------------


def _capital_returned(ctx: CallContext, period: FiscalPeriod, basis: Basis) -> Figure | None:
    buy = find_row(ctx, ["Payments related to repurchases of common stock"], period)
    div = find_row(ctx, ["Dividends paid"], period)
    if buy is None or div is None:
        return None
    total = -(buy.value + div.value)
    return Figure(
        total,
        Unit.USD,
        Basis.GAAP,
        buy.precision + div.precision,
        buy.citations + div.citations,
        _fmt(total, Unit.USD),
        f"repurchases {buy.label} + dividends {div.label}",
    )


def _tax_rate(ctx: CallContext, period: FiscalPeriod, basis: Basis) -> Figure | None:
    if basis is Basis.NON_GAAP:
        op = find_row(ctx, ["Non-GAAP operating income"], period)
        other = find_row(ctx, ["Non-GAAP total other income, net"], period)
        net = find_row(ctx, ["Non-GAAP net income"], period)
        if op is None or other is None or net is None:
            return None
        pretax = op.value + other.value
        rate = 100.0 * (pretax - net.value) / pretax
        cites = op.citations + other.citations + net.citations
        how = f"1 - net income {net.label} / (operating income {op.label} + other {other.label})"
    else:
        tax = find_row(ctx, ["Income tax expense"], period)
        pretax_f = find_row(ctx, ["Income before income tax"], period)
        if tax is None or pretax_f is None:
            return None
        rate = 100.0 * tax.value / pretax_f.value
        cites = tax.citations + pretax_f.citations
        how = f"tax {tax.label} / income before tax {pretax_f.label}"
    return Figure(rate, Unit.PERCENT, basis, 0.005, cites, f"{rate:.2f}%", how)


DERIVED: dict[Metric, Callable[[CallContext, FiscalPeriod, Basis], Figure | None]] = {
    Metric.CAPITAL_RETURNED: _capital_returned,
    Metric.TAX_RATE: _tax_rate,
}
