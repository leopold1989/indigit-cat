import os
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

from .contracts import canonical
from .errors import LabError
from .files import seal
from .json_types import JsonObject
from .macos_process_group import live_group_members
from .macos_process_identity import process_identity
from .posix_process_limits import (
    check_filesystem_limits,
    initial_receipt,
    managed_limits,
    observe_memory_limit,
)
from .posix_process_group import (
    controlled_identities,
    observe,
    terminate_group,
    wait_empty,
)
from .posix_process_io import prepare_child_io, seal_spawn_intent
from .store_types import uid

def run_managed(
    argv: list[str],
    directory: Path,
    label: str,
    on_created: Callable[[JsonObject], None],
    on_tick: Callable[[], None],
    *,
    wall_s: float = 120,
    memory_bytes: int = 2147483648,
    log_bytes: int = 1048576,
    file_limit: int = 67108864,
    campaign_limit: int = 2147483648,
    campaign_root: Path | None = None,
    stdin_path: Path | None = None,
    stdin_sha256: str | None = None,
    on_bound: Callable[[JsonObject, int], None] | None = None,
    evidence_argv: list[str] | None = None,
    environment: dict[str, str] | None = None,
) -> JsonObject:
    nonce = uid()
    group_name = f"posix-process-group-{nonce}"
    recorded_argv = argv if evidence_argv is None else evidence_argv
    receipt: JsonObject = initial_receipt(
        recorded_argv,
        directory,
        nonce,
        group_name,
    )
    started = time.monotonic()
    process = None
    child_io = None
    identities = {}
    process_group = None
    failure = None
    peak_memory = 0
    created_outputs = [directory / f"{label}.{suffix}" for suffix in ("stdout", "stderr")]
    try:
        directory.mkdir(parents=True, exist_ok=True)
        seal_spawn_intent(directory, label, recorded_argv, nonce, group_name)
        child_io = prepare_child_io(directory, label, stdin_path, stdin_sha256)
        process = subprocess.Popen(
            argv,
            cwd=directory,
            stdin=child_io.stdin,
            stdout=child_io.stdout,
            stderr=child_io.stderr,
            start_new_session=True,
            shell=False,
            env=environment,
        )
        process_group = process.pid
        identity = process_identity(process_group)
        if identity is None:
            raise LabError(
                "process_exit_unconfirmed",
                "spawned root disappeared before identity capture",
            )
        identities[process_group] = (None, identity)
        receipt.update(identity)
        receipt["processGroupId"] = process_group
        receipt["assignedBeforeResume"] = True
        receipt["inheritedHandles"] = [
            "stdout",
            "stderr",
            child_io.inherited_label,
        ]
        receipt["limits"] = managed_limits(
            memory_bytes,
            log_bytes,
            file_limit,
            campaign_limit,
            wall_s,
        )
        on_created(receipt.copy())
        if on_bound is not None:
            on_bound(receipt.copy(), process.pid)
        while True:
            observe(process_group, identities)
            on_tick()
            peak_memory = observe_memory_limit(
                process_group,
                memory_bytes,
                peak_memory,
                receipt,
            )
            if time.monotonic() - started > wall_s:
                raise LabError(
                    "deadline_exceeded",
                    "managed process wall deadline exceeded",
                )
            root = campaign_root or directory
            try:
                check_filesystem_limits(
                    directory,
                    created_outputs,
                    log_bytes=log_bytes,
                    file_limit=file_limit,
                    campaign_root=root,
                    campaign_limit=campaign_limit,
                )
            except LabError as error:
                if any(
                    path.stat().st_size > log_bytes
                    for path in created_outputs
                ):
                    receipt["logTruncated"] = True
                    receipt["logPeakBytes"] = [
                        path.stat().st_size for path in created_outputs
                    ]
                raise error
            if process.poll() is not None:
                observe(process_group, identities)
                check_filesystem_limits(
                    directory,
                    created_outputs,
                    log_bytes=log_bytes,
                    file_limit=file_limit,
                    campaign_root=root,
                    campaign_limit=campaign_limit,
                    at_exit=True,
                )
                if not wait_empty(process_group):
                    raise LabError(
                        "process_exit_unconfirmed",
                        "descendant process group remains after CLI exit",
                    )
                break
            time.sleep(.02)
        receipt["nativeExitCode"] = process.returncode
    except OSError as error:
        receipt["nativeError"] = str(error)
        failure = LabError("dependency_missing", str(error))
        receipt["error"] = {
            "code": failure.code,
            "message": failure.message,
        }
    except LabError as error:
        failure = error
        receipt["error"] = {
            "code": error.code,
            "message": error.message,
        }
    finally:
        termination_signal_accepted = True
        if process_group is not None:
            termination_signal_accepted = terminate_group(process_group)
        if child_io is not None:
            child_io.close()
        if process is not None:
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                termination_signal_accepted = False
            if process.returncode is not None:
                receipt["nativeExitCode"] = process.returncode
        active_members = (
            live_group_members(process_group)
            if process_group is not None
            else ()
        )
        receipt["activeAfterCleanup"] = len(active_members)
        receipt["terminationSignalAccepted"] = termination_signal_accepted
        receipt["wallS"] = time.monotonic() - started
        receipt["rootExitConfirmed"] = (
            process is None or process.poll() is not None
        )
        receipt["controlledIdentities"] = controlled_identities(
            identities,
            process.pid if process is not None else None,
            process.returncode if process is not None else None,
        )
        receipt.setdefault("peakJobMemoryBytes", peak_memory)
        cleanup_confirmed = (
            receipt["activeAfterCleanup"] == 0
            and receipt["rootExitConfirmed"]
            and all(
                item["exitConfirmed"]
                for item in receipt["controlledIdentities"]
            )
        )
        if not cleanup_confirmed and failure is None:
            failure = LabError(
                "process_exit_unconfirmed",
                "owned process cleanup not confirmed",
            )
        if not cleanup_confirmed:
            receipt["error"] = {
                "code": "process_exit_unconfirmed",
                "message": "owned process cleanup not confirmed",
            }
        receipt["complete"] = (
            cleanup_confirmed
            and receipt.get("nativeExitCode") == 0
            and failure is None
        )
        for path in created_outputs:
            if path.exists() and path.stat().st_size > log_bytes:
                with path.open("r+b") as stream:
                    stream.truncate(log_bytes)
                    stream.flush()
                    os.fsync(stream.fileno())
        seal(
            directory / f"{label}.process.json",
            canonical(receipt),
        )
        if not cleanup_confirmed:
            raise LabError(
                "process_exit_unconfirmed",
                "owned process cleanup not confirmed",
            )
    if failure is not None:
        raise failure
    return receipt
