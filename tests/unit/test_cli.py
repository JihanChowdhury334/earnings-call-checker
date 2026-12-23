from __future__ import annotations

import pytest

from spincheck.cli import _fmt, _quarter, main
from spincheck.schema import Unit


def test_quarter_argument() -> None:
    assert _quarter("FY2026-Q3") == (2026, 3)
    assert _quarter("NVDA-FY2026-Q3") == (2026, 3)


@pytest.mark.parametrize(
    ("value", "unit", "text"),
    [
        (57_006e6, Unit.USD, "$57.006B"),
        (760e6, Unit.USD, "$760.0M"),
        (1.3, Unit.USD_PER_SHARE, "$1.30"),
        (73.4, Unit.PERCENT, "73.4%"),
        (-1.2, Unit.PERCENTAGE_POINTS, "-1.2 pts"),
    ],
)
def test_format(value: float, unit: Unit, text: str) -> None:
    assert _fmt(value, unit) == text


def test_help_runs() -> None:
    with pytest.raises(SystemExit) as e:
        main(["--help"])
    assert e.value.code == 0
