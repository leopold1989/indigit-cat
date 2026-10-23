from dataclasses import dataclass

from .comparison_types import Comparison
from .record_types import StudyIndex
from .schema import StudyDefinition, StudyPlan
from .sensitivity_types import SensitivityAnalysis
from .target_types import Evaluation


@dataclass(frozen=True, slots=True)
class ReportStatuses:
    execution: str
    integrity: str
    numerical_reproduction: str
    scientific_validation: str
    independent_review: str = "not_independently_reviewed"
    commercial: str = "not_assessed"


@dataclass(frozen=True, slots=True)
class ReportProvenance:
    source_root: str
    build_directory: str
    source_commit: str
    source_tree: str
    source_association: str
    solver: str
    solver_sha256: str
    build_provenance: str


@dataclass(frozen=True, slots=True)
class ReportSnapshot:
    schema: str
    definition: StudyDefinition
    plan: StudyPlan
    records: StudyIndex
    index_sha256: str
    evaluation: Evaluation
    comparison: Comparison
    sensitivities: tuple[SensitivityAnalysis, ...]
    sensitivity_status: str
    provenance: ReportProvenance
    statuses: ReportStatuses
    classification: str = "uncalibrated_research_prototype"
