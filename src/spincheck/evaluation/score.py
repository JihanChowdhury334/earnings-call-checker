"""Score verdicts against the gold set: did we reach the same status and spin flags?"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field

from spincheck.evaluation.gold import GoldRecord
from spincheck.schema import SpinFlag, Verdict


@dataclass(frozen=True)
class RecordResult:
    gold_id: str
    expected: Verdict
    actual: Verdict

    @property
    def status_ok(self) -> bool:
        return self.expected.status is self.actual.status

    @property
    def flags_ok(self) -> bool:
        return set(self.expected.flags) == set(self.actual.flags)

    @property
    def ok(self) -> bool:
        return self.status_ok and self.flags_ok


@dataclass
class FlagScore:
    true_pos: int = 0
    false_pos: int = 0
    false_neg: int = 0

    @property
    def precision(self) -> float | None:
        n = self.true_pos + self.false_pos
        return self.true_pos / n if n else None

    @property
    def recall(self) -> float | None:
        n = self.true_pos + self.false_neg
        return self.true_pos / n if n else None


@dataclass
class ScoreReport:
    results: list[RecordResult]
    flags: dict[SpinFlag, FlagScore] = field(default_factory=dict)
    confusion: Counter[tuple[str, str]] = field(default_factory=Counter)  # (expected, actual)

    @property
    def n(self) -> int:
        return len(self.results)

    @property
    def accuracy(self) -> float:
        return sum(r.ok for r in self.results) / self.n if self.n else 0.0

    @property
    def mismatches(self) -> list[RecordResult]:
        return [r for r in self.results if not r.ok]

    def to_dict(self) -> dict[str, object]:
        return {
            "n": self.n,
            "exact_match": self.accuracy,
            "status_match": sum(r.status_ok for r in self.results) / self.n if self.n else 0.0,
            "flags": {
                f.value: {
                    "tp": s.true_pos,
                    "fp": s.false_pos,
                    "fn": s.false_neg,
                    "precision": s.precision,
                    "recall": s.recall,
                }
                for f, s in self.flags.items()
            },
            "confusion": [
                {"expected": e, "actual": a, "count": c}
                for (e, a), c in sorted(self.confusion.items())
            ],
            "mismatches": [
                {
                    "gold_id": r.gold_id,
                    "expected": r.expected.status.value,
                    "expected_flags": [f.value for f in r.expected.flags],
                    "actual": r.actual.status.value,
                    "actual_flags": [f.value for f in r.actual.flags],
                    "explanation": r.actual.explanation,
                }
                for r in self.mismatches
            ],
        }

    def markdown(self, title: str) -> str:
        lines = [
            f"## {title}",
            "",
            f"{sum(r.ok for r in self.results)} of {self.n} claims match the gold verdict "
            f"(status and spin flags): {self.accuracy:.0%}.",
            "",
            "| Spin flag | Found correctly | False alarms | Missed |",
            "|---|---|---|---|",
        ]
        for f in SpinFlag:
            s = self.flags.get(f, FlagScore())
            lines.append(f"| {f.value} | {s.true_pos} | {s.false_pos} | {s.false_neg} |")
        if self.mismatches:
            lines += ["", "Mismatches:", ""]
            for r in self.mismatches:
                lines.append(
                    f"- `{r.gold_id}`: expected {r.expected.status.value} "
                    f"{[f.value for f in r.expected.flags]}, got {r.actual.status.value} "
                    f"{[f.value for f in r.actual.flags]}. {r.actual.explanation}"
                )
        return "\n".join(lines)


def score(records: list[GoldRecord], resolve: Callable[[GoldRecord], Verdict]) -> ScoreReport:
    report = ScoreReport(results=[], flags={f: FlagScore() for f in SpinFlag})
    for rec in records:
        actual = resolve(rec)
        report.results.append(RecordResult(rec.gold_id, rec.expected, actual))
        report.confusion[(rec.expected.status.value, actual.status.value)] += 1
        exp, got = set(rec.expected.flags), set(actual.flags)
        for f in SpinFlag:
            s = report.flags[f]
            s.true_pos += f in exp and f in got
            s.false_pos += f not in exp and f in got
            s.false_neg += f in exp and f not in got
    return report
