from dataclasses import dataclass
from enum import StrEnum

from .record_types import Artifact
from .result_types import ProcessReceipt


class ReplayState(StrEnum):
    REPRODUCED = "reproduced"
    MISMATCH = "mismatch"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class NumericalOutcome:
    state: ReplayState
    hash_matches: bool | None = None
    structure_matches: bool | None = None
    rows: int | None = None
    max_normalized_difference: float | None = None
    worst_column: str | None = None
    tolerance: float | None = None
    reason: str = ""


@dataclass(frozen=True, slots=True)
class AttemptMarker:
    schema: str
    sequence: int
    case_id: str
    execution_sha256: str
    index_sha256: str
    csv_sha256: str
    manifest_sha256: str
    solver_sha256: str
    wall_s_charged: float
    argv: tuple[str, ...]
    created_at: str


@dataclass(frozen=True, slots=True)
class ReplayAttempt:
    schema: str
    sequence: int
    case_id: str
    execution_sha256: str
    index_sha256: str
    csv: Artifact
    manifest: Artifact
    wall_s_charged: float
    process: ProcessReceipt
    outcome: NumericalOutcome
    scratch_bytes_after: int
    scratch_cleanup: str
    inputs_unchanged: bool


@dataclass(frozen=True, slots=True)
class ReplayReceipt:
    schema: str
    study_identity: str
    execution_sha256: str
    index_sha256: str
    state: ReplayState
    attempts: tuple[ReplayAttempt, ...]
    invocations_consumed: int
    invocations_remaining: int
    wall_s_charged: float
    wall_s_remaining: float
    scientific_validation: str = "unvalidated"
    independent_review: str = "not_independently_reviewed"
