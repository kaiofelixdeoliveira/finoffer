"""
Continuous quality gate (AIA-07, FR-16).

Compares an evaluation report (metric name -> value, as produced by the AIA-02 harness) with
thresholds. The thresholds are decided by the model-selection ADR (AIA-03) and injected here;
this module invents none. A metric that is missing from the report counts as a failure.
"""

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class Threshold:
    metric: str
    limit: float
    kind: str = "min"  # "min": value must be >= limit; "max": value must be <= limit

    def __post_init__(self) -> None:
        if self.kind not in ("min", "max"):
            raise ValueError(f"kind must be 'min' or 'max', got {self.kind!r}")


@dataclass(frozen=True)
class Violation:
    metric: str
    limit: float
    kind: str
    value: float | None


@dataclass(frozen=True)
class GateResult:
    violations: tuple[Violation, ...]

    @property
    def passed(self) -> bool:
        return not self.violations


def evaluate(report: Mapping[str, float], thresholds: list[Threshold]) -> GateResult:
    violations = []
    for t in thresholds:
        value = report.get(t.metric)
        ok = value is not None and (value >= t.limit if t.kind == "min" else value <= t.limit)
        if not ok:
            violations.append(Violation(t.metric, t.limit, t.kind, value))
    return GateResult(tuple(violations))
