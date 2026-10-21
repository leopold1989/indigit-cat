import time
from collections.abc import Callable
from typing import TYPE_CHECKING, TypeVar

import win32api
import win32con
import win32event
import win32job
import win32process

from .contracts import canonical
from .errors import LabError
from .files import seal
from .native_process import observe, wait_empty

if TYPE_CHECKING:
    from .native_rpc import NativeRpc

T = TypeVar('T')


def close(rpc: 'NativeRpc', primary: BaseException | None) -> None:
    faults = []
    deadline = time.monotonic() + 5
    closed = set()
    def attempt(label: str, operation: Callable[[], T]) -> T | None:
        try:
            return operation()
        except (LabError, OSError, win32api.error) as error:
            faults.append({'phase': label, 'type': type(error).__name__,
                'code': error.code if isinstance(error, LabError) else None,
                'winerror': getattr(error, 'winerror', None)})
            return None
    def close_handle(handle):
        key = ('native', handle) if isinstance(handle, int) else ('object', id(handle))
        if key in closed:
            return
        win32api.CloseHandle(handle) if isinstance(handle, int) else handle.Close()
        closed.add(key)
    def remaining_ms():
        return max(0, int((deadline - time.monotonic()) * 1000))
    try:
        if rpc.stdin is not None:
            attempt('close-stdin', lambda: close_handle(rpc.stdin))
        if rpc.process is not None:
            attempt('graceful-exit', lambda: win32event.WaitForSingleObject(rpc.process, min(1000, remaining_ms())))
        if rpc.job is not None:
            attempt('observe-owned-tree', lambda: observe(rpc.job, rpc.identities))
    finally:
        if rpc.job is not None:
            attempt('terminate-owned-job', lambda: win32job.TerminateJobObject(rpc.job, 1))
            attempt('wait-owned-job', lambda: wait_empty(rpc.job, max(0, deadline - time.monotonic())))
            accounting = attempt('query-owned-job', lambda: win32job.QueryInformationJobObject(
                rpc.job, win32job.JobObjectBasicAccountingInformation))
            rpc.receipt['activeAfterCleanup'] = accounting['ActiveProcesses'] if accounting is not None else None
        root_wait = (attempt('wait-root', lambda: win32event.WaitForSingleObject(rpc.process, remaining_ms()))
                     if rpc.process is not None else win32con.WAIT_OBJECT_0)
        rpc.receipt['rootExitConfirmed'] = root_wait == win32con.WAIT_OBJECT_0
        rpc.receipt['nativeExitCode'] = (attempt('root-exit-code', lambda: win32process.GetExitCodeProcess(rpc.process))
                                         if rpc.process is not None else None)
        for writer in rpc.writers:
            writer.join(max(0, deadline - time.monotonic()))
        rpc.receipt['writersJoined'] = all(not writer.is_alive() for writer in rpc.writers)
        children = []
        for handle, identity in rpc.identities.values():
            observed = attempt('wait-registered-identity', lambda: win32event.WaitForSingleObject(handle, remaining_ms()))
            children.append(identity | {'exitConfirmed': observed == win32con.WAIT_OBJECT_0})
        rpc.receipt['controlledIdentities'] = children
        all_handles = [handle for handle, _ in rpc.identities.values()]
        all_handles += [handle for handle in (rpc.thread, rpc.process, *rpc.handles, rpc.job) if handle is not None]
        for handle in all_handles:
            attempt('close-registered-handle', lambda: close_handle(handle))
        rpc.receipt['registeredHandleCount'] = len(all_handles)
        rpc.receipt['registeredHandlesClosed'] = len(closed)
    rpc.receipt.update(cleanupFaults=faults, cleanupInformationUnknown=bool(faults),
        primaryErrorType=type(primary).__name__ if primary is not None else None,
        primaryErrorCode=primary.code if isinstance(primary, LabError) else None)
    rpc.receipt['cleanupConfirmed'] = (not faults and rpc.receipt['rootExitConfirmed'] and rpc.receipt['writersJoined']
        and rpc.receipt.get('activeAfterCleanup', 0) == 0 and all(child['exitConfirmed'] for child in children)
        and rpc.receipt['registeredHandleCount'] == rpc.receipt['registeredHandlesClosed'])
    rpc.receipt['complete'] = rpc.receipt['cleanupConfirmed'] and primary is None and rpc.receipt['nativeExitCode'] == 0
    attempt('seal-stderr-observation', lambda: seal(rpc.directory / 'app-server.stderr-info.json', canonical(
        {'bytesObserved': len(rpc.errors), 'contentsRetained': False, 'reason': 'unstructured stderr is not a credential-safe RPC original'})))
    attempt('seal-rpc-original', lambda: seal(rpc.directory / 'rpc.json', canonical(rpc.records)))
    if faults:
        rpc.receipt.update(complete=False, cleanupInformationUnknown=True)
    attempt('seal-process-observation', lambda: seal(rpc.directory / 'app-server.process.json', canonical(rpc.receipt)))
    if faults and primary is None:
        raise LabError('process_exit_unconfirmed', 'native RPC information or evidence incomplete; owned cleanup attempted')
    if not rpc.receipt['cleanupConfirmed'] and primary is None:
        raise LabError('process_exit_unconfirmed', 'native RPC process, pipe writer, or Job exit unconfirmed')
    if primary is None and rpc.receipt['nativeExitCode'] != 0:
        raise LabError('host_incompatible', 'native RPC exited unsuccessfully; process receipt retained')
