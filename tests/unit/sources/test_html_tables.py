from __future__ import annotations

import pytest

from spincheck.sources.html_tables import clean_label, parse_number, parse_tables


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("$57,006", (57006.0, "", True)),
        ("73.4%", (73.4, "%", False)),
        ("(1.2) pts", (-1.2, "pts", False)),
        ("(1)%", (-1.0, "%", False)),
        ("(4)", (-4.0, "", False)),
        ("—", (0.0, "", False)),
        ("1.0 pts", (1.0, "pts", False)),
        ("$1.30", (1.3, "", True)),
    ],
)
def test_parse_number(text: str, expected: tuple[float, str, bool]) -> None:
    assert parse_number(text) == expected


@pytest.mark.parametrize("text", ["Revenue", "2025 Outlook", "Q3 FY26", ""])
def test_non_numbers(text: str) -> None:
    assert parse_number(text) is None


def test_clean_label_strips_footnotes() -> None:
    assert clean_label("Acquisition-related costs (A)") == "Acquisition-related costs"
    assert clean_label("Non-GAAP gross margin**") == "Non-GAAP gross margin"
    assert clean_label("Net income per share:") == "Net income per share"


# Workiva-style layout: "$" and "%" in their own cells, stacked headers spanning columns.
HTML = """
<p>ACME CORP</p><p>STATEMENTS OF INCOME</p><p>(In millions, except per share data)</p>
<table>
 <tr><td colspan="3"></td><td colspan="6">Three Months Ended</td></tr>
 <tr><td colspan="3"></td><td colspan="3">Oct 26,</td><td colspan="3">Oct 27,</td></tr>
 <tr><td colspan="3"></td><td colspan="3">2025</td><td colspan="3">2024</td></tr>
 <tr><td colspan="3">Revenue</td><td>$</td><td>1,234</td><td></td><td>$</td><td>1,000</td><td></td></tr>
 <tr><td colspan="3">Gross margin</td><td colspan="2">60.5</td><td>%</td><td colspan="2">(2.0)</td><td>%</td></tr>
 <tr><td colspan="3">Net income per share:</td></tr>
 <tr><td colspan="3">Diluted</td><td>$</td><td>0.42</td><td></td><td>$</td><td>0.30</td><td></td></tr>
</table>
<table>
 <tr><td colspan="3">Net cash from operations</td><td>$</td><td>99</td><td></td><td>$</td><td>88</td><td></td></tr>
</table>
"""


def test_grid_reassembles_values_and_headers() -> None:
    t = parse_tables(HTML)[0]
    assert t.title == "ACME CORP / STATEMENTS OF INCOME / (In millions, except per share data)"
    assert t.scale == 1e6
    rev = t.find("Revenue")
    assert [(v.column_label, v.number, v.currency) for v in rev] == [
        ("Three Months Ended Oct 26, 2025", 1234.0, True),
        ("Three Months Ended Oct 27, 2024", 1000.0, True),
    ]
    gm = t.find("Gross margin")
    assert [(v.number, v.suffix) for v in gm] == [(60.5, "%"), (-2.0, "%")]


def test_label_only_rows_become_parents() -> None:
    diluted = parse_tables(HTML)[0].find("Diluted")
    assert diluted[0].parent_label == "Net income per share"
    assert diluted[0].number == 0.42


def test_page_break_continuation_inherits_columns() -> None:
    cont = parse_tables(HTML)[1]
    assert cont.continued
    assert cont.title.endswith("(continued)")
    assert cont.scale == 1e6
    assert [v.column_label for v in cont.values] == [
        "Three Months Ended Oct 26, 2025",
        "Three Months Ended Oct 27, 2024",
    ]
