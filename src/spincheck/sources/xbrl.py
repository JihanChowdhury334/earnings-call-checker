"""XBRL facts from the EDGAR companyfacts API, matched to periods by date.

Ignore companyfacts' `fy`/`fp` fields: they label the *filing* that reported the number,
not the period the number covers (FAILURES.md F-002). We match on start/end dates only.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Literal

from spincheck.sources.edgar.client import EdgarClient
from spincheck.sources.edgar.urls import companyfacts_url

Policy = Literal["original", "latest"]


@dataclass(frozen=True)
class XbrlFact:
    concept: str  # "us-gaap:Revenues"
    unit: str  # "USD", "USD/shares", "pure"
    start: date | None  # None for point-in-time facts (balance sheet)
    end: date
    value: float
    accession: str
    form: str
    filed: date
    frame: str | None = None

    @property
    def days(self) -> int | None:
        return None if self.start is None else (self.end - self.start).days + 1


def parse_companyfacts(data: dict[str, Any]) -> dict[tuple[str, str], list[XbrlFact]]:
    """Index every fact by (concept, unit)."""
    out: dict[tuple[str, str], list[XbrlFact]] = defaultdict(list)
    for taxonomy, concepts in data["facts"].items():
        for name, body in concepts.items():
            concept = f"{taxonomy}:{name}"
            for unit, facts in body["units"].items():
                for f in facts:
                    out[(concept, unit)].append(
                        XbrlFact(
                            concept=concept,
                            unit=unit,
                            start=date.fromisoformat(f["start"]) if "start" in f else None,
                            end=date.fromisoformat(f["end"]),
                            value=float(f["val"]),
                            accession=f["accn"],
                            form=f["form"],
                            filed=date.fromisoformat(f["filed"]),
                            frame=f.get("frame"),
                        )
                    )
    return dict(out)


class CompanyFacts:
    def __init__(self, cik: int, facts: dict[tuple[str, str], list[XbrlFact]]) -> None:
        self.cik = cik
        self._facts = facts

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> CompanyFacts:
        return cls(int(data["cik"]), parse_companyfacts(data))

    @classmethod
    def fetch(cls, client: EdgarClient, cik: int) -> CompanyFacts:
        return cls.from_json(client.get_json(companyfacts_url(cik)))

    def has(self, concept: str, unit: str) -> bool:
        return (concept, unit) in self._facts

    def contains(
        self, concept: str, unit: str, start: date | None, end: date, accession: str
    ) -> bool:
        """Whether this exact fact (concept, period, filing) exists: used to check citations."""
        return any(
            f.start == start and f.end == end and f.accession == accession
            for f in self._facts.get((concept, unit), [])
        )

    def lookup(
        self,
        concept: str,
        unit: str,
        start: date | None,
        end: date,
        *,
        as_of: date | None = None,
        policy: Policy = "original",
        tolerance_days: int = 0,
    ) -> XbrlFact | None:
        """The fact for exactly this period.

        policy="original": the value as first reported (what was known on the call day).
        policy="latest": the most recently filed value (includes later restatements).
        as_of: ignore anything filed after this date.
        """
        tol = timedelta(days=tolerance_days)
        matches = [
            f
            for f in self._facts.get((concept, unit), [])
            if abs(f.end - end) <= tol
            and (
                (start is None and f.start is None)
                or (start is not None and f.start is not None and abs(f.start - start) <= tol)
            )
            and (as_of is None or f.filed <= as_of)
            and form_is_periodic(f.form)
        ]
        if not matches:
            return None
        # Prefer exact date matches, then by filing date per policy.
        matches.sort(key=lambda f: (f.end != end or f.start != start, f.filed, f.accession))
        exact_first = [m for m in matches if m.end == end and m.start == start] or matches
        return exact_first[0] if policy == "original" else exact_first[-1]

    def restatements(
        self, concept: str, unit: str, start: date | None, end: date
    ) -> list[XbrlFact]:
        """All filed values for one period, oldest first. Differing values = a restatement."""
        found = [
            f
            for f in self._facts.get((concept, unit), [])
            if f.end == end and f.start == start and form_is_periodic(f.form)
        ]
        return sorted(found, key=lambda f: f.filed)


def form_is_periodic(form: str) -> bool:
    """Financial statements come from 10-Q/10-K (and amendments), not 8-K exhibits."""
    return form.split("/")[0] in ("10-Q", "10-K")
