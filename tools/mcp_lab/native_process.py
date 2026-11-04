import ctypes
import os
import time
from collections.abc import Callable
from ctypes import wintypes
from pathlib import Path
from stat import S_ISDIR, S_ISLNK, S_ISREG

import pywintypes
import win32api
import win32con
import win32event
import win32file
import win32job
import win32process

from .contracts import canonical
from .errors import LabError
from .files import seal
from .json_types import JsonObject
from .process_identity import process_identity
from .store_types import uid
from .windows_security import security_attributes
from .windows_spawn import create_suspended
from .model_stdin import open_stdin


def wait_empty(job, seconds: float = 5) -> bool:
    deadline = time.monotonic() + seconds
    while win32job.QueryInformationJobObject(job, win32job.JobObjectBasicAccountingInformation)["ActiveProcesses"]:
        if time.monotonic() >= deadline:
            return False
        time.sleep(.02)
    return True


def _process_ids(job: int) -> tuple[int, ...]:
    """Read only initialized IDs; pywin32 312 can leave NULL tuple slots on exit."""
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                wintypes.DWORD, ctypes.c_void_p]
    kernel.QueryInformationJobObject.restype = wintypes.BOOL
    capacity = 64
    for _ in range(3):
        buffer = ctypes.create_string_buffer(8 + ctypes.sizeof(ctypes.c_size_t) * capacity)
        counts = (wintypes.DWORD * 2).from_buffer(buffer)
        if kernel.QueryInformationJobObject(job, win32job.JobObjectBasicProcessIdList,
                                           buffer, ctypes.sizeof(buffer), None):
            return tuple((ctypes.c_size_t * counts[1]).from_buffer(buffer, 8))
        error = ctypes.get_last_error()
        if error != 234:  # ERROR_MORE_DATA: resize the variable-length OS snapshot.
            raise ctypes.WinError(error)
        capacity = max(capacity * 2, counts[0])
    raise LabError('resource_exhausted', 'owned Job process list did not settle within three buffer sizes')


def observe(job, identities: dict) -> None:
    for pid in _process_ids(int(job)):
        if pid in identities:
            handle, identity = identities[pid]
            if identity['executable'] is None:
                identities[pid] = (handle, process_identity(pid, int(handle), allow_unknown_image=True))
            continue
        try:
            handle = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION | win32con.SYNCHRONIZE, False, pid)
        except win32api.error as error:
            if error.winerror == 87:
                continue
            raise
        try:
            if not win32job.IsProcessInJob(handle, job):
                raise LabError('identity_mismatch', 'observed process is outside the owned Job')
            identities[pid] = (handle, process_identity(pid, int(handle), allow_unknown_image=True))
        except (OSError, LabError, win32api.error):
            handle.Close()
            raise


def _scan_bytes(root: Path) -> int:
    total = 0
    pending = [os.fspath(root)]
    while pending:
        with os.scandir(pending.pop()) as entries:
            for entry in entries:
                st = os.stat(entry.path)
                if S_ISREG(st.st_mode):
                    total += st.st_size
                elif S_ISDIR(st.st_mode):
                    # Directory symlinks are skipped; inconsistent live types retry the scan.
                    link_mode = os.lstat(entry.path).st_mode
                    if S_ISDIR(link_mode):
                        pending.append(entry.path)
                    elif not S_ISLNK(link_mode):
                        raise FileNotFoundError('storage entry changed type during scan', entry.path)
    return total


def stored_bytes(root: Path) -> int:
    for _ in range(3):
        try:
            return _scan_bytes(root)
        except FileNotFoundError:
            continue
    raise LabError('resource_exhausted',
                   'storage accounting scan did not settle: path missing or entry changed during scan')


