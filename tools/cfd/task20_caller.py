"""Original inherited caller binding; no environment flag or JSON creates it."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import hashlib
import os
from pathlib import Path
import queue
import sys
import threading
import time

from tools.cfd.contracts import ContractError, Record, closed, digest, encoded, locked_open, read_bytes, strict_json
from tools.cfd.task20_io import cancel_owned_io
from tools.cfd.task20_observer import _kernel, _ticks
from tools.cfd.task20_protocol import Deadline, Owner, check_observer_bind


class _BasicProcess(ctypes.Structure):
    _fields_ = [('reserved', ctypes.c_void_p), ('peb', ctypes.c_void_p),
                ('reserved2', ctypes.c_void_p * 2), ('pid', ctypes.c_size_t), ('parentPid', ctypes.c_size_t)]


class CallerLink:
    """A live original parent handle plus the exact inherited standard endpoints.

    Construction performs actual kernel checks. Its parsed bind frame and copied
    reports never suffice to construct a usable link on another invocation.
    """
    def __init__(self, value: Record, binding: Record, job_path: Path, started: float):
        self._api, self._handle = _kernel(), None
        self.owner = Owner(value['jobId'], value['runId'], value['generation'], binding['nonce'])
        proofs = [a for a in value['inputArtifacts'] if a['role'] == 'windows_writer_proof']
        if len(proofs) != 1:
            raise ContractError('RuntimeBlocked', '', 'Registered original Windows observer capability is absent')
        raw = read_bytes(job_path.parent, proofs[0]['path'])
        if len(raw) != proofs[0]['bytes'] or digest(raw) != proofs[0]['sha256']:
            raise ContractError('HashMismatch', '', 'Original Windows capability bytes changed')
        capability = strict_json(raw)
        if 'observer' not in capability:
            raise ContractError('RuntimeBlocked', '', 'Original pre-existing observer deployment is not admitted')
        self._profile = closed(capability['observer'], 'imagePath imageSha256 modules sourceManifestSha256')
        if 'windowsLimits' not in capability:
            raise ContractError('RuntimeBlocked', '', 'Actual owned Windows job envelope is absent')
        self._limits = closed(capability['windowsLimits'], 'memory_bytes cpuRate activeProcesses')
        self._budget = value['budget']
        self._profile_hash = proofs[0]['sha256']
        self._parent_pid = self._actual_parent()
        self._api.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        self._api.OpenProcess.restype = wintypes.HANDLE
        self._handle = self._api.OpenProcess(0x00100410, False, self._parent_pid)
        if not self._handle:
            raise ctypes.WinError(ctypes.get_last_error())
        self.deadline = Deadline(started + value['budget']['wall_s'], 0)
        self._read_threads: list[threading.Thread] = []
        self.control_frames = []
        try:
            self._birth = self._parent_identity()['creationTime_100ns']
            self._stdin = self._pipe(-10, 'GetNamedPipeClientProcessId')
            self._stdout = self._pipe(-11, 'GetNamedPipeServerProcessId')
            self.check()
            frame = self._read_bind()
            self.deadline = check_observer_bind(frame, self.owner, value['budget']['wall_s'], time.monotonic())
            if frame['hostStarted_s'] > started:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Observer start is later than the original child entry')
            self.started, self.request_id = frame['hostStarted_s'], frame['requestId']
            self.check_job(initial=True)
            self.check()
        except BaseException:
            self.close()
            raise

    def _actual_parent(self) -> int:
        native = ctypes.WinDLL('ntdll')
        native.NtQueryInformationProcess.argtypes = (wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p,
                                                    wintypes.ULONG, ctypes.POINTER(wintypes.ULONG))
        info, size = _BasicProcess(), wintypes.ULONG()
        if native.NtQueryInformationProcess(self._api.GetCurrentProcess(), 0, ctypes.byref(info),
                                          ctypes.sizeof(info), ctypes.byref(size)) != 0:
            raise ContractError('RuntimeBlocked', '', 'Original kernel parent identity unavailable')
        if info.pid != os.getpid() or info.parentPid <= 0:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original coordinator parent differs')
        return int(info.parentPid)

    def _pipe(self, identifier: int, function: str):
        self._api.GetStdHandle.argtypes = (wintypes.DWORD,)
        self._api.GetStdHandle.restype = wintypes.HANDLE
        self._api.GetFileType.argtypes = (wintypes.HANDLE,)
        handle = self._api.GetStdHandle(identifier & 0xFFFFFFFF)
        if self._api.GetFileType(handle) != 3:
            raise ContractError('RuntimeBlocked', '', 'Original observer requires inherited private pipe endpoints')
        query = getattr(self._api, function)
        query.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.ULONG))
        pid = wintypes.ULONG()
        if not query(handle, ctypes.byref(pid)) or pid.value != self._parent_pid:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private pipe peer is not the original parent process')
        return handle

    def _parent_identity(self) -> Record:
        if self._handle is None:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original parent handle was closed/lost')
        created, exited, kernel, user = (wintypes.FILETIME() for _ in range(4))
        if not self._api.GetProcessTimes(self._handle, ctypes.byref(created), ctypes.byref(exited),
                                        ctypes.byref(kernel), ctypes.byref(user)):
            raise ctypes.WinError(ctypes.get_last_error())
        size = wintypes.DWORD(32768)
        image = ctypes.create_unicode_buffer(size.value)
        if not self._api.QueryFullProcessImageNameW(self._handle, 0, image, ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
        return {'pid': self._api.GetProcessId(self._handle), 'creationTime_100ns': _ticks(created), 'imagePath': image.value}

    def check(self) -> Record:
        self.deadline.remaining(time.monotonic())
        identity = self._parent_identity()
        if (identity['pid'] != self._parent_pid or identity['creationTime_100ns'] != self._birth
                or self._api.WaitForSingleObject(self._handle, 0) != 258
                or Path(identity['imagePath']).resolve() != Path(self._profile['imagePath']).resolve()):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original readonly observer parent/birth/image changed')
        if self._file_hash(Path(identity['imagePath'])) != self._profile['imageSha256']:
            raise ContractError('RuntimeBlocked', '', 'Observer executable differs from admitted deployment')
        modules = self._profile['modules']
        if not isinstance(modules, list) or not modules:
            raise ContractError('RuntimeBlocked', '', 'Original observer loaded module closure missing')
        api = ctypes.WinDLL('psapi', use_last_error=True)
        api.EnumProcessModulesEx.argtypes = (wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                                             ctypes.POINTER(wintypes.DWORD), wintypes.DWORD)
        api.GetModuleFileNameExW.argtypes = (wintypes.HANDLE, wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD)
        handles = (wintypes.HMODULE * 256)()
        needed = wintypes.DWORD()
        if not api.EnumProcessModulesEx(self._handle, handles, ctypes.sizeof(handles), ctypes.byref(needed), 3) or needed.value > ctypes.sizeof(handles):
            raise ContractError('RuntimeBlocked', '', 'Actual observer loaded module inventory unavailable/over bound')
        expected = {}
        for module in modules:
            closed(module, 'path sha256')
            key = str(Path(module['path']).resolve()).casefold()
            if key in expected:
                raise ContractError('IdentityMismatch', '', 'Duplicate observer module path')
            expected[key] = module['sha256']
        observed = {}
        for handle in handles[:needed.value // ctypes.sizeof(wintypes.HMODULE)]:
            path = ctypes.create_unicode_buffer(32768)
            if not api.GetModuleFileNameExW(self._handle, handle, path, len(path)):
                raise ctypes.WinError(ctypes.get_last_error())
            source = Path(path.value)
            observed[str(source.resolve()).casefold()] = self._file_hash(source)
        if observed != expected or digest(encoded(modules)) != self._profile['sourceManifestSha256']:
            raise ContractError('RuntimeBlocked', '', 'Actual observer module bytes differ from admitted complete closure')
        self.deadline.remaining(time.monotonic())
        return identity

    def _file_hash(self, path: Path) -> str:
        hasher = hashlib.sha256()
        with locked_open(path) as stream:
            while chunk := stream.read(32768):
                self.deadline.remaining(time.monotonic())
                hasher.update(chunk)
        return hasher.hexdigest()

    def check_job(self, *, initial: bool = False) -> Record:
        """Read actual current Job limits; case-supplied booleans do not configure it."""
        class Basic(ctypes.Structure):
            _fields_ = [('processTime', ctypes.c_longlong), ('jobTime', ctypes.c_longlong),
                ('flags', wintypes.DWORD), ('minWorkingSet', ctypes.c_size_t), ('maxWorkingSet', ctypes.c_size_t),
                ('activeLimit', wintypes.DWORD), ('affinity', ctypes.c_size_t),
                ('priority', wintypes.DWORD), ('scheduling', wintypes.DWORD)]
        class Io(ctypes.Structure):
            _fields_ = [(name, ctypes.c_ulonglong) for name in ('r', 'w', 'o', 'rb', 'wb', 'ob')]
        class Extended(ctypes.Structure):
            _fields_ = [('basic', Basic), ('io', Io), ('processMemory', ctypes.c_size_t),
                ('jobMemory', ctypes.c_size_t), ('peakProcessMemory', ctypes.c_size_t), ('peakJobMemory', ctypes.c_size_t)]
        class Cpu(ctypes.Structure):
            _fields_ = [('flags', wintypes.DWORD), ('rate', wintypes.DWORD)]
        self._api.QueryInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                       wintypes.DWORD, ctypes.c_void_p)
        limits, cpu = Extended(), Cpu()
        if (not self._api.QueryInformationJobObject(None, 9, ctypes.byref(limits), ctypes.sizeof(limits), None)
                or not self._api.QueryInformationJobObject(None, 15, ctypes.byref(cpu), ctypes.sizeof(cpu), None)):
            raise ContractError('RuntimeBlocked', '', 'Original owned Windows Job limits unavailable')
        if (limits.basic.flags & 0x1800 or limits.basic.flags & 0x2208 != 0x2208
                or cpu.flags & 5 != 5 or cpu.flags & 0xA
                or not 0 < limits.jobMemory <= self._budget['memory_bytes']
                or not 0 < cpu.rate <= 10000 or not 0 < limits.basic.activeLimit <= 16
                or (limits.jobMemory, cpu.rate, limits.basic.activeLimit) !=
                (self._limits['memory_bytes'], self._limits['cpuRate'], self._limits['activeProcesses'])):
            raise ContractError('RuntimeBlocked', '', 'Actual Windows memory/CPU/cohort hard limits differ from admitted scope')
        # No foreign/pre-existing process may be hidden in the child's job at bind.
        raw = (ctypes.c_ubyte * (8 + 16 * ctypes.sizeof(ctypes.c_size_t)))()
        if not self._api.QueryInformationJobObject(None, 3, raw, ctypes.sizeof(raw), None):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original Windows job member readback failed')
        assigned = wintypes.DWORD.from_buffer(raw, 0).value
        listed = wintypes.DWORD.from_buffer(raw, 4).value
        members = [ctypes.c_size_t.from_buffer(raw, 8 + i * ctypes.sizeof(ctypes.c_size_t)).value for i in range(listed)] if listed <= 16 else []
        if assigned != listed or listed > 16 or os.getpid() not in members or initial and members != [os.getpid()]:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original Windows job has unknown/foreign actors')
        return {'memory_bytes': limits.jobMemory, 'cpuRate': cpu.rate, 'activeProcesses': members,
                'peakMemory_bytes': limits.peakJobMemory, 'scope': 'original Windows C/W job only'}

    def _read_bind(self) -> Record:
        result: queue.Queue[bytes | OSError] = queue.Queue(maxsize=1)
        def read() -> None:
            try:
                result.put_nowait(sys.stdin.buffer.readline(4097))
            except OSError as exc:
                result.put_nowait(exc)
        worker = threading.Thread(target=read, name='task20-observer-bind', daemon=False)
        self._read_threads.append(worker)
        worker.start()
        try:
            raw = result.get(timeout=self.deadline.remaining(time.monotonic()))
        except queue.Empty as exc:
            cancel_owned_io(worker)
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original observer binding missed original deadline') from exc
        finally:
            worker.join(timeout=max(0, self.deadline.end - time.monotonic()))
        if worker.is_alive():
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Observer bind reader did not join')
        if isinstance(raw, OSError):
            raise raw
        self.deadline.remaining(time.monotonic())
        if not raw.endswith(b'\n') or len(raw) > 4096:
            raise ContractError('RuntimeBlocked', '', 'Missing/oversized original observer frame')
        frame = strict_json(raw)
        self.deadline.remaining(time.monotonic())
        self.bind_raw = raw
        self.control_frames.append(raw)
        return frame

    def parent_observation(self, parent_run: str, manifest_hash: str) -> Record:
        """Ask the same admitted live O; never load an observer from disk JSON."""
        import uuid
        from tools.cfd.task20_io import bounded_write
        self.check()
        challenge = str(uuid.uuid4())
        request = {'event': 'parent_observation_request', **self.owner.frame(),
            'requestId': self.request_id, 'parentRunId': parent_run,
            'parentManifestSha256': manifest_hash, 'challenge': challenge}
        raw = encoded(request)
        self.control_frames.append(raw)
        bounded_write(sys.stdout.buffer, raw, self.deadline, register_thread=self._read_threads.append)
        original_bind = self.bind_raw
        try:
            reply = self._read_bind()
        finally:
            self.bind_raw = original_bind
        closed(reply, 'action jobId runId generation nonce requestId parentRunId parentManifestSha256 challenge available finalUsage coordinatorExit observerIdentity reason')
        self.owner.require(reply)
        if (reply['action'] != 'parent_observation' or any(
                type(reply[k]) is not type(request[k]) or reply[k] != request[k]
                for k in ('requestId', 'parentRunId', 'parentManifestSha256', 'challenge'))):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Live parent observation reply was replaced/replayed')
        if reply['available'] is not True:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original live parent closure unavailable: ' + reply['reason'])
        if encoded(reply['observerIdentity']) != encoded(self.check()):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Parent closure comes from another observer lifetime')
        self.deadline.remaining(time.monotonic())
        return reply

    def close(self) -> None:
        handle = getattr(self, '_handle', None)
        self._handle = None
        if handle is not None:
            if not self._api.CloseHandle(handle):
                raise ctypes.WinError(ctypes.get_last_error())
