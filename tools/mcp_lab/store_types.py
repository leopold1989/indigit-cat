from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4
import sqlite3

from .errors import LabError


def require_active_campaign(row: sqlite3.Row) -> None:
    if row['cancelRequested'] or row['status'] not in {'ready', 'running'}:
        raise LabError('paused', row['reason'] or row['status'])


def uid() -> str:
    return str(uuid4())


def utc() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


@dataclass(frozen=True, slots=True)
class Lease:
    resource: str
    owner_id: str
    run_id: str
    fence: int
    boot_id: str


@dataclass(frozen=True, slots=True)
class Submission:
    job_id: str
    state: str
    request_hash: str
    deduplicated: bool