def run_managed(argv: list[str], directory: Path, label: str, on_created: Callable[[JsonObject], None],
                on_tick: Callable[[], None], *, wall_s: float = 120, memory_bytes: int = 2147483648,
                log_bytes: int = 1048576, file_limit: int = 67108864, campaign_limit: int = 2147483648,
                campaign_root: Path | None = None, stdin_path: Path | None = None,
                stdin_sha256: str | None = None,
                on_bound: Callable[[JsonObject, int], None] | None = None,
                evidence_argv: list[str] | None = None,
                environment: dict[str, str] | None = None) -> JsonObject:
    nonce = uid()
    job_name = "Local\\VehicleLabRun-" + nonce
    job = win32job.CreateJobObject(security_attributes(), job_name)
    handles = []
    created_outputs = []
    identities = {}
    process = thread = None
    recorded_argv = argv if evidence_argv is None else evidence_argv
    receipt = {"argv": recorded_argv, "cwd": str(directory), "processNonce": nonce, "jobObjectName": job_name,
               "createdSuspended": True, "assignedBeforeResume": False, "complete": False}
    started = time.monotonic()
    try:
        limits = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
        limits["BasicLimitInformation"]["LimitFlags"] = win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | win32job.JOB_OBJECT_LIMIT_JOB_MEMORY
        limits["JobMemoryLimit"] = memory_bytes
        win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, limits)
        observed_limits = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
        receipt['limits'] = {'jobMemoryBytes': observed_limits['JobMemoryLimit'],
                             'flags': observed_limits['BasicLimitInformation']['LimitFlags']}
        seal(directory / f"{label}.spawn-intent.json", canonical({"argv": recorded_argv, "jobObjectName": job_name, "processNonce": nonce,
             "killOnJobClose": True, "atomicAssignment": "PROC_THREAD_ATTRIBUTE_JOB_LIST", "createdSuspended": True}))
        inheritable = pywintypes.SECURITY_ATTRIBUTES()
        inheritable.bInheritHandle = True
        outputs = [directory / f"{label}.{suffix}" for suffix in ("stdout", "stderr")]
        for path in outputs:
            handle = win32file.CreateFile(str(path), win32con.GENERIC_WRITE,
                win32con.FILE_SHARE_READ | win32con.FILE_SHARE_WRITE, inheritable, win32con.CREATE_NEW, 0, None)
            handles.append(handle)
            created_outputs.append(path)
        stdin = (open_stdin(stdin_path, directory, stdin_sha256, inheritable) if stdin_path is not None else
                 win32file.CreateFile("NUL", win32con.GENERIC_READ, win32con.FILE_SHARE_READ | win32con.FILE_SHARE_WRITE,
                                      inheritable, win32con.OPEN_EXISTING, 0, None))
        handles.append(stdin)
        process, thread, pid = create_suspended(argv, str(directory), handles, job, environment=environment)
        receipt["inheritedHandles"] = ["stdout", "stderr", "file-stdin" if stdin_path is not None else "NUL-stdin"]
        if not win32job.IsProcessInJob(process, job):
            raise LabError("job_object_unavailable", "CreateProcess JOB_LIST assignment was not observed")
        receipt["atomicJobAssignment"] = True
        receipt.update(process_identity(pid, int(process)))
        receipt["assignedBeforeResume"] = True
        on_created(receipt.copy())
        if on_bound is not None:
            on_bound(receipt.copy(), int(process))
        observe(job, identities)
        on_tick()
        win32process.ResumeThread(thread)
        while True:
            observe(job, identities)
            on_tick()
            if time.monotonic() - started > wall_s:
                raise LabError("deadline_exceeded", "managed process wall deadline exceeded")
            log_sizes = [p.stat().st_size for p in outputs]
            if any(size > log_bytes for size in log_sizes):
                receipt["logTruncated"] = True
                receipt["logPeakBytes"] = log_sizes
                raise LabError("resource_exhausted", "managed stdout/stderr limit exceeded")
            if any(p.stat().st_size > file_limit for p in directory.glob("*.csv")):
                raise LabError("resource_exhausted", "scientific CSV exceeds limit; partial preserved")
            root = campaign_root or directory
            if stored_bytes(root) > campaign_limit:
                raise LabError("resource_exhausted", "campaign storage limit exceeded")
            if win32event.WaitForSingleObject(process, 100) == win32con.WAIT_OBJECT_0:
                if any(path.stat().st_size > log_bytes for path in outputs):
                    receipt["logTruncated"] = True
                    raise LabError("resource_exhausted", "managed stdout/stderr limit exceeded at exit")
                if any(p.stat().st_size > file_limit for p in directory.glob("*.csv")):
                    raise LabError("resource_exhausted", "scientific CSV exceeds limit at exit; partial preserved")
                if stored_bytes(root) > campaign_limit:
                    raise LabError("resource_exhausted", "campaign storage limit exceeded at exit")
                break
        receipt["nativeExitCode"] = win32process.GetExitCodeProcess(process)
        if not wait_empty(job):
            raise LabError("process_exit_unconfirmed", "descendant tree remains after CLI exit")
        return receipt
    except win32api.error as error:
        receipt["nativeError"] = str(error)
        raise LabError("job_object_unavailable", str(error)) from error
    except LabError as error:
        receipt["error"] = {"code": error.code, "message": error.message}
        raise
    finally:
        if process is not None and win32process.GetExitCodeProcess(process) == win32con.STILL_ACTIVE:
            win32process.TerminateProcess(process, 1)
        win32job.TerminateJobObject(job, 1)
        wait_empty(job)
        receipt["activeAfterCleanup"] = win32job.QueryInformationJobObject(job, win32job.JobObjectBasicAccountingInformation)["ActiveProcesses"]
        receipt["wallS"] = time.monotonic() - started
        receipt["rootExitConfirmed"] = process is None or win32event.WaitForSingleObject(process, 5000) == win32con.WAIT_OBJECT_0
        receipt["controlledIdentities"] = [identity | {"exitConfirmed": win32event.WaitForSingleObject(handle, 5000) == win32con.WAIT_OBJECT_0,
            "exitCode": win32process.GetExitCodeProcess(handle)} for handle, identity in identities.values()]
        receipt['peakJobMemoryBytes'] = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)['PeakJobMemoryUsed']
        cleanup_confirmed = (receipt['activeAfterCleanup'] == 0 and receipt['rootExitConfirmed']
                             and all(item['exitConfirmed'] for item in receipt['controlledIdentities']))
        if not cleanup_confirmed:
            receipt['error'] = {'code': 'process_exit_unconfirmed', 'message': 'owned process cleanup not confirmed'}
        receipt['complete'] = cleanup_confirmed and receipt.get('nativeExitCode') == 0 and 'error' not in receipt
        for handle, _ in identities.values():
            handle.Close()
        for handle in (thread, process, *handles, job):
            if handle is not None:
                if isinstance(handle, int):
                    win32api.CloseHandle(handle)
                else:
                    handle.Close()
        for path in created_outputs:
            if path.stat().st_size > log_bytes:
                with path.open("r+b") as stream:
                    stream.truncate(log_bytes)
                    stream.flush()
                    os.fsync(stream.fileno())
        seal(directory / f"{label}.process.json", canonical(receipt))
        if not cleanup_confirmed:
            raise LabError("process_exit_unconfirmed", "owned process cleanup not confirmed")
