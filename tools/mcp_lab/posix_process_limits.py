from pathlib import Path

from .errors import LabError
from .json_types import JsonObject
from .macos_process_group import process_group_resident_bytes
from .native_process_storage import stored_bytes


def check_filesystem_limits(
    directory: Path,
    outputs: list[Path],
    *,
    log_bytes: int,
    file_limit: int,
    campaign_root: Path,
    campaign_limit: int,
    at_exit: bool = False,
) -> None:
    suffix = " at exit" if at_exit else ""
    log_sizes = [path.stat().st_size for path in outputs]
    if any(size > log_bytes for size in log_sizes):
        raise LabError(
            "resource_exhausted",
            f"managed stdout/stderr limit exceeded{suffix}",
        )
    if any(
        path.stat().st_size > file_limit
        for path in directory.glob("*.csv")
    ):
        raise LabError(
            "resource_exhausted",
            f"scientific CSV exceeds limit{suffix}; partial preserved",
        )
    if stored_bytes(campaign_root) > campaign_limit:
        raise LabError(
            "resource_exhausted",
            f"campaign storage limit exceeded{suffix}",
        )


def observe_memory_limit(
    process_group: int,
    memory_bytes: int,
    peak_bytes: int,
    receipt: JsonObject,
) -> int:
    peak = max(peak_bytes, process_group_resident_bytes(process_group))
    receipt["peakJobMemoryBytes"] = peak
    if peak > memory_bytes:
        raise LabError(
            "resource_exhausted",
            "managed process group resident memory limit exceeded",
        )
    return peak


def managed_limits(
    memory_bytes: int,
    log_bytes: int,
    file_limit: int,
    campaign_limit: int,
    wall_s: float,
) -> JsonObject:
    return {
        "jobMemoryBytes": memory_bytes,
        "memoryEnforcement": "observed_resident",
        "logBytes": log_bytes,
        "fileLimitBytes": file_limit,
        "campaignLimitBytes": campaign_limit,
        "wallS": wall_s,
    }


def initial_receipt(
    argv: list[str],
    directory: Path,
    nonce: str,
    process_group_name: str,
) -> JsonObject:
    return {
        "argv": argv,
        "cwd": str(directory),
        "processNonce": nonce,
        "jobObjectName": process_group_name,
        "createdSuspended": False,
        "assignedBeforeResume": False,
        "atomicJobAssignment": True,
        "processGroupMode": "POSIX_START_NEW_SESSION",
        "complete": False,
    }
