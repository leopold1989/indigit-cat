"""Direct, owned single-process lifecycle for trusted local vehicle_cli (no child processes)."""

from dataclasses import dataclass
from datetime import UTC, datetime
import os
from pathlib import Path
from queue import Empty, Queue
import stat
import subprocess
import threading
import time
from typing import BinaryIO, Final

from .result_types import ExecutionStatus, ProcessReceipt

POLL_S: Final = 0.01
MAX_LOG_BYTES: Final = 1048576


@dataclass(frozen=True, slots=True)
class ProcessBudget:
    wall_s: float
    log_bytes: int
    csv_bytes: int
    disk_bytes: int


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def measured_bytes(root: Path, csv_limit: int) -> tuple[int, str]:
    """Measure only the owned tree; never follow links/reparse points."""
    total = 0
    for directory, dirs, files in os.walk(root, followlinks=False):
        for name in (*dirs, *files):
            path = Path(directory) / name
            try:
                info = path.lstat()
            except FileNotFoundError:
                continue
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                return total, "link/reparse point in owned output"
            if stat.S_ISREG(info.st_mode):
                total += info.st_size
                if path.suffix == ".csv" and info.st_size > csv_limit:
                    return total, "CSV byte limit exceeded"
    return total, ""


def _drain(pipe: BinaryIO, target: Path, limit: int, faults: Queue[tuple[ExecutionStatus, str]]) -> None:
    """Continue draining after the bounded prefix so a full pipe cannot hide process exit."""
    written = 0
    reported = False
    try:
        with pipe, target.open("xb") as stream:
            while data := os.read(pipe.fileno(), 4096):
                kept = data[:max(0, limit - written)]
                stream.write(kept)
                written += len(kept)
                if len(kept) != len(data) and not reported:
                    faults.put((ExecutionStatus.RESOURCE_LIMIT, "log byte limit exceeded; retained prefix only"))
                    reported = True
    except OSError as error:
        faults.put((ExecutionStatus.IO_ERROR, str(error)))


def _fault_or(faults: Queue[tuple[ExecutionStatus, str]], status: ExecutionStatus, reason: str) -> tuple[ExecutionStatus, str]:
    try:
        return faults.get_nowait()
    except Empty:
        return status, reason


def run_process(argv: tuple[str, ...], directory: Path, environment: tuple[tuple[str, str], ...],
                budget: ProcessBudget, owned_root: Path, *, cancel: threading.Event | None = None) -> ProcessReceipt:
    """Spawn argv without shell, stop on bounds/cancel, and wait on this exact Popen handle."""
    started, start = utc_now(), time.monotonic()
    status, reason = ExecutionStatus.COMPLETED, ""
    pid, exit_code, reaped = None, None, False
    faults: Queue[tuple[ExecutionStatus, str]] = Queue()
    try:
        with subprocess.Popen(argv, cwd=directory, env=dict(environment), stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, shell=False, close_fds=True) as child:
            pid = child.pid
            assert child.stdout is not None and child.stderr is not None
            readers = [threading.Thread(target=_drain, args=(pipe, directory / name, budget.log_bytes // 2, faults))
                       for pipe, name in ((child.stdout, "stdout.log"), (child.stderr, "stderr.log"))]
            try:
                for reader in readers:
                    reader.start()
                while True:
                    size, violation = measured_bytes(owned_root, budget.csv_bytes)
                    try:
                        status, reason = faults.get_nowait()
                    except Empty:
                        if violation or size > budget.disk_bytes:
                            status, reason = ExecutionStatus.RESOURCE_LIMIT, violation or "owned disk byte limit exceeded"
                        elif cancel is not None and cancel.is_set():
                            status, reason = ExecutionStatus.CANCELLED, "cancellation requested"
                        elif time.monotonic() - start >= budget.wall_s:
                            status, reason = ExecutionStatus.TIMEOUT, "invocation wall budget exhausted"
                    if status != ExecutionStatus.COMPLETED or child.poll() is not None:
                        break
                    time.sleep(POLL_S)
            except KeyboardInterrupt:
                status, reason = ExecutionStatus.CANCELLED, "keyboard interruption"
            except OSError as error:
                status, reason = ExecutionStatus.IO_ERROR, str(error)
            finally:
                if child.poll() is None:
                    child.kill()
                exit_code = child.wait()
                reaped = True
                for reader in readers:
                    if reader.ident is not None:
                        reader.join()
            status, reason = _fault_or(faults, status, reason)
            size, violation = measured_bytes(owned_root, budget.csv_bytes)
            if status == ExecutionStatus.COMPLETED and (violation or size > budget.disk_bytes):
                status, reason = ExecutionStatus.RESOURCE_LIMIT, violation or "owned disk byte limit exceeded"
            if status == ExecutionStatus.COMPLETED and exit_code != 0:
                status, reason = ExecutionStatus.FAILED, "native process exited nonzero"
    except OSError as error:
        status, reason = ExecutionStatus.IO_ERROR, str(error)
    return ProcessReceipt(argv, str(directory), environment, status, pid, started, utc_now(),
                          time.monotonic() - start, exit_code, reaped, reason)
