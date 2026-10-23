from dataclasses import dataclass
from enum import StrEnum

from .record_types import Artifact, Metric, RecordStatus
from .schema import Target


class TargetStatus(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    UNKNOWN = "unknown"
    INAPPLICABLE = "inapplicable"


class FeasibilityStatus(StrEnum):
    FEASIBLE = "feasible"
    INFEASIBLE = "infeasible"
    NOT_ASSESSED = "not_assessed"


@dataclass(frozen=True, slots=True)
class TargetResult:
    target: Target
    reduction: str
    status: TargetStatus
    evidence: Metric
    reason_code: str
    reason: str


@dataclass(frozen=True, slots=True)
class Feasibility:
    status: FeasibilityStatus
    feasible: bool
    required_count: int
    reason_code: str
    reason: str


@dataclass(frozen=True, slots=True)
class CaseEvaluation:
    case_id: str
    candidate_id: str
    scenario_id: str
    record_status: RecordStatus
    execution_status: str
    csv: Artifact | None
    manifest: Artifact | None
    targets: tuple[TargetResult, ...]
    feasibility: Feasibility


@dataclass(frozen=True, slots=True)
class CandidateEvaluation:
    candidate_id: str
    scenario_ids: tuple[str, ...]
    case_ids: tuple[str, ...]
    feasibility: Feasibility


@dataclass(frozen=True, slots=True)
class Evaluation:
    schema: str
    study_identity: str
    definition: Artifact
    execution: Artifact
    index_sha256: str
    record_integrity_complete: bool
    execution_status: str
    declared_target_count: int
    declared_required_count: int
    declaration_status: str
    cases: tuple[CaseEvaluation, ...]
    candidates: tuple[CandidateEvaluation, ...]
    numerical_reproduction: str
    scientific_validation: str
    independent_review: str = "not_independently_reviewed"
