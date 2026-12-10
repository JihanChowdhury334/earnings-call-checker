"""Extract numbers from SEC HTML tables, with the row and column labels that cite them.

SEC filings (mostly produced by Workiva) lay tables out on a fine grid: a number like
"$57,006" is split into a "$" cell and a "57,006" cell; "22%" into "22" and "%"; headers
stack over several rows and span several grid columns. We expand colspans into absolute
grid positions, glue split cells back into values, and label each value with the header
text directly above it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from bs4 import BeautifulSoup, Tag

from spincheck.text import normalize_text

_NUM = re.compile(
    r"^(?P<neg_open>\()?\s*(?P<cur>\$)?\s*(?P<minus>[-\u2212])?\s*(?P<num>\d[\d,]*(?:\.\d+)?)\s*"
    r"(?P<neg_close>\))?\s*(?P<suffix>%|pts?|x|bps)?\s*(?P<neg_close2>\))?$"
)
_DASH = re.compile("^[\u2014\u2013-]+$")
_SUFFIX_ONLY = re.compile(r"^(?:\)|%|\)%|%\)|pts?|bps)$")
_FOOTNOTE = re.compile(r"\s*(\([A-Z]\)|\*+|\(\d\))\s*$")
# Wrapper text SEC and Workiva put around exhibits; never part of a table's heading.
_NOISE = re.compile(
    r"^(EX-\d+(\.\d+)?|Document|Document created using Wdesk.*|Copyright \d{4} Workiva.*|"
    r"[\w-]+\.htm|\d+)$",
    re.IGNORECASE,
)
_SCALES = (("in billions", 1e9), ("in millions", 1e6), ("in thousands", 1e3))


@dataclass(frozen=True)
class TableValue:
    row_index: int
    row_label: str
    parent_label: str | None  # the nearest label-only row above, e.g. "Net income per share:"
    column_label: str
    raw: str
    number: float
    suffix: str  # "", "%", "pts", "bps", "x"
    currency: bool


@dataclass(frozen=True)
class ParsedTable:
    index: int
    title: str
    captions: tuple[str, ...]
    scale: float | None  # 1e6 for "(In millions)", None if the table doesn't say
    values: tuple[TableValue, ...] = field(repr=False)
    column_labels: tuple[str, ...] = ()  # left to right
    continued: bool = False  # continuation of the previous table (page break)

    def find(self, row_label: str, column_contains: str = "") -> list[TableValue]:
        want = row_label.casefold()
        return [
            v
            for v in self.values
            if v.row_label.casefold() == want
            and column_contains.casefold() in v.column_label.casefold()
        ]


@dataclass(frozen=True)
class _Cell:
    start: int
    end: int
    text: str


def clean_label(text: str) -> str:
    text = _FOOTNOTE.sub("", text.strip()).strip()
    return text.rstrip(":").strip()


def parse_number(text: str) -> tuple[float, str, bool] | None:
    """'(1.2) pts' -> (-1.2, 'pts', False); '$57,006' -> (57006.0, '', True); '—' -> 0."""
    t = text.strip()
    if _DASH.match(t):
        return 0.0, "", False
    m = _NUM.match(t)
    if not m:
        return None
    value = float(m["num"].replace(",", ""))
    negative = bool(m["minus"]) or (bool(m["neg_open"]) and bool(m["neg_close"] or m["neg_close2"]))
    return (-value if negative else value), (m["suffix"] or ""), bool(m["cur"])


def _grid_rows(table: Tag) -> list[list[_Cell]]:
    rows: list[list[_Cell]] = []
    for tr in table.find_all("tr"):
        col = 0
        cells: list[_Cell] = []
        for td in tr.find_all(["td", "th"], recursive=False):
            span_attr = td.get("colspan")
            span = int(span_attr) if isinstance(span_attr, str) and span_attr.isdigit() else 1
            cells.append(
                _Cell(col, col + span, normalize_text(td.get_text(" ")).replace("\n", " "))
            )
            col += span
        rows.append(cells)
    return rows


def _row_tokens(cells: list[_Cell]) -> tuple[str, list[tuple[_Cell, str]]]:
    """Split a row into its label and its value tokens (numeric cell + glued prefix/suffix)."""
    label = ""
    tokens: list[tuple[_Cell, str]] = []
    pending_prefix = ""
    for c in cells:
        if not c.text:
            continue
        if not label and not tokens and parse_number(c.text) is None and c.text not in ("$", "("):
            label = c.text
            continue
        if c.text in ("$", "(", "($"):
            pending_prefix += c.text
            continue
        if _SUFFIX_ONLY.match(c.text) and tokens:
            cell, raw = tokens[-1]
            tokens[-1] = (
                cell,
                f"{raw}{c.text}" if c.text.startswith((")", "%")) else f"{raw} {c.text}",
            )
            continue
        raw = f"{pending_prefix}{c.text}"
        pending_prefix = ""
        if parse_number(raw) is not None:
            tokens.append((c, raw))
    return label, tokens


def _context_lines(table: Tag, limit: int = 6) -> tuple[list[str], bool]:
    """Short text lines just before the table (its heading). True if a table came first."""
    lines: list[str] = []
    for s in table.find_all_previous(string=True):
        text = normalize_text(str(s)).replace("\n", " ")
        if not text:
            continue
        if s.find_parent("table") is not None:
            return list(reversed(lines)), True
        if _NOISE.match(text):
            continue
        if len(text) > 120 or len(lines) >= limit:
            break
        if not lines or lines[-1] != text:
            lines.append(text)
    return list(reversed(lines)), False


def _scale(texts: list[str]) -> float | None:
    joined = " ".join(texts).casefold()
    for phrase, factor in _SCALES:
        if phrase in joined:
            return factor
    return None


def parse_tables(html: str) -> list[ParsedTable]:
    soup = BeautifulSoup(html, "lxml")
    out: list[ParsedTable] = []
    for index, table in enumerate(soup.find_all("table")):
        rows = _grid_rows(table)
        width = max((c.end for r in rows for c in r), default=0)
        parsed_rows = [_row_tokens(r) for r in rows]
        first_data = next(
            (i for i, (label, toks) in enumerate(parsed_rows) if label and toks), None
        )
        if first_data is None:
            continue

        captions: list[str] = []
        header_rows: list[list[_Cell]] = []
        for r in rows[:first_data]:
            nonempty = [c for c in r if c.text]
            if not nonempty:
                continue
            if len(nonempty) == 1 and (
                nonempty[0].start == 0 or nonempty[0].end - nonempty[0].start >= 0.8 * width
            ):
                captions.append(nonempty[0].text)
            else:
                header_rows.append(nonempty)

        context, after_table = _context_lines(table)
        previous = out[-1] if out else None
        # A table with no column headers right after another table is a page-break
        # continuation: it inherits the previous table's title and columns.
        continued = after_table and not header_rows and previous is not None
        if continued and previous is not None:
            title = " / ".join([previous.title, *captions]) + " (continued)"
        else:
            if after_table and not context and previous is not None:
                context = [previous.title.split(" / ")[0]]
            title = " / ".join(dict.fromkeys([*context, *captions]))

        values: list[TableValue] = []
        parent: str | None = captions[-1] if captions else None
        for i, (label, toks) in enumerate(parsed_rows[first_data:], start=first_data):
            if label and not toks:
                parent = clean_label(label)
                continue
            if not label:
                continue
            inherited = previous.column_labels if continued and previous is not None else ()
            for k, (cell, raw) in enumerate(toks):
                parsed = parse_number(raw)
                assert parsed is not None
                number, suffix, currency = parsed
                col_parts = [
                    h.text
                    for hr in header_rows
                    for h in hr
                    if h.start < cell.end and cell.start < h.end and h.start > 0
                ]
                column_label = " ".join(col_parts)
                if not column_label and len(inherited) == len(toks):
                    column_label = inherited[k]
                values.append(
                    TableValue(
                        row_index=i,
                        row_label=clean_label(label),
                        parent_label=parent,
                        column_label=column_label,
                        raw=raw,
                        number=number,
                        suffix=suffix,
                        currency=currency,
                    )
                )
        header_texts = [h.text for hr in header_rows for h in hr]
        column_labels = tuple(dict.fromkeys(v.column_label for v in values if v.column_label))
        scale = _scale([*context, *captions, *header_texts])
        if continued and previous is not None and scale is None:
            scale = previous.scale
        out.append(
            ParsedTable(
                index=index,
                title=title,
                captions=tuple(captions),
                scale=scale,
                values=tuple(values),
                column_labels=column_labels
                or (previous.column_labels if continued and previous else ()),
                continued=continued,
            )
        )
    return out
