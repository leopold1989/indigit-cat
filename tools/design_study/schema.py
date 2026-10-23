from dataclasses import dataclass
from enum import StrEnum
from typing import NewType

from .sensitivity_schema import SensitivityDeclaration

Identifier = NewType("Identifier", str)
ContentHash = NewType("ContentHash", str)


class Model(StrEnum):
    LEGACY = "legacy"
    EXTENDED = "extended"


class Powertrain(StrEnum):
    COMBUSTION = "combustion"
    ELECTRIC = "electric"


class Source(StrEnum):
    OFFICIAL_SPEC = "official_spec"
    MEASURED = "measured"
    CALIBRATED = "calibrated"
    ESTIMATED = "estimated"
    ASSUMED = "assumed"


class Operator(StrEnum):
    AT_LEAST = ">="
    AT_MOST = "<="


class Direction(StrEnum):
    MINIMIZE = "minimize"
    MAXIMIZE = "maximize"


@dataclass(frozen=True, slots=True)
class Parameter:
    name: str
    value: float | None
    unit: str
    source: Source
    reference: str
    range: tuple[float, float]
    calibration_status: str


@dataclass(frozen=True, slots=True)
class Variant:
    id: Identifier
    label: str
    overrides: tuple[Parameter, ...]


@dataclass(frozen=True, slots=True)
class ComparisonGroup:
    id: Identifier
    candidate_ids: tuple[Identifier, ...]
    scenario_ids: tuple[Identifier, ...]
    varied_parameters: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Target:
    id: Identifier
    metric: str
    unit: str
    operator: Operator
    threshold: float
    required: bool
    scenario_ids: tuple[Identifier, ...]


@dataclass(frozen=True, slots=True)
class Objective:
    metric: str
    direction: Direction


@dataclass(frozen=True, slots=True)
class Limits:
    max_cases: int
    max_invocations: int
    case_timeout_s: float
    total_timeout_s: float
    max_csv_bytes: int
    max_disk_bytes: int


@dataclass(frozen=True, slots=True)
class StudyDefinition:
    schema: str
    study_id: Identifier
    title: str
    model: Model
    powertrain: Powertrain
    baseline: tuple[Parameter, ...]
    candidates: tuple[Variant, ...]
    scenarios: tuple[Variant, ...]
    comparison_groups: tuple[ComparisonGroup, ...]
    targets: tuple[Target, ...]
    objectives: tuple[Objective, ...]
    limits: Limits
    canonical_json: str
    study_identity: ContentHash
    sensitivities: tuple[SensitivityDeclaration, ...] = ()


@dataclass(frozen=True, slots=True)
class ModelContract:
    model_version: str
    csv_schema: str
    manifest_schema: str = "vehicle-experiment-manifest-1"


@dataclass(frozen=True, slots=True)
class StudyCase:
    case_id: ContentHash
    candidate_id: Identifier
    scenario_id: Identifier
    options: tuple[tuple[str, float], ...]
    contract: ModelContract
    expected_rows: int


@dataclass(frozen=True, slots=True)
class StudyPlan:
    study_identity: ContentHash
    study_id: Identifier
    model: Model
    powertrain: Powertrain
    cases: tuple[StudyCase, ...]
    estimated_rows: int
    estimated_invocations: int
    limits: Limits
