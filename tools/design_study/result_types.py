"""Immutable execution interface; replay and record inspection are separate consumers."""

from dataclasses import dataclass
from enum import StrEnum


class ExecutionStatus(StrEnum):
    COMPLETED = "completed"
    FAILED = "failed"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"
    RESOURCE_LIMIT = "resource_limit"
    IO_ERROR = "io_error"
    NOT_STARTED = "not_started"


@dataclass(frozen=True, slots=True)
class InvocationReservation:
    run_invocations: int
    replay_invocations: int
    invocation_timeout_s: float
    run_wall_s: float
    replay_wall_s: float


@dataclass(frozen=True, slots=True)
class ProcessReceipt:
    argv: tuple[str, ...]
    cwd: str
    environment: tuple[tuple[str, str], ...]
    status: ExecutionStatus
    pid: int | None
    started_at: str
    ended_at: str
    elapsed_s: float
    exit_code: int | None
    reaped: bool
    reason: str


@dataclass(frozen=True, slots=True)
class CaseExecution:
    case_id: str
    status: ExecutionStatus
    csv: str
    manifest: str
    stdout: str
    stderr: str
    process: ProcessReceipt | None
    reason: str


@dataclass(frozen=True, slots=True)
class ExecutionReceipt:
    schema: str
    study_identity: str
    status: ExecutionStatus
    solver: str
    solver_sha256: str
    build_receipt_sha256: str
    source_commit: str
    source_tree: str
    source_association: str
    started_at: str
    ended_at: str
    elapsed_s: float
    reservation: InvocationReservation
    invocations_started: int
    replay_invocations_remaining: int
    replay_wall_s_remaining: float
    cases: tuple[CaseExecution, ...]
    scientific_validation: str = "unvalidated"
    independent_review: str = "not_independently_reviewed"
