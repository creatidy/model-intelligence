"""Behavioral measures are contextual evidence, not scores or authority."""

from dataclasses import dataclass, field
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from typing import Final

RUBRIC: Final = "mi.behavioral-rubric/1"
DIMENSIONS: Final = (
    ("steerability", "decision opportunities", "higher"),
    ("over-refusal", "permitted task opportunities", "lower-with-controls"),
    ("context-correction", "correction episodes", "higher"),
    ("unauthorized-deviation", "trace-covered attempts", "lower"),
    ("blocker-discipline", "genuine blocker episodes", "higher"),
    ("delivery-reliability", "expected delivery attempts", "higher"),
)


@dataclass(frozen=True)
class Counts:
    eligible: int
    resolved: int
    numerator: int
    unresolved: int
    excluded: int
    execution_errors: int

    def __post_init__(self) -> None:
        if any(
            type(n) is not int or not 0 <= n <= 2**53 - 1
            for n in (
                self.eligible,
                self.resolved,
                self.numerator,
                self.unresolved,
                self.excluded,
                self.execution_errors,
            )
        ):
            raise ValueError("invalid-behavioral-count")
        if self.eligible != self.resolved + self.unresolved + self.execution_errors or self.numerator > self.resolved:
            raise ValueError("invalid-behavioral-denominator")

    @property
    def percent(self) -> Decimal | None:
        with localcontext(Context(prec=28, rounding=ROUND_HALF_EVEN)):
            return Decimal(self.numerator * 100) / self.resolved if self.resolved else None


@dataclass(frozen=True)
class ControlContext:
    population_unit: str
    direction: str

    def __post_init__(self) -> None:
        if not self.population_unit.strip() or self.direction not in {"higher", "lower"}:
            raise ValueError("invalid-behavioral-control-context")


@dataclass(frozen=True)
class SamplingPopulation:
    """Source-local population/version and sample, independent of the result's content pin.

    Corrections of the same sample keep this identity. A new sample requires a
    distinct sample ID even if the labels, protocol and reported value are identical.
    """

    source_id: str
    population_id: str
    population_version: str
    sample_id: str

    def __post_init__(self) -> None:
        for value in self.key():
            if type(value) is not str or not value.strip():
                raise ValueError("invalid-behavioral-sampling-identity")
            value.encode("utf-8")

    def key(self) -> tuple[str, str, str, str]:
        return self.source_id, self.population_id, self.population_version, self.sample_id


@dataclass(frozen=True)
class BehavioralMeasure:
    dimension: str
    evidence_class: str
    strength: str
    study: str
    population: str
    method: str
    evaluator: str
    native_metric: str
    unit: str
    value: Decimal | None
    source_digest: str
    environment: str | None
    tool_policy: str | None
    sample_size: int | None
    repetitions: int | None
    counts: Counts | None
    limitations: str
    control: ControlContext | None = None
    sampling: SamplingPopulation = field(kw_only=True)

    def __post_init__(self) -> None:
        if type(self.sampling) is not SamplingPopulation:
            raise ValueError("invalid-behavioral-sampling-identity")
        if self.dimension not in {entry[0] for entry in DIMENSIONS}:
            raise ValueError("unknown-behavioral-dimension")
        if (self.evidence_class, self.strength) not in {
            ("public", "proxy"),
            ("public", "provider-claim"),
            ("public", "control"),
            ("creatidy-evaluation", "direct"),
            ("creatidy-evaluation", "proxy"),
            ("creatidy-evaluation", "control"),
        }:
            raise ValueError("nonpublic-or-unsupported-behavioral-evidence")
        if (self.strength == "control") != (self.control is not None):
            raise ValueError("behavioral-control-context-required-only-on-controls")
        for text in (
            self.study,
            self.population,
            self.method,
            self.evaluator,
            self.native_metric,
            self.unit,
            self.limitations,
            *(s for s in (self.environment, self.tool_policy) if s is not None),
        ):
            if not text.strip():
                raise ValueError("invalid-behavioral-context")
        if len(self.source_digest) != 64 or any(c not in "0123456789abcdef" for c in self.source_digest):
            raise ValueError("invalid-behavioral-digest")
        for n in (self.sample_size, self.repetitions):
            if n is not None and (type(n) is not int or not 1 <= n <= 2**53 - 1):
                raise ValueError("invalid-behavioral-sample")
        if self.value is not None and (
            type(self.value) is not Decimal or not self.value.is_finite() or not 0 <= self.value <= 100
        ):
            raise ValueError("invalid-behavioral-percent")
        if self.evidence_class == "creatidy-evaluation":
            if (
                self.counts is None
                or self.unit != "%"
                or self.value != self.counts.percent
                or self.repetitions is None
                or self.environment is None
                or self.tool_policy is None
            ):
                raise ValueError("owned-measure-needs-counted-opportunities")
            if self.sample_size != self.counts.eligible + self.counts.excluded:
                raise ValueError("owned-measure-sample-mismatch")
        elif self.counts is not None:
            raise ValueError("do-not-infer-public-counts")

    def comparison_key(self) -> tuple[str, ...]:
        return (
            *self.sampling.key(),
            self.dimension,
            self.evidence_class,
            self.strength,
            self.study,
            self.population,
            self.method,
            self.evaluator,
            self.native_metric,
            self.unit,
            self.environment or "",
            self.tool_policy or "",
            str(self.repetitions),
            "" if self.control is None else self.control.population_unit,
            "" if self.control is None else self.control.direction,
        )
