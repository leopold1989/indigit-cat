from dataclasses import dataclass
from pathlib import Path

from tools.mcp_lab.candidate import Candidate
from tools.mcp_lab.store import Store
from tools.mcp_lab.store_types import Lease


@dataclass(frozen=True, slots=True)
class WorkerLimits:
    process_timeout_s: float = 120.0
    cancel_grace_s: float = 5.0
    poll_s: float = 0.02


@dataclass(frozen=True, slots=True)
class WorkerRuntime:
    store: Store
    campaign_id: str
    candidate: Candidate
    lease: Lease
    limits: WorkerLimits = WorkerLimits()


@dataclass(frozen=True, slots=True)
class ProcessInvocation:
    argv: tuple[str, ...]
    folder: Path
    label: str
    attempt: str
    job_id: str


class Termination(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason
