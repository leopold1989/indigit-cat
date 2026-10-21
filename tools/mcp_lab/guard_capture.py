import threading
import time
from dataclasses import dataclass
from pathlib import Path

import pywintypes
import win32api
import win32con
import win32event
import win32file
import win32job
import win32pipe
import win32process

from .contracts import canonical
from .errors import LabError
from .files import seal
from .native_process import observe, wait_empty
from .process_identity import process_identity
from .store_types import uid
from .windows_security import security_attributes
from .windows_spawn import create_suspended


@dataclass(frozen=True, slots=True)
class CaptureSpec:
    argv: tuple[str, ...]
    directory: Path
    label: str
    timeout_s: float


@dataclass(frozen=True, slots=True)
class Captured:
    stdout: bytes
    stderr: bytes
    receipt: dict


def capture(spec: CaptureSpec) -> Captured:
    job_name = 'Local\\VehicleLabMetadata-' + uid()
    job = win32job.CreateJobObject(security_attributes(), job_name)
    process = thread = None
    handles, readers, writers, threads, identities = [], [], [], [], {}
    buffers = [bytearray(), bytearray()]
    overflow = threading.Event()
    receipt = {'argv': list(spec.argv), 'jobObjectName': job_name, 'complete': False, 'timedOut': False}
    try:
        limits = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
        limits['BasicLimitInformation']['LimitFlags'] = win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | win32job.JOB_OBJECT_LIMIT_JOB_MEMORY
        limits['JobMemoryLimit'] = 2147483648
        win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, limits)
        security = pywintypes.SECURITY_ATTRIBUTES()
        security.bInheritHandle = True
        for _ in range(2):
            reader, writer = win32pipe.CreatePipe(security, 0)
            readers.append(reader)
            writers.append(writer)
        stdin = win32file.CreateFile('NUL', win32con.GENERIC_READ, win32con.FILE_SHARE_READ | win32con.FILE_SHARE_WRITE,
                                    security, win32con.OPEN_EXISTING, 0, None)
        handles.append(stdin)
        process, thread, pid = create_suspended(list(spec.argv), str(spec.directory), [*writers, stdin], job)
        receipt.update(process_identity(pid, int(process)), atomicJobAssignment=True, createdSuspended=True)
        seal(spec.directory / (spec.label + '.identity.json'), canonical(receipt))
        for writer in writers:
            writer.Close()
        writers.clear()

        def drain(index):
            while True:
                try:
                    _, raw = win32file.ReadFile(readers[index], 4096)
                except pywintypes.error as error:
                    if error.winerror == 109:
                        return
                    overflow.set()
                    return
                remaining = 16384 - len(buffers[index])
                buffers[index].extend(raw[:remaining])
                if len(raw) > remaining:
                    overflow.set()

        threads = [threading.Thread(target=drain, args=(i,)) for i in range(2)]
        for worker in threads:
            worker.start()
        observe(job, identities)
        win32process.ResumeThread(thread)
        deadline = time.monotonic() + spec.timeout_s
        while win32event.WaitForSingleObject(process, 50) != win32con.WAIT_OBJECT_0:
            observe(job, identities)
            if overflow.is_set() or time.monotonic() >= deadline:
                receipt['timedOut'] = not overflow.is_set()
                receipt['outputExceeded'] = overflow.is_set()
                break
        receipt['nativeExitCode'] = win32process.GetExitCodeProcess(process)
    finally:
        win32job.TerminateJobObject(job, 1)
        wait_empty(job)
        for writer in writers:
            writer.Close()
        for worker in threads:
            worker.join(5)
        receipt['activeAfterCleanup'] = win32job.QueryInformationJobObject(job, win32job.JobObjectBasicAccountingInformation)['ActiveProcesses']
        receipt['threadsStopped'] = all(not worker.is_alive() for worker in threads)
        receipt['controlledIdentities'] = [identity | {'exitConfirmed': win32event.WaitForSingleObject(handle, 5000) == win32con.WAIT_OBJECT_0}
                                           for handle, identity in identities.values()]
        receipt['rootExitConfirmed'] = process is None or win32event.WaitForSingleObject(process, 5000) == win32con.WAIT_OBJECT_0
        receipt['complete'] = (receipt.get('nativeExitCode') == 0 and receipt['activeAfterCleanup'] == 0 and
                               receipt['threadsStopped'] and receipt['rootExitConfirmed'] and not overflow.is_set())
        for handle, _ in identities.values():
            handle.Close()
        for handle in [*readers, *handles, job]:
            handle.Close()
        for handle in (thread, process):
            if handle is not None:
                win32api.CloseHandle(handle)
        seal(spec.directory / (spec.label + '.capture.json'), canonical(receipt))
    if receipt['activeAfterCleanup'] or not receipt['threadsStopped'] or not receipt['rootExitConfirmed']:
        raise LabError('process_exit_unconfirmed', 'metadata capture tree cleanup unconfirmed')
    return Captured(bytes(buffers[0]), bytes(buffers[1]), receipt)
