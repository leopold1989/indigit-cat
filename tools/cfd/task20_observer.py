"""Read-only original-child exit observations; no PID reopen or JSON capability."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import math
import os
import subprocess
import time
from pathlib import Path
import sys
import hashlib
import threading
from typing import Callable

from tools.cfd.contracts import ContractError, Record
from tools.cfd.task20_protocol import Deadline


def _kernel():
    if os.name != 'nt':
        raise ContractError('RuntimeBlocked', '', 'The registered caller requires Windows retained-handle observation')
    api = ctypes.WinDLL('kernel32', use_last_error=True)
    api.GetCurrentProcess.restype = wintypes.HANDLE
    api.DuplicateHandle.argtypes = (wintypes.HANDLE, wintypes.HANDLE, wintypes.HANDLE,
        ctypes.POINTER(wintypes.HANDLE), wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    api.GetProcessId.argtypes = (wintypes.HANDLE,)
    api.GetProcessId.restype = wintypes.DWORD
    api.GetProcessTimes.argtypes = (wintypes.HANDLE, *([ctypes.POINTER(wintypes.FILETIME)] * 4))
    api.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    api.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    api.CloseHandle.argtypes = (wintypes.HANDLE,)
    api.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD,
                                              wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
    return api


def _ticks(value: wintypes.FILETIME) -> int:
    return value.dwLowDateTime + (value.dwHighDateTime << 32)


class _Memory(ctypes.Structure):
    _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD),
        *[(name, ctypes.c_size_t) for name in ('PeakWorkingSetSize', 'WorkingSetSize',
          'QuotaPeakPagedPoolUsage', 'QuotaPagedPoolUsage', 'QuotaPeakNonPagedPoolUsage',
          'QuotaNonPagedPoolUsage', 'PagefileUsage', 'PeakPagefileUsage', 'PrivateUsage')]]


class _Io(ctypes.Structure):
    _fields_ = [(name, ctypes.c_ulonglong) for name in ('ReadOperationCount', 'WriteOperationCount',
        'OtherOperationCount', 'ReadTransferCount', 'WriteTransferCount', 'OtherTransferCount')]


class HeldChild:
    """Duplicate a directly launched Popen handle while the child is still live.

    This observer owns only read/query/synchronize rights. All payload/native
    descendant coverage is checked separately; a direct child wait is not it.
    """
    __slots__ = ('_api', '_handle', '_pid', '_birth', '_image', '_deadline', '_forced')

    def __init__(self, child: subprocess.Popen, deadline: Deadline):
        if not isinstance(child, subprocess.Popen) or child.poll() is not None:
            raise ContractError('RuntimeBlocked', '', 'Original live directly owned child required before observer binding')
        self._api = _kernel()
        handle = wintypes.HANDLE()
        current = self._api.GetCurrentProcess()
        # PROCESS_QUERY_INFORMATION | PROCESS_VM_READ | SYNCHRONIZE. Never inherit
        # writable/process-control rights or reopen the numeric PID later.
        if not self._api.DuplicateHandle(current, wintypes.HANDLE(int(child._handle)), current,
                                        ctypes.byref(handle), 0x00100410, False, 0):
            raise ctypes.WinError(ctypes.get_last_error())
        self._handle, self._pid, self._deadline, self._forced = handle, child.pid, deadline, False
        try:
            deadline.remaining(time.monotonic())
            facts = self._times()
            if facts['pid'] != child.pid or self._api.WaitForSingleObject(handle, 0) != 258:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Child handle changed or exited before original binding')
            self._birth = facts['creationTime_100ns']
            size = wintypes.DWORD(32768)
            image = ctypes.create_unicode_buffer(size.value)
            if not self._api.QueryFullProcessImageNameW(handle, 0, image, ctypes.byref(size)):
                raise ctypes.WinError(ctypes.get_last_error())
            self._image = image.value
        except BaseException:
            self.close()
            raise

    def _times(self) -> Record:
        if self._handle is None:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original process handle was lost/closed')
        created, exited, kernel, user = (wintypes.FILETIME() for _ in range(4))
        if not self._api.GetProcessTimes(self._handle, ctypes.byref(created), ctypes.byref(exited),
                                        ctypes.byref(kernel), ctypes.byref(user)):
            raise ctypes.WinError(ctypes.get_last_error())
        return {'pid': self._api.GetProcessId(self._handle), 'creationTime_100ns': _ticks(created),
                'exitTime_100ns': _ticks(exited), 'kernelTime_100ns': _ticks(kernel),
                'userTime_100ns': _ticks(user)}

    def identity(self) -> Record:
        facts = self._times()
        if facts['pid'] != self._pid or facts['creationTime_100ns'] != self._birth:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original process handle/birth differs')
        return {'pid': self._pid, 'creationTime_100ns': self._birth, 'imagePath': self._image}

    def mark_forced(self) -> None:
        """Transport abort permanently prohibits a successful final observation."""
        self._forced = True

    def wait(self, *, pulse: Callable[[], None] | None = None) -> HeldExit:
        self.identity()
        if self._forced:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Forced child cannot certify successful full closure')
        while True:
            if pulse is not None:
                pulse()
            remaining = self._deadline.remaining(time.monotonic())
            timeout = min(0xFFFFFFFE, max(0, int(remaining * 1000)))
            if pulse is not None:
                timeout = min(timeout, 50)
            result = self._api.WaitForSingleObject(self._handle, timeout)
            if result == 0:
                break
            if result != 258 or pulse is None:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original handle did not signal inside the original deadline')
        if pulse is not None:
            pulse()
        self._deadline.remaining(time.monotonic())
        return HeldExit(self)

    def _final(self) -> Record:
        self.identity()
        self._deadline.remaining(time.monotonic())
        if self._forced or self._api.WaitForSingleObject(self._handle, 0) != 0:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'No real original-handle final wait observation')
        code = wintypes.DWORD()
        if not self._api.GetExitCodeProcess(self._handle, ctypes.byref(code)):
            raise ctypes.WinError(ctypes.get_last_error())
        facts = self._times()
        if facts['exitTime_100ns'] <= facts['creationTime_100ns']:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Actual process exit time unavailable')
        memory, io = _Memory(), _Io()
        memory.cb = ctypes.sizeof(memory)
        self._api.K32GetProcessMemoryInfo.argtypes = (wintypes.HANDLE, ctypes.POINTER(_Memory), wintypes.DWORD)
        self._api.GetProcessIoCounters.argtypes = (wintypes.HANDLE, ctypes.POINTER(_Io))
        if (not self._api.K32GetProcessMemoryInfo(self._handle, ctypes.byref(memory), memory.cb)
                or not self._api.GetProcessIoCounters(self._handle, ctypes.byref(io))):
            raise ctypes.WinError(ctypes.get_last_error())
        facts.update(self.identity(), exitCodeUnsigned=code.value, signalled=True,
            cpu_s=(facts['kernelTime_100ns'] + facts['userTime_100ns']) / 10_000_000,
            peakMemory_bytes=memory.PeakWorkingSetSize, memoryMetric='Windows PeakWorkingSetSize',
            io={name: getattr(io, name) for name, _ in _Io._fields_}, observedAt_s=time.monotonic(),
            scope='original direct Windows child only; not native/descendant or observer totals')
        return facts

    def close(self) -> None:
        handle = getattr(self, '_handle', None)
        self._handle = None
        if handle is not None and not self._api.CloseHandle(handle):
            raise ctypes.WinError(ctypes.get_last_error())

    def __enter__(self) -> HeldChild:
        return self

    def __exit__(self, *_args) -> None:
        self.close()


class HeldExit:
    """Live read-only kernel observation. Constructing from JSON cannot satisfy it."""
    __slots__ = ('_child', '_facts')

    def __init__(self, child: HeldChild):
        if not isinstance(child, HeldChild):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Actual retained child handle required')
        self._facts = child._final()
        self._child = child

    def read(self) -> Record:
        from copy import deepcopy
        self._child._final()
        return deepcopy(self._facts)

    def read_original(self, query_deadline: Deadline) -> Record:
        """Readonly later action; never reopens/extends the old execution window."""
        from copy import deepcopy
        query_deadline.remaining(time.monotonic())
        self._child.identity()
        if (self._child._forced or self._child._api.WaitForSingleObject(self._child._handle, 0) != 0
                or self._facts['observedAt_s'] >= self._child._deadline.end):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original live exit observation was not established in its old window')
        return deepcopy(self._facts)


def require_exit(observation: HeldExit) -> Record:
    if not isinstance(observation, HeldExit):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'An exit dictionary is not a live kernel observation')
    return observation.read()


def current_identity() -> Record:
    """Current live coordinator identity; it deliberately contains no exit claim."""
    api = _kernel()
    handle = api.GetCurrentProcess()
    created, exited, kernel, user = (wintypes.FILETIME() for _ in range(4))
    if not api.GetProcessTimes(handle, ctypes.byref(created), ctypes.byref(exited), ctypes.byref(kernel), ctypes.byref(user)):
        raise ctypes.WinError(ctypes.get_last_error())
    if api.WaitForSingleObject(handle, 0) != 258:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Coordinator is not actually live')
    return {'pid': os.getpid(), 'creationTime_100ns': _ticks(created)}


def caller_usage() -> Record:
    api = _kernel()
    created, exited, kernel, user = (wintypes.FILETIME() for _ in range(4))
    memory = _Memory(); memory.cb = ctypes.sizeof(memory)
    api.K32GetProcessMemoryInfo.argtypes = (wintypes.HANDLE, ctypes.POINTER(_Memory), wintypes.DWORD)
    if (not api.GetProcessTimes(api.GetCurrentProcess(), ctypes.byref(created), ctypes.byref(exited), ctypes.byref(kernel), ctypes.byref(user))
            or not api.K32GetProcessMemoryInfo(api.GetCurrentProcess(), ctypes.byref(memory), memory.cb)):
        raise ctypes.WinError(ctypes.get_last_error())
    name = ctypes.create_unicode_buffer(32768)
    size = wintypes.DWORD(len(name))
    if not api.QueryFullProcessImageNameW(api.GetCurrentProcess(), 0, name, ctypes.byref(size)):
        raise ctypes.WinError(ctypes.get_last_error())
    return {'cpu_s': (_ticks(kernel) + _ticks(user)) / 10_000_000, 'imagePath': name.value,
        'peakMemory_bytes': memory.PeakWorkingSetSize, **current_identity(),
        'scope': 'actual whole pre-existing caller process interval/lifetime peak; conservative task inclusion'}


class ObserverContext:
    """Pre-existing Python service caller's original launch and read-only closure.

    Qt implements this same caller boundary in its existing Operation. This
    class is not a spawned verifier, authority factory, or cold-file reader.
    """
    def __init__(self, job_path: Path, action: str, *, parent=None):
        from tools.cfd.contracts import parse_document, read_bytes, digest, strict_json
        from tools.cfd.linux_job import runtime_binding
        self.caller_initial = caller_usage()
        self.started = time.monotonic()
        if action not in ('start', 'continue') or not job_path.is_absolute():
            raise ContractError('RuntimeBlocked', '', 'Original observed start/continue requires an absolute frozen job')
        self.raw = read_bytes(job_path.parent, job_path.name)
        self.value = parse_document(self.raw, job_path.parent)
        self.binding = runtime_binding(self.value, job_path.parent)
        if self.binding is None:
            raise ContractError('RuntimeBlocked', '', 'Observed runtime has no configured deployment')
        self.deadline = Deadline(self.started + self.value['budget']['wall_s'], 0)
        self._abort_lock = threading.Lock()
        self._abort_event = threading.Event()
        self._cleanup_deadline: Deadline | None = None
        self._control_writers: list[threading.Thread] = []
        self.source_root = Path(__file__).resolve().parents[2]
        self.sources = {str(p): digest(p.read_bytes()) for p in sorted((self.source_root / 'tools/cfd').glob('*.py'))}
        self.request_hash = digest(self.raw)
        self.argv = [sys.executable, '-I', '-S', '-B', str(self.source_root / 'tools/cfd/job.py'),
                     action, '--job', str(job_path)]
        windows = next(a for a in self.value['inputArtifacts'] if a['role'] == 'windows_writer_proof')
        capability = strict_json(read_bytes(job_path.parent, windows['path']))
        from tools.cfd.task20_observer_job import ObserverJob
        self.job = ObserverJob(capability['windowsLimits'])
        self.child = subprocess.Popen(self.argv, cwd=self.source_root, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, close_fds=True, creationflags=0x08000004)
        try:
            self.held = HeldChild(self.child, self.deadline)
            self.job.assign_resume(self.child)
        except BaseException:
            self.job.close()
            self.child.wait(timeout=max(0, self.deadline.end - time.monotonic()))
            raise
        self.candidate: Record | None = None
        self.exit_observation: HeldExit | None = None
        self.forced = False
        self._observed = False
        self._closed = False
        self.parent = parent
        self._completed = False
        self.final_usage = None
        self._buffers = {'stdout': bytearray(), 'stderr': bytearray()}
        self._capture_bytes = 0
        self._capture_lock = threading.Lock()
        self._capture_error: ContractError | OSError | None = None
        self._protocol_pending = b''
        self._final_frame: bytes | None = None
        self._readers = [threading.Thread(target=self._capture, args=(name,), daemon=False,
            name='task20-original-caller-' + name) for name in ('stdout', 'stderr')]
        for thread in self._readers:
            thread.start()

    def __reduce__(self):
        raise ContractError('RuntimeBlocked', '', 'Original caller observation cannot be serialized')

    def bind(self, request_id: int) -> None:
        from tools.cfd.contracts import encoded
        from tools.cfd.task20_io import bounded_write
        if type(request_id) is not int or request_id <= 0:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Positive integer caller request identity required')
        self.deadline.remaining(time.monotonic())
        self.request_id = request_id
        frame = {'action': 'observer_bind', 'jobId': self.value['jobId'], 'runId': self.value['runId'],
            'generation': self.value['generation'], 'nonce': self.binding['nonce'], 'requestId': request_id,
            'hostStarted_s': self.started, 'hostDeadline_s': self.deadline.end}
        bounded_write(self.child.stdin, encoded(frame), self.deadline, pulse=self._check_abort,
                      stop_deadline=self._stop_deadline, register_thread=self._register_control_writer)

    def observe(self) -> Record:
        """Bounded public candidate capture; no job-file or post-S3 helper write."""
        from tools.cfd.contracts import strict_json
        if self._observed or self._closed:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original caller observation replay/loss')
        self._observed = True
        while True:
            self._check_abort()
            try:
                remaining = self.deadline.remaining(time.monotonic())
            except ContractError as exc:
                self.forced = True
                self.held.mark_forced()
                self.child.kill()
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                                    'Original observed coordinator exceeded original deadline') from exc
            try:
                self.child.wait(timeout=min(.05, remaining))
                break
            except subprocess.TimeoutExpired:
                continue
        self._check_abort()
        self.deadline.remaining(time.monotonic())
        for thread in self._readers:
            while thread.is_alive():
                self._check_abort()
                thread.join(timeout=min(.05, self.deadline.remaining(time.monotonic())))
        self._check_abort()
        self.deadline.remaining(time.monotonic())
        if self._capture_error is not None:
            raise self._capture_error
        out = self._final_frame if self._final_frame is not None else bytes(self._buffers['stdout'])
        self.candidate = strict_json(out)
        self._check_abort()
        self.deadline.remaining(time.monotonic())
        self.exit_observation = self.held.wait(pulse=self._check_abort)
        result = checked_final_closure(self.candidate, self)
        self._check_abort()
        self.deadline.remaining(time.monotonic())
        self._completed, self.final_usage = True, result['finalUsage']
        return result

    def _capture(self, name: str) -> None:
        stream = self.child.stdout if name == 'stdout' else self.child.stderr
        limit = min(self.value['budget']['log_bytes'], 1048576 if name == 'stdout' else 65536)
        try:
            while raw := os.read(stream.fileno(), 32768):
                with self._capture_lock:
                    self._capture_bytes += len(raw)
                    if (self._capture_bytes > self.value['budget']['log_bytes']
                            or len(self._buffers[name]) + len(raw) > limit):
                        self._capture_error = ContractError('LogBudgetExceeded', '', 'Original caller capture exceeded frozen bounds')
                        self.forced = True
                        self.held.mark_forced()
                        self.child.kill()
                        return
                    self._buffers[name].extend(raw)
                if name == 'stdout':
                    self._protocol_pending += raw
                    while b'\n' in self._protocol_pending:
                        line, self._protocol_pending = self._protocol_pending.split(b'\n', 1)
                        from tools.cfd.contracts import strict_json
                        frame = strict_json(line)
                        if frame.get('event') == 'parent_observation_request':
                            self._parent_reply(frame)
                        elif self._final_frame is None:
                            self._final_frame = line + b'\n'
                        else:
                            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Multiple original terminal frames')
        except (OSError, ContractError) as exc:
            self._capture_error = exc

    def _parent_reply(self, frame: Record) -> None:
        from tools.cfd.contracts import closed, encoded
        from tools.cfd.task20_io import bounded_write
        from tools.cfd.task20_protocol import Owner
        closed(frame, 'event jobId runId generation nonce requestId parentRunId parentManifestSha256 challenge')
        Owner(self.value['jobId'], self.value['runId'], self.value['generation'], self.binding['nonce']).require(frame)
        if (type(self.request_id) is not int or type(frame['requestId']) is not int
                or frame['requestId'] != self.request_id):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Parent observation request belongs to another operation')
        old = self.parent
        available = isinstance(old, ObserverContext) and old._completed and not old._closed
        kernel, usage, reason = {}, {}, 'Original verified live parent is not retained'
        if available:
            available = (old.value['runId'] == frame['parentRunId'] and old.candidate['manifestSha256'] == frame['parentManifestSha256'])
        if available:
            kernel = old.exit_observation.read_original(self.deadline)
            usage = old.final_usage
            reason = 'Actual original retained parent handle and private verified accounting'
        current = caller_usage()
        response = {'action': 'parent_observation', **{k: frame[k] for k in
            ('jobId', 'runId', 'generation', 'nonce', 'requestId', 'parentRunId', 'parentManifestSha256', 'challenge')},
            'available': available, 'finalUsage': usage, 'coordinatorExit': kernel,
            'observerIdentity': {k: current[k] for k in ('pid', 'creationTime_100ns', 'imagePath')}, 'reason': reason}
        bounded_write(self.child.stdin, encoded(response), self.deadline, pulse=self._check_abort,
                      stop_deadline=self._stop_deadline, register_thread=self._register_control_writer)

    def check(self) -> Record:
        from tools.cfd.contracts import digest
        if self._closed or self.forced or self.child.args != self.argv or self.exit_observation is None:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original live caller/child observation is unavailable')
        self.deadline.remaining(time.monotonic())
        for name, expected in self.sources.items():
            if digest(Path(name).read_bytes()) != expected:
                raise ContractError('HashMismatch', '', 'Admitted fixed coordinator source changed before observation')
        return require_exit(self.exit_observation)

    def _check_abort(self) -> None:
        if self._abort_event.is_set():
            raise ContractError('OwnershipOrRecoveryUnknown', '',
                                'Original observer was aborted; native cleanup is unconfirmed')

    def _stop_deadline(self) -> Deadline | None:
        with self._abort_lock:
            return self._cleanup_deadline

    def _register_control_writer(self, thread: threading.Thread) -> None:
        with self._abort_lock:
            self._control_writers.append(thread)

    def request_abort(self, first_request_s: float | None = None) -> None:
        """Force only the owned Windows job; native cleanup remains unconfirmed."""
        now = time.monotonic()
        if first_request_s is None:
            first_request_s = now
        if (type(first_request_s) not in (int, float) or not math.isfinite(first_request_s)
                or not 0 <= first_request_s <= now):
            raise ContractError('InvalidType', '', 'Original monotonic abort request time required')
        cutoff = self.deadline.cancel(first_request_s, self.value['budget']['cancelGrace_s'])
        with self._abort_lock:
            if self._cleanup_deadline is None or cutoff.end < self._cleanup_deadline.end:
                self._cleanup_deadline = cutoff
            self.forced = True
            self.held.mark_forced()
            self._abort_event.set()
            self.job.terminate()

    def close(self) -> None:
        self._closed = True
        with self._abort_lock:
            if self._cleanup_deadline is None:
                self._cleanup_deadline = self.deadline.cancel(time.monotonic(), self.value['budget']['cancelGrace_s'])
        if self.child.poll() is None:
            self.request_abort()
        cutoff = self._stop_deadline()
        assert cutoff is not None
        end = cutoff.end
        try:
            self.child.wait(timeout=max(0, end - time.monotonic()))
        except subprocess.TimeoutExpired as exc:
            raise ContractError('OwnershipOrRecoveryUnknown', '',
                                'Original observer child did not exit; handles are retained') from exc
        for reader in self._readers:
            reader.join(timeout=max(0, end - time.monotonic()))
        if any(reader.is_alive() for reader in self._readers):
            raise ContractError('OwnershipOrRecoveryUnknown', '',
                                'Original observer capture did not join; handles are retained')
        with self._abort_lock:
            writers = tuple(self._control_writers)
        for writer in writers:
            if writer.ident is not None:
                writer.join(timeout=max(0, end - time.monotonic()))
        if any(writer.is_alive() for writer in writers):
            raise ContractError('OwnershipOrRecoveryUnknown', '',
                                'Original observer control writer did not join; handles are retained')
        self.held.close()
        self.job.close()


def checked_final_closure(candidate: Record, observer: ObserverContext) -> Record:
    """Only an original actual caller observation can derive public COMPLETE."""
    from tools.cfd.contracts import closed, digest, encoded, parse_document, read_bytes, strict_json
    from tools.cfd.task20_ledger import inspect_journal
    from tools.cfd.task20_protocol import Owner
    if not isinstance(observer, ObserverContext) or observer.candidate is None or candidate != observer.candidate:
        raise ContractError('RuntimeBlocked', '', 'Copied candidate/exit JSON is not the original readonly caller')
    actual = observer.check()
    closed(candidate, 'event jobId runId generation nonce requestSha256 manifestSha256 receiptSha256 ledgerSeq ledgerHash nativeUsageRef observerIdentityRef reason executionVerified')
    value, binding = observer.value, observer.binding
    owner = Owner(value['jobId'], value['runId'], value['generation'], binding['nonce'])
    owner.require(candidate)
    if (candidate['event'] != 'sealed_candidate' or candidate['executionVerified'] is not False
            or candidate['requestSha256'] != observer.request_hash or actual['exitCodeUnsigned'] != 0):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original coordinator candidate/exit differs')
    root = Path(binding['windowsRoot']) / value['runId']
    receipt_raw = read_bytes(root.parent, value['runId'] + '.seal.json')
    receipt = closed(strict_json(receipt_raw), 'runId generation completeness manifestPath manifestBytes manifestSha256 inputInventoryHash policySnapshotHash verified reason')
    raw = read_bytes(root / 'sealed', 'manifest.json')
    if (digest(raw) != candidate['manifestSha256'] or digest(receipt_raw) != candidate['receiptSha256']
            or receipt['manifestSha256'] != digest(raw) or type(receipt['manifestBytes']) is not int
            or receipt['manifestBytes'] != len(raw)
            or receipt['completeness'] != 'full' or receipt['verified'] is not False
            or type(receipt['generation']) is not int
            or (receipt['runId'], receipt['generation']) != (owner.run_id, owner.generation)):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Full immutable payload commitment missing or changed')
    manifest = parse_document(raw, root / 'sealed')
    if manifest['inputArtifacts'] != value['inputArtifacts']:
        raise ContractError('IdentityMismatch', '', 'Original inputs changed')
    artifacts = {a['id']: a for a in manifest['inputArtifacts'] + manifest['outputArtifacts']}
    native_art = artifacts.get(candidate['nativeUsageRef'])
    if native_art is None:
        raise ContractError('QualityOrResourceIncomplete', '', 'Actual final native usage original missing')
    native = strict_json(read_bytes(root / 'sealed', native_art['path']))
    from tools.cfd.task20_native_view import checked_final_metrics
    checked_final_metrics(native)
    ledger = inspect_journal(root, owner, observer.deadline,
        binding['windowsPartition_bytes'], binding['diagnosticReserve_bytes'])
    if (ledger['pending_bytes'] or ledger['cutoffs'].get(str(candidate['ledgerSeq'])) != candidate['ledgerHash']
            or ledger['paths'].get('control/candidate-output.raw', {}).get('sha256') != digest(encoded(candidate))):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Actual final same-writer tail differs or is pending')
    if value['parentRunId'] is None:
        parent = {'cumulativeCpu_s': 0, 'cumulativeOutput_bytes': 0}
    else:
        old = observer.parent
        if not isinstance(old, ObserverContext) or not old._completed or old._closed or old.value['runId'] != value['parentRunId']:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original live verified parent observation is not retained')
        parent = old.final_usage
        if parent is None or any(value['budget'][k] != parent[k] for k in ('cumulativeWall_s', 'cumulativeSolverCalls')):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Child resets actual parent history')
    windows = observer.job.final()
    current_caller = caller_usage()
    caller_cpu = current_caller['cpu_s'] - observer.caller_initial['cpu_s']
    if caller_cpu < 0:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original caller CPU epoch changed')
    usage = {'cumulativeWall_s': value['budget']['cumulativeWall_s'] + time.monotonic() - observer.started,
        'cumulativeSolverCalls': value['budget']['cumulativeSolverCalls'] + native['solverCalls'],
        'cumulativeCpu_s': parent['cumulativeCpu_s'] + native['cpu_s'] + windows['cpu_s'] + caller_cpu,
        'cumulativeOutput_bytes': parent['cumulativeOutput_bytes'] + native['positiveOutput_bytes'] + ledger['positiveGrowth_bytes']}
    if windows['peakMemory_bytes'] + native['peakMemory_bytes'] + current_caller['peakMemory_bytes'] > value['budget']['memory_bytes']:
        raise ContractError('QualityOrResourceIncomplete', '', 'Observed cross-platform memory exceeded original total request')
    if native['solverCalls'] > value['budget']['solverCalls']:
        raise ContractError('QualityOrResourceIncomplete', '', 'Actual solver calls exceed the original smaller allowance')
    observer.deadline.remaining(time.monotonic())
    # Final caller-specific CPU/buffer/output costs are mandatory, not guessed
    # from a bound or falsely filled with zero. The pre-existing service/Qt O
    # must attach its actual disjoint operation accounting at this boundary.
    return {'execution': 'complete', 'recording': 'sealed', 'contractExit': 0, 'executionVerified': True,
        'finalUsage': usage, 'kernelCoordinatorExit': actual, 'windowsCohort': windows,
        'callerActualScope': current_caller, 'scientificValidation': 'unvalidated', 'runtimeReady': False}
