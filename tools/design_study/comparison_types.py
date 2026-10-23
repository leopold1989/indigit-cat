from dataclasses import dataclass
from enum import StrEnum

from .record_types import Artifact, CaseRecord, Metric, RecordStatus
from .schema import Objective
from .target_types import Feasibility


class ComparisonStatus(StrEnum):
    COMPARED = "compared"
    EMPTY = "empty"
    NO_OBJECTIVES = "no_objectives"
    NO_FEASIBLE = "no_feasible_candidates"
    NO_COMPARABLE = "no_comparable_candidates"
    INCOMPATIBLE = "incompatible"


class Disposition(StrEnum):
    FRONTIER = "frontier"
    DOMINATED = "dominated"
    EXCLUDED = "excluded"


@dataclass(frozen=True, slots=True)
class ComparisonScope:
    group_id: str
    scenario_id: str
    candidate_ids: tuple[str, ...]
    varied_parameters: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ComparisonPoint:
    model: str
    powertrain: str
    record: CaseRecord
    feasibility: Feasibility


@dataclass(frozen=True, slots=True)
class ExclusionReason:
    code: str
    detail: str


@dataclass(frozen=True, slots=True)
class ComparisonEntry:
    case_id: str
    candidate_id: str
    scenario_id: str
    model: str
    powertrain: str
    model_version: str
    csv_schema: str
    actual_endpoint_s: float | None
    record_status: RecordStatus
    execution_status: str
    csv: Artifact | None
    manifest: Artifact | None
    feasibility: Feasibility
    objective_evidence: tuple[Metric, ...]
    disposition: Disposition
    reasons: tuple[ExclusionReason, ...]
    dominated_by: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ScenarioComparison:
    scope: ComparisonScope
    status: ComparisonStatus
    reason: str
    incompatible_fields: tuple[str, ...]
    frontier: tuple[str, ...]
    entries: tuple[ComparisonEntry, ...]


@dataclass(frozen=True, slots=True)
class Comparison:
    schema: str
    study_identity: str
    definition: Artifact
    plan: Artifact
    execution: Artifact
    index_sha256: str
    objectives: tuple[Objective, ...]
    record_integrity_complete: bool
    execution_status: str
    status: str
    comparisons: tuple[ScenarioComparison, ...]
    numerical_reproduction: str
    scientific_validation: str
    independent_review: str = "not_independently_reviewed"
    interpretation: str = "finite declared feasible samples only; not a global optimum or scientific validation"
