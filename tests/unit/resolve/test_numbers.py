"""Comparing spoken numbers with official ones."""

from __future__ import annotations

import pytest

from spincheck.resolve.lookup import normalize_label
from spincheck.resolve.numbers import Match, compare, stated_step
from spincheck.schema import Approximation, FiscalPeriod
from spincheck.sources.press_release import column_period
from tests.helpers import calendar


@pytest.mark.parametrize(
    ("number", "quote", "mult", "step"),
    [
        (57.0, "a record $57.0 billion", 1e9, 0.1e9),
        (57.0, "about $57 billion", 1e9, 1e9),
        (62.0, "up 62% from a year ago", 1.0, 1.0),
        (15.9, "rate was 15.9%", 1.0, 0.1),
        (1250.0, "$1,250 million", 1e6, 1e6),
        (2.5, "no match in quote", 1.0, 0.1),
    ],
)
def test_stated_step_reads_the_quote(number: float, quote: str, mult: float, step: float) -> None:
    assert stated_step(number, quote, mult) == pytest.approx(step)


def cmp(
    stated: float,
    official: float,
    approx: Approximation = Approximation.EXACT,
    fav: int = 1,
    step: float = 1.0,
) -> Match:
    return compare(stated, official, step=step, approximation=approx, favorable=fav).match


def test_compare() -> None:
    assert cmp(62, 62.49) is Match.OK
    assert cmp(63, 62.49) is Match.ROUNDED_UP
    assert cmp(62, 62.6) is Match.ROUNDED_DOWN
    assert cmp(65, 62.49) is Match.WRONG
    # For expenses, saying less than the truth is the flattering direction.
    assert cmp(4, 4.6, fav=-1) is Match.ROUNDED_UP
    # Neutral metrics (tax rates) are just right or wrong.
    assert cmp(17, 17.7, fav=0) is Match.WRONG
    assert cmp(12, 11.9, Approximation.APPROX) is Match.OK
    assert cmp(50, 57, Approximation.AT_LEAST) is Match.OK
    assert cmp(60, 57, Approximation.AT_LEAST) is Match.WRONG


def test_labels_match_regardless_of_word_order() -> None:
    assert normalize_label("Net other income") == normalize_label("Other income, net")
    assert normalize_label("Inventory") == normalize_label("Inventories")
    assert normalize_label("Accounts receivable") == normalize_label("Accounts receivable, net")
    assert normalize_label("Interest income") != normalize_label("Interest expense")


def test_balance_sheet_dates_map_to_quarters() -> None:
    c = calendar("NVDA")
    assert column_period("October 26, 2025", c) == FiscalPeriod(fiscal_year=2026, fiscal_quarter=3)
    assert column_period("Three Months Ended October 26, 2025", c) == FiscalPeriod(
        fiscal_year=2026, fiscal_quarter=3
    )
    assert column_period("Total", c) is None
