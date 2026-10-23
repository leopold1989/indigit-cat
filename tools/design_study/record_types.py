from dataclasses import dataclass
from enum import StrEnum


class RecordStatus(StrEnum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    MISSING = "missing"
    INVALID = "invalid"


class MetricState(StrEnum):
    AVAILABLE = "available"
    PARTIAL = "partial"
    UNKNOWN = "unknown"
    INAPPLICABLE = "inapplicable"


@dataclass(frozen=True, slots=True)
class Artifact:
    path: str
    size_bytes: int
    sha256: str


@dataclass(frozen=True, slots=True)
class Metric:
    name: str
    case_id: str
    value: float | None
    state: MetricState
    column: str | None
    unit: str
    method: str
    row: int | None
    end_time_s: float | None
    csv_sha256: str | None
    frame: str
    reason: str


@dataclass(frozen=True, slots=True)
class NativeRecording:
    csv: Artifact
    manifest: Artifact
    columns: tuple[str, ...]
    rows: tuple[tuple[float | None, ...], ...]
    partial: bool


@dataclass(frozen=True, slots=True)
class CaseRecord:
    case_id: str
    candidate_id: str
    scenario_id: str
    model_version: str
    csv_schema: str
    execution_status: str
    status: RecordStatus
    reason: str
    csv: Artifact | None
    manifest: Artifact | None
    row_count: int
    end_time_s: float | None
    hash_matches: bool
    semantic_matches: bool
    metrics: tuple[Metric, ...]


@dataclass(frozen=True, slots=True)
class StudyIndex:
    schema: str
    study_identity: str
    model: str
    powertrain: str
    complete: bool
    definition: Artifact
    plan: Artifact
    execution: Artifact
    build_receipt: Artifact
    execution_start: Artifact
    execution_status: str
    cases: tuple[CaseRecord, ...]
    scientific_validation: str = "unvalidated"
    numerical_reproduction: str = "not_checked"
