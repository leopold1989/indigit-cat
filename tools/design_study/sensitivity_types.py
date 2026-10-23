from dataclasses import dataclass

from .comparison_types import ScenarioComparison
from .record_types import Artifact, Metric, RecordStatus
from .schema import Direction, Objective
from .sensitivity_schema import SensitivityDeclaration
from .target_types import Feasibility


@dataclass(frozen=True, slots=True)
class SensitivitySelection:
    group_id: str
    parameter: str
    metric: str
    declaration_id: str | None = None


@dataclass(frozen=True, slots=True)
class MetricIdentity:
    model: str
    powertrain: str
    model_version: str
    csv_schema: str
    scenario_id: str
    actual_endpoint_s: float | None
    name: str
    column: str | None
    unit: str
    method: str
    frame: str


@dataclass(frozen=True, slots=True)
class SensitivitySample:
    family_id: str
    level: str
    candidate_id: str
    case_id: str
    parameter_value: float
    parameter_unit: str
    evidence: Metric | None
    identity: MetricIdentity | None
    csv: Artifact | None
    manifest: Artifact | None
    record_status: RecordStatus
    execution_status: str
    feasibility: Feasibility
    valid: bool
    reason: str


@dataclass(frozen=True, slots=True)
class LocalResponse:
    family_id: str
    level: str
    baseline: SensitivitySample
    point: SensitivitySample
    input_unit: str
    output_unit: str
    quotient_unit: str
    delta_input: float | None
    delta_output: float | None
    quotient: float | None
    state: str
    reason: str


@dataclass(frozen=True, slots=True)
class LevelRelation:
    level: str
    relation: str


@dataclass(frozen=True, slots=True)
class PairStability:
    family_a: str
    family_b: str
    relations: tuple[LevelRelation, ...]
    state: str


@dataclass(frozen=True, slots=True)
class RankingStability:
    direction: Direction | None
    state: str
    reason: str
    pairs: tuple[PairStability, ...]
    numerical_robustness: str = "undetermined"
    limitation: str = "exact recorded finite-point order only; no solution-error or uncertainty bound, confidence, or global stability guarantee"


@dataclass(frozen=True, slots=True)
class LevelFront:
    level: str
    comparison: ScenarioComparison
    frontier_families: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class SensitivityScenario:
    scenario_id: str
    samples: tuple[SensitivitySample, ...]
    responses: tuple[LocalResponse, ...]
    ranking: RankingStability
    fronts: tuple[LevelFront, ...]
    frontier_state: str


@dataclass(frozen=True, slots=True)
class SensitivityAnalysis:
    declaration: SensitivityDeclaration
    scenarios: tuple[SensitivityScenario, ...]
    state: str


@dataclass(frozen=True, slots=True)
class SensitivityReport:
    schema: str
    study_identity: str
    definition: Artifact
    plan: Artifact
    execution: Artifact
    index_sha256: str
    objectives: tuple[Objective, ...]
    analysis: SensitivityAnalysis
    record_integrity_complete: bool
    execution_status: str
    numerical_reproduction: str
    scientific_validation: str
    independent_review: str = "not_independently_reviewed"
