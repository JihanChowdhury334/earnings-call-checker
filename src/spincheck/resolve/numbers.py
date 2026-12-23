"""Comparing a spoken number with an official one, honoring how precisely it was said.

"$57.0 billion" claims precision to $0.1B, so anything from $56.95B to $57.05B matches.
"62%" claims whole percents. A hedge ("about", "nearly") widens the window a little.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from spincheck.schema import Approximation, Metric

APPROX_RELATIVE = 0.02  # "about $10 billion" is fine for $9.8B-$10.2B


# +1: bigger is better news; -1: smaller is better; 0: neither (rates, unknown items).
FAVORABLE: dict[Metric, int] = {
    Metric.REVENUE: 1,
    Metric.GROSS_MARGIN: 1,
    Metric.GROSS_PROFIT: 1,
    Metric.OPERATING_INCOME: 1,
    Metric.OPERATING_MARGIN: 1,
    Metric.NET_INCOME: 1,
    Metric.EPS_DILUTED: 1,
    Metric.OPERATING_CASH_FLOW: 1,
    Metric.FREE_CASH_FLOW: 1,
    Metric.CAPITAL_RETURNED: 1,
    Metric.OPERATING_EXPENSES: -1,
    Metric.TAX_RATE: 0,
    Metric.OTHER: 0,
}

_NUMBER = re.compile(r"(?P<money>\$)?(?P<n>\d[\d,]*(?:\.\d+)?)")


def stated_step(
    number: float, quote: str, multiplier: float = 1.0, *, money: bool | None = None
) -> float:
    """The size of the last digit the speaker said, in base units.

    Read from the quote, because 57.0 and 57 are the same float but not the same claim.
    `money` says whether the number is a dollar amount, so that in "$3.0 billion, down 3%"
    the 3% isn't read at the precision of the $3.0 (F-016). None: take the first match.
    """
    target = abs(number)
    matches = list(_NUMBER.finditer(quote))
    if money is not None:
        matches.sort(key=lambda m: bool(m["money"]) is not money)  # right kind first
    for m in matches:
        text = m["n"].replace(",", "")
        try:
            if float(text) == target:
                decimals = len(text.split(".")[1]) if "." in text else 0
                return 10.0**-decimals * multiplier
        except ValueError:
            continue
    decimals = 0 if float(target).is_integer() else len(repr(target).split(".")[1])
    return 10.0**-decimals * multiplier


class Match(StrEnum):
    OK = "ok"  # within what the speaker's precision and hedge allow
    ROUNDED_DOWN = "rounded_down"  # off by up to one more step, in the cautious direction
    ROUNDED_UP = "rounded_up"  # off by up to one more step, in the flattering direction
    WRONG = "wrong"


@dataclass(frozen=True)
class Comparison:
    match: Match
    stated: float
    official: float
    tolerance: float


def compare(
    stated: float,
    official: float,
    *,
    step: float,
    approximation: Approximation,
    favorable: int,
    official_precision: float = 0.0,
) -> Comparison:
    """`favorable`: +1 if a higher number is better news, -1 if lower is, 0 if neither."""
    slack = official_precision + 1e-9 * max(1.0, abs(stated))
    diff = official - stated
    if approximation is Approximation.AT_LEAST:
        ok = official >= stated - step / 2 - slack
        tol = step / 2
    elif approximation is Approximation.AT_MOST:
        ok = official <= stated + step / 2 + slack
        tol = step / 2
    else:
        tol = step / 2
        if approximation is Approximation.APPROX:
            tol = max(step, APPROX_RELATIVE * abs(stated))
        ok = abs(diff) <= tol + slack
    if ok:
        return Comparison(Match.OK, stated, official, tol)
    if abs(diff) <= tol + step + slack and favorable != 0:
        overstated = (stated - official) * favorable > 0
        return Comparison(
            Match.ROUNDED_UP if overstated else Match.ROUNDED_DOWN, stated, official, tol
        )
    return Comparison(Match.WRONG, stated, official, tol)


def pct_change(new: float, old: float) -> float:
    return 100.0 * (new - old) / abs(old)


def pct_change_precision(new: float, old: float, p_new: float, p_old: float) -> float:
    """How far printed rounding of the two inputs can move a percent change."""
    return 100.0 * (p_new / abs(old) + abs(new) * p_old / old**2)
