"""Bounded CFD service preparation; no solver is authorized by a ready-looking log.

Public surface: python -m tools.cfd.job preflight|start|status|cancel|continue
--job ABSOLUTE_JSON. Current execution is blocked until the native Linux limit,
selected-version adapter, Windows exclusive-writer and durability proofs exist.
The append-only writer below is software logical-byte accounting, not FS quota.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack, closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import hashlib
import math
import os
from pathlib import Path
import re
import stat
import sys
import threading
import time
from typing import BinaryIO, Callable, Final, Iterator
import uuid

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.cfd.contracts import (ArtifactBytes, ContractError, Json, Record, QUALITY_LAYERS, closed,
                                 digest, encoded, locked_read, parse_document,
                                 read_artifact, read_bytes, safe_relative, strict_json)
from tools.cfd import linux_job
from tools.cfd.task20_protocol import DeadlineGuard, MAX_SAFE_INTEGER


STATES: Final = ('pending', 'preparing', 'meshing', 'checking', 'solving', 'postprocessing',
                 'sealing', 'completed', 'failed', 'cancelled', 'timed_out', 'unknown', 'blocked')
WORKING: Final = STATES[:7]
NORMAL: Final = tuple(zip(STATES[:7], STATES[1:8]))
EDGES: Final = frozenset(NORMAL + tuple((state, target) for state in WORKING
                                     for target in ('failed', 'cancelled', 'unknown'))
                        + tuple((state, 'timed_out') for state in WORKING[1:])
                        + (('pending', 'blocked'), ('preparing', 'blocked'))
                        + tuple(('unknown', target) for target in ('failed', 'cancelled', 'timed_out', 'completed'))
                        + tuple((state,state) for state in STATES[7:]))
MAXIMA: Final = {'wall_s': 7200, 'solverWall_s': 1800, 'solverCalls': 1, 'modelCalls': 0,
                'cpuWorkers': 6, 'memory_bytes': 34359738368, 'output_bytes': 53687091200,
                'log_bytes': 67108864, 'cancelGrace_s': 5}


@dataclass(slots=True)  # Exception traceback/context must remain mutable.
class ServiceFailure(Exception):
    code: int
    reason: str

    def __str__(self) -> str:
        return self.reason


def contract_exit_code(error: ContractError) -> int:
    return {'RuntimeBlocked': 3, 'Cancelled': 4, 'StorageFailure': 5, 'StageFailure': 6,
            'QualityOrResourceIncomplete': 7, 'OwnershipOrRecoveryUnknown': 8,
            'BlockBudgetExceeded': 124, 'SolverBudgetExceeded': 124, 'LogBudgetExceeded': 124}.get(error.code, 2)


def transition(current: str, target: str, *, reconcile: bool = False,
               full_seal: bool = False, cleanup: bool = False, resources: bool = False) -> str:
    if current == target and current in STATES[7:]:
        return current
    if (current, target) not in EDGES:
        raise ServiceFailure(8, f'Illegal lifecycle edge {current}->{target}')
    if current == 'unknown' and not reconcile:
        raise ServiceFailure(8, 'Unknown requires explicit reconciliation proof')
    if target in ('completed', 'cancelled', 'failed', 'timed_out') and not cleanup:
        raise ServiceFailure(8, 'Owned cleanup not proven')
    if target == 'completed' and not (full_seal and resources):
        raise ServiceFailure(8, 'Complete requires verified full seal and resource receipts')
    return target


def native_owner() -> Record:
    """Bind current coordinator to native PID birth and executable bytes."""
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.GetProcessTimes.argtypes = (wintypes.HANDLE,) + (ctypes.POINTER(wintypes.FILETIME),) * 4
        values = [wintypes.FILETIME() for _ in range(4)]
        if not kernel.GetProcessTimes(kernel.GetCurrentProcess(), *(ctypes.byref(v) for v in values)):
            raise ctypes.WinError(ctypes.get_last_error())
        birth = values[0].dwHighDateTime << 32 | values[0].dwLowDateTime
        seconds,fraction=divmod(birth-116444736000000000,10000000)
        created=datetime.fromtimestamp(seconds,timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')+f'.{fraction:07d}Z'
        kernel.QueryFullProcessImageNameW.argtypes=(wintypes.HANDLE,wintypes.DWORD,wintypes.LPWSTR,ctypes.POINTER(wintypes.DWORD))
        size=wintypes.DWORD(32768);image=ctypes.create_unicode_buffer(size.value)
        if not kernel.QueryFullProcessImageNameW(kernel.GetCurrentProcess(),0,image,ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
        actual_image=Path(image.value)
    else:
        identity = linux_job.process_identity(os.getpid())
        created = f'boot:{identity.boot_id}:ticks:{identity.start_ticks}'
        actual_image=Path('/proc/self/exe').resolve()
    return {'pid': os.getpid(), 'creationUtc': created, 'exeSha256': digest(actual_image.read_bytes())}


def _check_deadline(deadline: DeadlineGuard | None) -> None:
    if deadline is not None:
        deadline.remaining(time.monotonic())


def flush_file(stream, *, deadline: DeadlineGuard | None = None) -> None:
    _check_deadline(deadline)
    stream.flush()
    _check_deadline(deadline)
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        import msvcrt
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.FlushFileBuffers.argtypes = (wintypes.HANDLE,)
        kernel.FlushFileBuffers.restype = wintypes.BOOL
        if not kernel.FlushFileBuffers(msvcrt.get_osfhandle(stream.fileno())):
            raise ctypes.WinError(ctypes.get_last_error())
    else:
        os.fsync(stream.fileno())
    _check_deadline(deadline)


def rename_no_replace(source: Path, target: Path) -> None:
    """Same-volume no-replace publication. Directory durability is separate."""
    if source.parent.stat().st_dev != target.parent.stat().st_dev:
        raise ServiceFailure(5, 'Cross-filesystem publication refused')
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.MoveFileExW.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD)
        kernel.MoveFileExW.restype = wintypes.BOOL
        # WRITE_THROUGH; no REPLACE_EXISTING and no COPY_ALLOWED.
        if not kernel.MoveFileExW(str(source), str(target), 0x8):
            raise ctypes.WinError(ctypes.get_last_error())
    else:
        # Python rename replaces directories on Linux. No speculative fallback.
        raise ServiceFailure(3, 'Linux atomic no-replace directory publication not selected')


class LogicalWriter:
    """Append-only, thread-serialized writer with durable reservation before data.

    This primitive does not assert OS exclusion against foreign same-user writers.
    Such a boundary, native output caps and crash reconciliation are mandatory
    preflight prerequisites, so this primitive alone cannot enable solver launch.
    Failed/uncertain reservations remain charged; reopen never resets the budget.
    """

    def __init__(self, root: Path, limit: int, reserve: int, run_id: str, generation: int,
                 nonce: str, *, create: bool = True, service_handles: dict[str, BinaryIO] | None = None,
                 deadline: DeadlineGuard | None = None):
        _check_deadline(deadline)
        if type(limit) is not int or type(reserve) is not int or not 0 <= reserve < limit:
            raise ServiceFailure(2, 'Invalid finite logical byte partition/reserve')
        if type(generation) is not int or not 0 <= generation <= MAX_SAFE_INTEGER:
            raise ServiceFailure(2, 'Invalid bounded integer writer generation')
        self.root = root.absolute()
        self.limit = limit
        self.reserve = reserve
        self.run_id = run_id
        self.generation = generation
        self.nonce = nonce
        self.service_handles = service_handles or {}
        allowed_service = {'service-control/active.claim', 'service-control/' + run_id + '.seal.json',
                           'service-control/' + run_id + '.seal.tmp'}
        if set(self.service_handles) - allowed_service:
            raise ServiceFailure(2, 'Unregistered external service-control target')
        self.mutex = threading.Lock()
        self.log_accounting_lock = threading.Lock()
        self.log_accounting_state = None
        self.seq = 0
        self.last_hash = '0' * 64
        self.pending = 0
        self.committed = 0
        self.poisoned = False
        self.sealing_paths: frozenset[str] | None = None
        self.writes_closed = False
        self.paths: dict[str, tuple[int, str]] = {}
        self.hashers = {}
        self.file_ids: dict[str, tuple[int, int]] = {}
        self.directory_ids: dict[Path, tuple[int, int]] = {}
        if create:
            head = encoded({'seq': 0, 'previousRecordHash': self.last_hash, 'runId': run_id,
                            'generation': generation, 'writerNonce': nonce, 'limit_bytes': limit,
                            'diagnosticReserve_bytes': reserve, 'backend': 'software_logical_byte_ledger'})
            if len(head) + reserve > limit:
                raise ServiceFailure(5, 'Bootstrap exceeds partition; no data written')
            with self._open_file(self.root / 'journal.jsonl', create=True, bootstrap=True,
                                 deadline=deadline) as stream:
                if self._checked_write(stream, head, deadline=deadline) != len(head):
                    raise ServiceFailure(8, 'Incomplete bootstrap: unknown')
                if deadline is None:
                    flush_file(stream)
                else:
                    flush_file(stream, deadline=deadline)
            _check_deadline(deadline)
            self.committed = len(head)
            self.last_hash = digest(head)
        else:
            self._reopen(deadline=deadline)
            _check_deadline(deadline)

    @contextmanager
    def _open_file(self, path: Path, *, create: bool, bootstrap: bool = False,
                   deadline: DeadlineGuard | None = None) -> Iterator[BinaryIO]:
        """Open without truncation; pin Windows ancestors and the checked file.

        No delete/write sharing is granted while checking or using the handle.
        This protects this operation, not the whole run from same-user mutation.
        """
        _check_deadline(deadline)
        relative = path.relative_to(self.root).as_posix()
        if relative in self.service_handles:
            stream=self.service_handles[relative]
            info=os.fstat(stream.fileno())
            _check_deadline(deadline)
            identity=(info.st_dev,info.st_ino)
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1
                    or relative in self.file_ids and self.file_ids[relative]!=identity):
                raise ServiceFailure(8,'Held service-control file identity changed')
            self.file_ids[relative]=identity
            yield stream
            return
        with ExitStack() as stack:
            if os.name == 'nt':
                import ctypes
                from ctypes import wintypes
                import msvcrt
                kernel = ctypes.WinDLL('kernel32', use_last_error=True)
                open_handle = kernel.CreateFileW
                open_handle.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                        wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
                open_handle.restype = wintypes.HANDLE
                kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
                kernel.CloseHandle.restype = wintypes.BOOL
                def close_handle(handle: int) -> None:
                    if not kernel.CloseHandle(handle):
                        raise ctypes.WinError(ctypes.get_last_error())
                get_info = kernel.GetFileInformationByHandle
                get_info.argtypes = (wintypes.HANDLE, wintypes.LPVOID)
                get_info.restype = wintypes.BOOL
                # BY_HANDLE_FILE_INFORMATION: attributes, times, volume, size,
                # link count, and file index. Inspect the opened object itself.
                for parent in reversed(path.parents):
                    _check_deadline(deadline)
                    if bootstrap and parent == self.root:
                        parent.mkdir()
                        _check_deadline(deadline)
                    handle = open_handle(str(parent), 0, 1, None, 3, 0x02200000, None)
                    if handle == wintypes.HANDLE(-1).value:
                        error = ctypes.get_last_error()
                        _check_deadline(deadline)
                        if create and error in (2, 3) and parent.is_relative_to(self.root):
                            if parent in self.directory_ids:
                                raise ServiceFailure(8, 'Writer ancestor disappeared before write')
                            parent.mkdir()
                            _check_deadline(deadline)
                            handle = open_handle(str(parent), 0, 1, None, 3, 0x02200000, None)
                        if handle == wintypes.HANDLE(-1).value:
                            raise ctypes.WinError(ctypes.get_last_error())
                    stack.callback(close_handle, handle)
                    _check_deadline(deadline)
                    info = (wintypes.DWORD * 13)()
                    if not get_info(handle, info):
                        raise ctypes.WinError(ctypes.get_last_error())
                    _check_deadline(deadline)
                    identity = (info[7], info[11] << 32 | info[12])
                    if info[0] & 0x400 or not info[0] & 0x10:
                        raise ServiceFailure(8, 'Writer ancestor must be a non-reparse directory')
                    if parent in self.directory_ids and self.directory_ids[parent] != identity:
                        raise ServiceFailure(8, 'Writer ancestor identity replaced before write')
                    self.directory_ids[parent] = identity
                # CREATE_NEW or OPEN_EXISTING: neither follows final reparse
                # points nor truncates. Exclusive sharing also blocks replacement.
                _check_deadline(deadline)
                handle = open_handle(str(path), 0xC0000000, 0, None,
                                     1 if create else 3, 0x00200000, None)
                if handle == wintypes.HANDLE(-1).value:
                    raise ctypes.WinError(ctypes.get_last_error())
                try:
                    _check_deadline(deadline)
                    info = (wintypes.DWORD * 13)()
                    if not get_info(handle, info):
                        raise ctypes.WinError(ctypes.get_last_error())
                    _check_deadline(deadline)
                    if info[0] & (0x400 | 0x10) or info[10] != 1:
                        raise ServiceFailure(8, 'Writer requires a regular non-reparse single-link file before write')
                    fd = msvcrt.open_osfhandle(handle, os.O_RDWR | os.O_BINARY)
                except (OSError, ServiceFailure, ContractError):
                    close_handle(handle)
                    raise
            else:
                for parent in reversed(path.parents):
                    _check_deadline(deadline)
                    is_symlink = parent.is_symlink()
                    _check_deadline(deadline)
                    if is_symlink:
                        raise ServiceFailure(8, 'Writer symlink ancestor rejected')
                    if bootstrap and parent == self.root:
                        parent.mkdir()
                        _check_deadline(deadline)
                    if create and parent.is_relative_to(self.root):
                        exists = parent.exists()
                        _check_deadline(deadline)
                        if not exists:
                            parent.mkdir()
                            _check_deadline(deadline)
                flags = os.O_RDWR | os.O_NOFOLLOW
                _check_deadline(deadline)
                fd = os.open(path, flags | (os.O_CREAT | os.O_EXCL if create else 0), 0o600)
            try:
                _check_deadline(deadline)
                stream = os.fdopen(fd, 'r+b', buffering=0)
            except (OSError, ValueError, ContractError):
                os.close(fd)
                raise
            with stream:
                _check_deadline(deadline)
                info = os.fstat(stream.fileno())
                _check_deadline(deadline)
                identity = (info.st_dev, info.st_ino)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise ServiceFailure(8, 'Writer requires a regular single-link file before write')
                if relative in self.file_ids and self.file_ids[relative] != identity:
                    raise ServiceFailure(8, 'Writer file identity replaced before write')
                self.file_ids[relative] = identity
                yield stream

    @staticmethod
    def _checked_write(stream: BinaryIO, raw: bytes, *, deadline: DeadlineGuard | None = None) -> int:
        # CreateHardLink can add a link even with Windows sharing disabled.
        # Recheck the same handle at each write, with no buffered close-time write.
        _check_deadline(deadline)
        info = os.fstat(stream.fileno())
        _check_deadline(deadline)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or getattr(info, 'st_file_attributes', 0) & 0x400):
            raise ServiceFailure(8, f'Writer pre-write file check failed: links={info.st_nlink}, mode={info.st_mode:#o}')
        return stream.write(raw)

    def _reopen(self, *, deadline: DeadlineGuard | None = None) -> None:
        def check() -> None:
            _check_deadline(deadline)

        def journal_lines():
            with self._open_file(self.root/'journal.jsonl', create=False, deadline=deadline) as stream:
                while True:
                    check()
                    line = stream.readline(1048577)
                    check()
                    if not line:
                        break
                    if len(line)>1048576 or not line.endswith(b'\n'):
                        raise ServiceFailure(8,'Incomplete/oversized journal row; no optimistic recovery')
                    yield line
        with closing(journal_lines()) as rows:
            head=next(rows,None)
            if head is None:raise ServiceFailure(8,'Missing journal bootstrap')
            journal_bytes=len(head);last_seq=0
            header = strict_json(head)
            check()
            if (any(type(header[k]) is not int for k in ('seq', 'generation', 'limit_bytes', 'diagnosticReserve_bytes'))
                    or header['seq'] != 0
                    or (header['runId'], header['generation'], header['writerNonce'], header['limit_bytes'],
                        header['diagnosticReserve_bytes']) != (self.run_id, self.generation, self.nonce, self.limit, self.reserve)):
                raise ServiceFailure(8, 'Journal identity/budget changed')
            previous = digest(head)
            pending: dict[str, Record] = {}
            for seq, line in enumerate(rows, 1):
                journal_bytes+=len(line);last_seq=seq
                row = strict_json(line)
                check()
                if (type(row['seq']) is not int or type(row['generation']) is not int
                        or (row['seq'], row['previousRecordHash'], row['runId'], row['generation'], row['writerNonce']) != (
                            seq, previous, self.run_id, self.generation, self.nonce)):
                    raise ServiceFailure(8, 'Broken journal hash/sequence/identity')
                match row['outcome']:
                    case 'reserved':
                        if row['opId'] in pending:
                            raise ServiceFailure(8, 'Duplicate operation reservation')
                        pending[row['opId']] = row
                        if row['reason'] == 'diagnostic_reservation':
                            self.reserve = max(0, self.reserve - row['precharge_bytes'] - row['journalPrecharge_bytes'])
                    case 'committed':
                        reservation = pending.pop(row['opId'], None)
                        if reservation is None or row['logicalAfter_bytes'] > reservation['logicalBefore_bytes'] + reservation['precharge_bytes']:
                            raise ServiceFailure(8, 'Commit without sufficient reservation')
                        relative, identity = row['targetFileId'].rsplit('@', 1)
                        self.paths[relative] = (row['logicalAfter_bytes'],row['reason'])
                        device, inode = identity.split(':')
                        self.file_ids[relative] = (int(device), int(inode))
                    case _:
                        raise ServiceFailure(8, 'Unknown journal outcome')
                previous = digest(line)
        check()
        publications='control/publications.jsonl'
        if publications in self.paths:
            intents={}
            publication = read_artifact(self.root, publications, check=check,
                                        expected_identity=self.file_ids[publications])
            if (publication.bytes, publication.sha256) != self.paths[publications]:
                raise ServiceFailure(8, 'Publication history differs from committed bytes')
            if publication.structured is None:
                raise ContractError('InvalidType', '', 'Structured input exceeds bounded reader; opaque artifacts require streaming')
            for raw in publication.structured.splitlines():
                check()
                event=closed(strict_json(raw),'opId outcome source target')
                check()
                safe_relative(event['source']);safe_relative(event['target'])
                if event['outcome']=='intent':
                    if event['opId'] in intents:raise ServiceFailure(8,'Duplicate publication intent')
                    intents[event['opId']]=event
                elif event['outcome']=='committed':
                    original=intents.pop(event['opId'],None)
                    if original is None or any(original[k]!=event[k] for k in ('source','target')):
                        raise ServiceFailure(8,'Publication commit lacks exact intent')
                    self.relocate_paths(event['source'],event['target'])
                else:raise ServiceFailure(8,'Unknown publication outcome')
            check()
            if intents:raise ServiceFailure(8,'Unresolved publication; preserve charge and require explicit reconcile')
        for relative,(length,sha) in self.paths.items():
            check()
            if relative in self.service_handles:
                with self._open_file(self.root/relative,create=False,deadline=deadline) as stream:
                    stream.seek(0)
                    check()
                    count, hasher = 0, hashlib.sha256()
                    while True:
                        check()
                        chunk = stream.read(65536)
                        check()
                        if not chunk:
                            break
                        count += len(chunk)
                        if count > length:
                            raise ServiceFailure(8, 'Service-control bytes changed')
                        hasher.update(chunk)
                    if count != length or hasher.hexdigest() != sha:
                        raise ServiceFailure(8,'Service-control bytes changed')
                check()
                continue
            actual=read_artifact(self.root,relative,check=check,expected_identity=self.file_ids[relative])
            if actual.bytes!=length or actual.sha256!=sha:
                raise ServiceFailure(8,'Committed bytes changed')
        check()
        self.seq = last_seq
        self.last_hash = previous
        self.committed = journal_bytes + sum(v[0] for v in self.paths.values())
        self.pending = sum(row['precharge_bytes'] + row['journalPrecharge_bytes'] for row in pending.values())
        # Partial reservation is deliberately overcharged; only explicit proof can release it.
        self.poisoned = bool(pending)
        if self.committed + self.pending + self.reserve > self.limit:
            raise ServiceFailure(8, 'Reopened ledger exceeds partition')
        expected = set(self.paths) | {'journal.jsonl'}
        actual_paths = set()
        for path in self.root.rglob('*'):
            check()
            is_file = path.is_file()
            check()
            if is_file:
                actual_paths.add(path.relative_to(self.root).as_posix())
        check()
        if actual_paths - expected and not pending:
            raise ServiceFailure(8, 'Unmetered files found')

    def write(self, relative: str, raw: bytes, *, diagnostic: bool = False, append: bool = False,
              deadline: DeadlineGuard | None = None) -> None:
        def checked_write(stream: BinaryIO, data: bytes) -> int:
            if deadline is None:
                return self._checked_write(stream, data)
            return self._checked_write(stream, data, deadline=deadline)

        def checked_flush(stream: BinaryIO) -> None:
            if deadline is None:
                flush_file(stream)
            else:
                flush_file(stream, deadline=deadline)

        safe_relative(relative)
        if relative == 'journal.jsonl':
            raise ServiceFailure(2, 'Journal may only be appended by the writer')
        with self.mutex, ExitStack() as handles:
            _check_deadline(deadline)
            if self.writes_closed or self.sealing_paths is not None and relative not in self.sealing_paths:
                raise ServiceFailure(8, 'Payload/new writer route is closed after S3/final write closure')
            if self.poisoned:
                raise ServiceFailure(8, 'Unresolved reservation; explicit reconciliation required')
            if append:
                if relative not in self.paths:raise ServiceFailure(8,'Append target not owned by ledger')
                before_length=self.paths[relative][0]
                stream = handles.enter_context(self._open_file(self.root / relative, create=False, deadline=deadline))
                _check_deadline(deadline)
                info = os.fstat(stream.fileno())
                _check_deadline(deadline)
                if info.st_size != before_length:
                    raise ServiceFailure(8, 'Target prefix length changed before write')
                hasher=self.hashers.get(relative)
                if hasher is None:
                    hasher=hashlib.file_digest(stream,'sha256')
                    _check_deadline(deadline)
                    if hasher.hexdigest()!=self.paths[relative][1]:raise ServiceFailure(8,'Append prefix tampered')
            else:
                if relative in self.paths:raise ServiceFailure(5,'Create-new target already exists')
                exists = (self.root/relative).exists()
                _check_deadline(deadline)
                if exists:raise ServiceFailure(5,'Create-new target already exists')
                before_length=0;hasher=hashlib.sha256()
            after_hasher=hasher.copy();after_hasher.update(raw)
            after_length=before_length+len(raw)
            op = str(uuid.uuid4())
            before = {'seq': self.seq + 1, 'previousRecordHash': self.last_hash,
                      'runId': self.run_id, 'generation': self.generation, 'writerNonce': self.nonce,
                      'opId': op, 'kind': 'append' if append else 'create', 'rootId': 'windows-spool', 'targetFileId': relative + '@NEW',
                      'precharge_bytes': len(raw), 'journalPrecharge_bytes': 0, 'logicalBefore_bytes': before_length,
                      'logicalAfter_bytes': None, 'outcome': 'reserved', 'reason': 'diagnostic_reservation' if diagnostic else 'write-ahead reservation'}
            after = dict(before, seq=self.seq + 2, previousRecordHash='0' * 64,
                         targetFileId=relative + '@' + '0' * 61, logicalAfter_bytes=after_length,
                         outcome='committed', reason=after_hasher.hexdigest())
            journal_growth = 0
            while True:
                before['journalPrecharge_bytes'] = journal_growth
                after['journalPrecharge_bytes'] = journal_growth
                next_growth = len(encoded(before)) + len(encoded(after))
                if next_growth == journal_growth:
                    break
                journal_growth = next_growth
            charge = len(raw) + journal_growth
            reserve_after = max(0, self.reserve - charge) if diagnostic else self.reserve
            if self.committed + self.pending + charge + reserve_after > self.limit:
                raise ServiceFailure(5, 'Logical partition exhausted before target write')
            reservation = encoded(before)
            self.pending += charge
            self.reserve = reserve_after
            self.poisoned = True
            with self._open_file(self.root / 'journal.jsonl', create=False, deadline=deadline) as journal:
                _check_deadline(deadline)
                journal.seek(0, os.SEEK_END)
                _check_deadline(deadline)
                if checked_write(journal, reservation) != len(reservation):
                    raise ServiceFailure(8, 'Reservation short write')
                _check_deadline(deadline)
                checked_flush(journal)
                _check_deadline(deadline)
                self.seq += 1
                self.last_hash = digest(reservation)
                target = self.root.joinpath(*safe_relative(relative))
                if not append:
                    stream = handles.enter_context(self._open_file(target, create=True, deadline=deadline))
                _check_deadline(deadline)
                info = os.fstat(stream.fileno())
                _check_deadline(deadline)
                if info.st_size!=before_length:
                    raise ServiceFailure(8,'Target prefix length changed before write')
                stream.seek(before_length)
                _check_deadline(deadline)
                if checked_write(stream, raw) != len(raw):
                    raise ServiceFailure(5, 'Target short write; reservation retained')
                _check_deadline(deadline)
                stream.flush()
                _check_deadline(deadline)
                info = os.fstat(stream.fileno())
                _check_deadline(deadline)
                if info.st_size != after_length or info.st_nlink != 1:
                    raise ServiceFailure(8, 'Target length/identity mismatch')
                checked_flush(stream)
                _check_deadline(deadline)
                stream.seek(before_length)
                _check_deadline(deadline)
                actual = stream.read(len(raw))
                _check_deadline(deadline)
                if actual!=raw:
                    raise ServiceFailure(5,'Actual appended bytes differ from precharged data')
                after['targetFileId'] = relative + '@' + f'{info.st_dev:020d}:{info.st_ino:040d}'
                after['previousRecordHash'] = self.last_hash
                commit = encoded(after)
                if len(reservation) + len(commit) > journal_growth:
                    raise ServiceFailure(8, 'Journal growth exceeded precharge')
                _check_deadline(deadline)
                if checked_write(journal, commit) != len(commit):
                    raise ServiceFailure(8, 'Commit short write')
                _check_deadline(deadline)
                checked_flush(journal)
                _check_deadline(deadline)
            _check_deadline(deadline)
            handles.close()
            _check_deadline(deadline)
            self.seq += 1
            self.last_hash = digest(commit)
            self.committed += len(raw) + len(reservation) + len(commit)
            self.pending -= charge
            self.paths[relative] = (after_length,after_hasher.hexdigest())
            self.hashers[relative] = after_hasher
            self.poisoned = False

    def restrict_to_sealing(self, paths: set[str]) -> None:
        """Close payload routes; retain a finite derived same-writer seal inventory."""
        for path in paths:
            safe_relative(path)
        with self.mutex:
            if self.poisoned or self.sealing_paths is not None or self.writes_closed:
                raise ServiceFailure(8, 'Sealing routes cannot be reopened/replaced')
            # Sealing/control still consumes the original grant ledger. Keeping
            # that already-created fixed route is not a new log partition.
            accounting = {'control/log-grants.jsonl'} if 'control/log-grants.jsonl' in self.paths else set()
            self.sealing_paths = frozenset(paths | accounting)

    def close_writes(self) -> Record:
        with self.mutex:
            if self.poisoned or self.pending:
                raise ServiceFailure(8, 'Pending/uncertain journal cannot close successfully')
            result = self.usage()
            self.writes_closed = True
            return result

    def inspect_original(self, relative: str, *, check: Callable[[], float] | None = None,
                         deadline: DeadlineGuard | None = None) -> ArtifactBytes:
        """Hash a charged same-identity original in bounded chunks, including claims."""
        def control() -> None:
            _check_deadline(deadline)
            if check is not None:
                check()
            _check_deadline(deadline)

        @contextmanager
        def locked() -> Iterator[None]:
            control()
            if check is None and deadline is None:
                self.mutex.acquire()
            else:
                while not self.mutex.acquire(blocking=False):
                    control()
                    delay = .05 if deadline is None else min(.05, deadline.remaining(time.monotonic()))
                    time.sleep(delay)
                    control()
            try:
                _check_deadline(deadline)
                yield
            finally:
                self.mutex.release()

        path = self.root.joinpath(*safe_relative(relative))
        with ExitStack() as handles:
            with locked():
                if self.poisoned or relative not in self.paths or relative not in self.file_ids:
                    raise ServiceFailure(8, 'Unresolved or unmetered original cannot be collected')
                version, identity = self.paths[relative], self.file_ids[relative]
                stream = handles.enter_context(self._open_file(path, create=False, deadline=deadline))
                _check_deadline(deadline)
                before = os.fstat(stream.fileno())
                _check_deadline(deadline)
                if before.st_size != version[0]:
                    raise ServiceFailure(8, 'Collected original differs from the existing journal')
            count, hasher = 0, hashlib.sha256()
            while True:
                with locked():
                    if (self.poisoned or self.paths.get(relative) != version
                            or self.file_ids.get(relative) != identity):
                        raise ServiceFailure(8, 'Original journal changed during collection')
                    stream.seek(count)
                    _check_deadline(deadline)
                    chunk = stream.read(32768)
                    _check_deadline(deadline)
                    if chunk:
                        count += len(chunk)
                        if count > version[0]:
                            raise ServiceFailure(8, 'Collected original grew beyond the existing charge')
                        hasher.update(chunk)
                control()
                if not chunk:
                    break
            with locked():
                if (self.poisoned or self.paths.get(relative) != version
                        or self.file_ids.get(relative) != identity):
                    raise ServiceFailure(8, 'Original journal changed during collection')
                after = os.fstat(stream.fileno())
                _check_deadline(deadline)
                if ((count, hasher.hexdigest()) != version or
                        (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) !=
                        (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)):
                    raise ServiceFailure(8, 'Collected original differs from the existing journal')
                result = ArtifactBytes(count, hasher.hexdigest(), None)
            control()
        control()
        return result

    def usage(self) -> Record:
        actual_live = 0
        for relative,stream in self.service_handles.items():
            if relative in self.paths:
                info=os.fstat(stream.fileno())
                if (info.st_dev,info.st_ino)!=self.file_ids[relative] or info.st_nlink!=1:
                    raise ServiceFailure(8,'Held service-control identity lost')
                actual_live+=info.st_size
        for path in self.root.rglob('*'):
            info = path.lstat()
            if path.is_symlink() or getattr(info,'st_file_attributes',0) & 0x400 or (path.is_file() and info.st_nlink != 1):
                raise ServiceFailure(8,'Alias/reparse identity lost during usage readback')
            if path.is_file():
                actual_live += info.st_size
        return {'backend': 'software_logical_byte_ledger', 'claimsFsQuota': False,
                'logicalLive_bytes': actual_live, 'pendingReserved_bytes': self.pending,
                'unusedDiagnosticReserve_bytes': self.reserve, 'limit_bytes': self.limit,
                'ledgerSeq': self.seq, 'ledgerHash': self.last_hash, 'unknown': self.poisoned}

    def relocate_paths(self, source: str, target: str) -> None:
        """Same-inode publication changes names, never refunds or duplicates data."""
        safe_relative(source);safe_relative(target)
        for old in list(self.paths):
            if old==source or old.startswith(source+'/'):
                new=target+old[len(source):]
                if new in self.paths:raise ServiceFailure(8,'Publication target path already metered')
                self.paths[new]=self.paths.pop(old)
                self.file_ids[new]=self.file_ids.pop(old)
                if old in self.hashers:self.hashers[new]=self.hashers.pop(old)


class BlockBudget:
    """One finite block; durable event sink owns persistence and byte predebits."""
    def __init__(self, *, wall_s: int, solver_s: int, log_bytes: int, grace_s: int,
                 reserve_s: int, cumulative_wall_s: float, cumulative_slots: int,
                  record, clock=time.monotonic, started: float | None = None,
                  deadline: float | None = None):
        if (type(wall_s) is not int or not 0 < wall_s <= 7200
                or type(solver_s) is not int or not 0 < solver_s <= 1800
                or type(log_bytes) is not int or not 0 < log_bytes <= 67108864
                or type(grace_s) is not int or not 0 < grace_s <= 5
                or not grace_s <= reserve_s < wall_s
                or cumulative_wall_s < 0 or cumulative_slots < 0):
            raise ServiceFailure(2, 'Explicit finite block/history budgets required')
        now = clock()
        if started is None and deadline is None:
            started, deadline = now, now + wall_s
        if (type(started) not in (int, float) or type(deadline) not in (int, float)
                or not math.isfinite(started) or not math.isfinite(deadline)
                or not 0 <= started <= now or not started < deadline <= started + wall_s):
            raise ServiceFailure(2, 'Original finite block start/deadline required; no extension')
        self.clock, self.record = clock, record
        self.started, self.deadline = started, deadline
        self.solver_s, self.log_limit, self.reserve_s, self.grace_s = solver_s, log_bytes, reserve_s, grace_s
        self.solver_calls, self.log_bytes = 0, 0
        self.parent_wall, self.parent_slots = cumulative_wall_s, cumulative_slots

    def before_stage(self) -> float:
        remaining = self.deadline - self.reserve_s - self.clock()
        if remaining <= 0:
            raise ServiceFailure(124, 'Block includes cleanup/seal; no new stage allowed')
        return remaining

    def reserve_solver(self) -> float:
        remaining = self.before_stage()
        if self.solver_calls:
            raise ServiceFailure(124, 'Single solver slot already consumed, including failed launch')
        self.record({'event': 'solver_slot_reserved', 'solverCalls': 1,
                     'cumulativeSolverCalls': self.parent_slots + 1})
        self.solver_calls = 1
        return min(self.solver_s, remaining)

    def precharge_log(self, count: int) -> None:
        if type(count) is not int or count < 0:
            raise ServiceFailure(2, 'Encoded log byte count required')
        if self.log_bytes + count > self.log_limit:
            raise ServiceFailure(124, 'Aggregate stdout/stderr log budget exhausted')
        self.record({'event': 'log_precharge', 'bytes': count, 'log_bytes': self.log_bytes + count})
        self.log_bytes += count

    def history(self) -> Record:
        elapsed = self.clock() - self.started
        return {'wall_s': elapsed, 'cumulativeWall_s': self.parent_wall + elapsed,
                'solverCalls': self.solver_calls, 'cumulativeSolverCalls': self.parent_slots + self.solver_calls,
                'log_bytes': self.log_bytes, 'modelCalls': 0}


@contextmanager
def claim(root: Path, owner: Record, *, writer_factory: Callable[[BinaryIO], LogicalWriter] | None = None, retain_charged: bool = False, preserve_record: bool = False, release_check: Callable[[], float] | None = None, deadline: DeadlineGuard | None = None) -> Iterator[LogicalWriter | None]:
    """Atomic persistent ownership claim; a crash leaves a non-reclaimable claim."""
    path = root / 'active.claim'
    if preserve_record and retain_charged:
        raise ServiceFailure(2, 'Claim preservation and explicit release are distinct dispositions')
    _check_deadline(deadline)
    try:
        from tools.cfd.task20_writer import exclusive_claim
        stream = exclusive_claim(path)
    except FileExistsError as exc:
        raise ServiceFailure(8, 'Existing active claim; no automatic stale reclaim') from exc
    try:
        _check_deadline(deadline)
        raw = encoded(owner)
        writer=writer_factory(stream) if writer_factory is not None else None
        _check_deadline(deadline)
        if writer is not None:
            if deadline is None:
                writer.write('service-control/active.claim',raw)
            else:
                writer.write('service-control/active.claim',raw,deadline=deadline)
        else:
            if stream.write(raw) != len(raw):raise ServiceFailure(8, 'Incomplete active claim')
            if deadline is None:
                flush_file(stream)
            else:
                flush_file(stream,deadline=deadline)
        _check_deadline(deadline)
        yield writer
    except BaseException:
        # Preserve persistent claim on failure/crash; do not guess cleanup.
        raise
    else:
        _check_deadline(deadline)
        stream.seek(0)
        _check_deadline(deadline)
        existing = stream.read()
        _check_deadline(deadline)
        if existing!=raw:
            raise ServiceFailure(8, 'Claim changed; not releasing')
        info = os.fstat(stream.fileno())
        _check_deadline(deadline)
        if info.st_nlink!=1:
            raise ServiceFailure(8, 'Claim changed; not releasing')
        if preserve_record:
            if writer is None:
                raise ServiceFailure(8, 'Only the original charged writer can preserve its claim')
            if release_check is not None:
                release_check()
            if deadline is None:
                flush_file(stream)
            else:
                flush_file(stream,deadline=deadline)
            # Keep original bytes/name/inode and charge. No success unlink,
            # close-then-move, refund or automatic admission of another run.
        elif retain_charged:
            from tools.cfd.task20_writer import retain_claim
            if writer is None:raise ServiceFailure(8, 'A charged writer is required to retain the claim')
            retain_claim(writer, path, stream, check=release_check, deadline=deadline)
        else:
            stream.close()
            _check_deadline(deadline)
            path.unlink()
            try:
                _check_deadline(deadline)
            except ContractError as exc:
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                                    'Claim release crossed the original deadline; outcome requires reconciliation') from exc
    finally:
        if not stream.closed:stream.close()


def inspect_legacy(raw: bytes, root: Path) -> Record:
    value = strict_json(raw)
    expected = 'schemaVersion taskId generatedAt status scientificState case environment steps qualityGate'
    closed(value, expected)
    if type(value['schemaVersion']) is not int or value['schemaVersion'] != 1:
        raise ContractError('UnknownSchema', '/schemaVersion', 'Only schema1 inspection supported')
    stale: list[Json] = []
    if not isinstance(value['steps'], dict):
        raise ContractError('InvalidType', '/steps', 'Legacy steps must be object')
    for name, step in sorted(value['steps'].items()):
        if not isinstance(step, dict) or not isinstance(step.get('workLog'), str):
            raise ContractError('InvalidType', '/steps/' + name, 'Legacy workLog required')
        # Absolute historical workLog is never followed outside the package.
        try:
            safe_relative(step['workLog'])
            read_bytes(root, step['workLog'])
        except (ContractError, OSError):
            stale.append({'stage': name, 'workLog': step['workLog'], 'reason': 'stale/unsafe/unavailable; not followed'})
    return {'schema': 'legacy-inspection', 'rawBytes': len(raw), 'rawSha256': digest(raw),
            'executionReportedByLegacy': value['status'], 'recording': 'unknown', 'resources': None,
            'quality': {k: {'state': 'unknown', 'evidenceRefs': [], 'reason': 'missing in schema1'} for k in QUALITY_LAYERS},
            'staleWorkLogs': stale, 'readOnly': True, 'autoUpgrade': False}


def reject_case_code(raw: bytes, path: str) -> None:
    """Reject executable dictionary features before any stage can be considered.

    This rejection screen is not a complete OpenFOAM grammar. Unsupported safe
    grammar remains a preflight blocker; no downloaded dictionary is executed.
    """
    try:
        text = raw.decode('ascii')
    except UnicodeError as exc:
        raise ContractError('InvalidType', path, 'Only inspected ASCII dictionaries supported') from exc
    forbidden = (r'\bcodeStream\b', r'\bcoded\w*', r'\blibs\b', r'#', r'\$[({]', r'`',
                 r'\b(?:system|execute|command|file|fileName|writeFile)\b', r'\.\./', r'\\', r'\x00')
    if any(re.search(pattern, text, re.IGNORECASE) for pattern in forbidden):
        raise ContractError('UnsafePath', path, 'Executable/library/include/path directive rejected')
    if re.search(r'\bfunctions\s*\{', text):
        raise ContractError('InvalidType', path, 'Function objects require installed-version trusted generation; missing')


def preflight(value: Record, root: Path, *, configured: bool = False) -> Record:
    blobs: dict[str, bytes] = {}
    artifact_ids: set[str] = set()
    for group in ('inputArtifacts', 'outputArtifacts'):
        for i, a in enumerate(value[group]):
            if a['role'] in ('case_table', 'budget_policy', 'job_control', 'case_input',
                             'service_runtime_binding', 'environment_authorization', 'installed_adapter_evidence'):
                raw = read_bytes(root, a['path'])
                captured = ArtifactBytes(len(raw), digest(raw), raw)
                blobs[a['id']] = raw
            else:
                captured = read_artifact(root, a['path'])
            if captured.bytes != a['bytes'] or captured.sha256 != a['sha256']:
                raise ContractError('HashMismatch', f'/{group}/{i}', 'Actual artifact bytes/length/hash mismatch')
            artifact_ids.add(a['id'])
    tables = [a for a in value['inputArtifacts'] if a['role'] == 'case_table']
    policies = [a for a in value['outputArtifacts'] if a['role'] == 'budget_policy']
    controls = [a for a in value['outputArtifacts'] if a['role'] == 'job_control']
    if len(tables) != 1 or len(policies) != 1 or len(controls) != 1:
        raise ContractError('MissingField', '/inputArtifacts', 'One case_table, budget_policy and job_control required')
    table = strict_json(blobs[tables[0]['id']], object_required=False)
    if not isinstance(table, list) or len(table) != 1:
        raise ContractError('IdentityMismatch', '/caseTable', 'Exactly one frozen case row required')
    row = closed(table[0], 'caseId geometryId configId inputInventoryHash', '/caseTable/0')
    for field in ('geometryId','configId','inputInventoryHash'):
        if not isinstance(row[field],str) or not re.fullmatch('[0-9a-f]{64}',row[field]):
            raise ContractError('InvalidType','/caseTable/0/'+field,'Lowercase SHA256 required')
    if not isinstance(row['caseId'],str) or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}',row['caseId']):
        raise ContractError('InvalidType','/caseTable/0/caseId','Case identity required')
    input_hashes={a['sha256'] for a in value['inputArtifacts'] if a['role']!='case_table'}
    if row['geometryId'] not in input_hashes or row['configId'] not in input_hashes:
        raise ContractError('IdentityMismatch','/caseTable/0','Geometry/config bytes are not in frozen inputs')
    policy = closed(strict_json(blobs[policies[0]['id']]),
                    'policyId maxima requested parallel caseId caseTableRef caseTableSha256 inputInventoryHash storageEnforcement storageReservations', '/policy')
    control = closed(strict_json(blobs[controls[0]['id']]),
                     'jobId runId parentRunId generation studyId caseId lifecycleState owner policySnapshotHash policyRef limitsRef usageRef journalRef sealRef cleanupRef firstCause secondaryCauses completeness recovery', '/control')
    from tools.cfd.contracts import _shape, _refs
    shapes = json.loads((Path(__file__).parent / 'schemas/cfd-job-2.schema.json').read_text('utf-8'))['$defs']
    _shape(control, shapes['JobControl'], '/control')
    _shape(policy, shapes['BudgetPolicy'], '/policy')
    _refs(control, artifact_ids, '/control')
    if policy['storageReservations']:
        from tools.cfd.task20_accounting import verify_reservations
        proofs=[a for a in value['inputArtifacts'] if a['role']=='storage_reservation_proof']
        if len(proofs)!=1:raise ContractError('RuntimeBlocked','/policy/storageReservations','Registry-pinned storage reservation original missing')
        proof=closed(strict_json(read_bytes(root,proofs[0]['path'])),'roots')
        verify_reservations(policy['storageReservations'],policy['storageEnforcement']['rootPartitions'],proof['roots'])
    if configured:
        runtime=linux_job.runtime_binding(value,root)
        roots=policy['storageEnforcement']['rootPartitions']
        if len(roots)!=2 or {p['platform'] for p in roots}!={'Windows','Linux'}:
            raise ContractError('IdentityMismatch','/policy/storageEnforcement','Configured execution requires the two exact frozen root partitions')
        for part in roots:
            expected=runtime['windowsPartition_bytes'] if part['platform']=='Windows' else runtime['storage']['partition_bytes']
            method='trusted_bounded_writer' if part['platform']=='Windows' else 'verified_native_hard_limit'
            if part['limit_bytes']!=expected or part['method']!=method:
                raise ContractError('IdentityMismatch','/policy/storageEnforcement','Actual selected method/partition differs from frozen policy')
            if part['platform']=='Windows' and part['diagnosticReserve_bytes']!=runtime['diagnosticReserve_bytes']:
                raise ContractError('IdentityMismatch','/policy/storageEnforcement','Diagnostic reserve differs from frozen policy')
    requested = policy['requested']
    for request_key, budget_key in (('cpuWorkers','cpuWorkers'),('memory_bytes','memory_bytes'),('output_bytes','output_bytes'),('blockWall_s','wall_s'),('solverWall_s','solverWall_s'),('log_bytes','log_bytes'),('modelCalls','modelCalls')):
        if requested[request_key] != value['budget'][budget_key]:
            raise ContractError('IdentityMismatch', '/policy/requested/' + request_key, 'Request differs from frozen job budget')
    if requested['caseId'] != policy['caseId'] or requested['nRanks'] != policy['parallel']['nRanks'] or requested['threadsPerRank'] != policy['parallel']['threadsPerRank']:
        raise ContractError('IdentityMismatch', '/policy/requested', 'Case/parallel request binding mismatch')
    for key in ('jobId', 'runId', 'parentRunId', 'generation', 'studyId'):
        if control[key] != value[key]:
            raise ContractError('IdentityMismatch', '/control/' + key, 'Stale/cross-run control')
    if (policy['policyId'] != value['budget']['policyId'] or policy['caseTableRef'] != tables[0]['id']
            or policy['caseTableSha256'] != tables[0]['sha256'] or control['policyRef'] != policies[0]['id']
            or control['policySnapshotHash'] != policies[0]['sha256'] or control['caseId'] != row['caseId']
            or policy['caseId'] != row['caseId'] or policy['inputInventoryHash'] != row['inputInventoryHash']):
        raise ContractError('IdentityMismatch', '/policy', 'Policy/case/control binding mismatch')
    inputs = [a for a in value['inputArtifacts'] if a['role'] == 'case_input']
    inventory = [{'path': a['path'], 'bytes': a['bytes'], 'sha256': a['sha256']} for a in sorted(inputs, key=lambda a: a['path'])]
    if digest(encoded(inventory)) != row['inputInventoryHash']:
        raise ContractError('HashMismatch', '/caseTable/0/inputInventoryHash', 'Actual frozen input inventory mismatch')
    for a in inputs:
        if configured and a['path'].endswith('/system/controlDict'):continue
        reject_case_code(blobs[a['id']], '/inputArtifacts/' + a['id'])
    parallel = closed(policy['parallel'], 'nRanks threadsPerRank', '/policy/parallel')
    ranks = parallel['nRanks']
    if type(ranks) is not int or not 1 <= ranks <= 6 or parallel['threadsPerRank'] != 1:
        raise ContractError('InvalidType', '/policy/parallel', 'Explicit 1..6 ranks, one thread each required')
    if ranks > value['budget']['cpuWorkers']:
        raise ContractError('InvalidType', '/policy/parallel/nRanks', 'Ranks exceed requested worker capacity')
    enforcement = closed(policy['storageEnforcement'], 'budgetMetric rootPartitions logicalBoundRequiredForAllocatedBackend', '/policy/storageEnforcement')
    if enforcement['budgetMetric'] != 'logical_file_bytes' or enforcement['logicalBoundRequiredForAllocatedBackend'] is not True:
        raise ContractError('InvalidType', '/policy/storageEnforcement', 'Logical-byte bound contract required')
    partitions = enforcement['rootPartitions']
    if not isinstance(partitions, list) or not partitions:
        raise ContractError('InvalidType', '/policy/storageEnforcement/rootPartitions', 'Explicit finite root partitions required')
    total = 0
    ids = set()
    for i, part in enumerate(partitions):
        closed(part, 'rootId platform method limit_bytes diagnosticReserve_bytes', f'/policy/storageEnforcement/rootPartitions/{i}')
        if (part['rootId'] in ids or type(part['limit_bytes']) is not int or part['limit_bytes'] <= 0
                or type(part['diagnosticReserve_bytes']) is not int or not 0 <= part['diagnosticReserve_bytes'] <= part['limit_bytes']):
            raise ContractError('InvalidType', '/policy/storageEnforcement/rootPartitions', 'Invalid partition/reserve')
        ids.add(part['rootId']); total += part['limit_bytes']
    if total > value['budget']['output_bytes']:
        raise ContractError('InvalidType', '/policy/storageEnforcement/rootPartitions', 'Partition sum exceeds request')
    for key in ('wall_s', 'solverWall_s', 'memory_bytes', 'output_bytes', 'log_bytes', 'cancelGrace_s'):
        if value['budget'][key] <= 0:
            raise ContractError('InvalidType', '/budget/' + key, 'No silent resource default; positive request required')
    blockers = ['Linux per-job cpu/memory enforcement and owned cleanup proof missing',
                'Linux native output hard limit and logical-bound proof missing',
                'Windows external-writer exclusion and alias-free root proof missing',
                'Windows directory/parent durable publication capability unverified',
                'Installed OpenCFD v2606-rc2 argument/mesh/raw-output adapter not verified',
                'Trusted one-run forces/wallShearStress case generation not verified',
                'Case-specific capacity estimate and fixed global ownership root not configured']
    if ranks > 1:
        blockers.append('Explicit MPI paths/hashes/version/local argv compatibility proof missing; no serial fallback')
    return {'status': 'blocked', 'contractExit': 3, 'contractValid': True, 'solverLaunches': 0,
            'ranksRequested': ranks, 'threadsPerRank': 1, 'blockers': blockers,
            'moduleFile': str(Path(__file__).resolve()), 'caseId': row['caseId'],
            'inputInventoryHash': row['inputInventoryHash'], 'policySnapshotHash': policies[0]['sha256'],
            'quality': 'PROPOSED_UNFROZEN; not map eligible; scientific unvalidated',
            'environmentActionPreparation': linux_job.prepare_actions(value, Path(__file__).resolve().parents[2])}


def verify_external_seal(manifest_path: Path, receipt_path: Path) -> Record:
    """Verify exact published bytes without upgrading a partial/unknown execution.

    This read-only verifier deliberately has no publication side effects. A full
    engineering completion additionally needs the native resource/cleanup
    evidence checker, which is an unresolved configured-backend integration.
    """
    with locked_read(receipt_path) as raw_receipt:
        receipt = closed(strict_json(raw_receipt),
                         'runId generation completeness manifestPath manifestBytes manifestSha256 inputInventoryHash policySnapshotHash verified reason')
    if receipt['manifestPath'] != manifest_path.name:
        raise ServiceFailure(8, 'External receipt targets a different manifest')
    with locked_read(manifest_path) as raw_manifest:
        if (type(receipt['manifestBytes']) is not int or len(raw_manifest) != receipt['manifestBytes']
                or digest(raw_manifest) != receipt['manifestSha256']):
            raise ServiceFailure(8, 'Manifest exact-byte seal hash mismatch')
        value = parse_document(raw_manifest, manifest_path.parent)
    from tools.cfd.task20_transactions import verify_inventory
    inventory = [{k: a[k] for k in ('path', 'bytes', 'sha256')}
                 for a in value['inputArtifacts'] + value['outputArtifacts']]
    inventory.append({'path': manifest_path.name, 'bytes': len(raw_manifest), 'sha256': digest(raw_manifest)})
    if receipt_path.parent == manifest_path.parent:
        inventory.append({'path': receipt_path.name, 'bytes': len(raw_receipt), 'sha256': digest(raw_receipt)})
    verify_inventory(manifest_path.parent, inventory)
    if (value['schema'] != 'cfd-job-2' or type(receipt['generation']) is not int
            or (receipt['runId'],receipt['generation']) != (value['runId'],value['generation'])):
        raise ServiceFailure(8, 'External receipt run/generation mismatch')
    controls = [a for a in value['outputArtifacts'] if a['role']=='job_control']
    if len(controls)!=1:
        raise ServiceFailure(8, 'Seal lacks a unique precommit control')
    control = strict_json(read_bytes(manifest_path.parent,controls[0]['path']))
    if control['lifecycleState']!='sealing' or control['sealRef'] is not None:
        raise ServiceFailure(8, 'Precommit control was changed or forms a seal hash cycle')
    if receipt['policySnapshotHash']!=control['policySnapshotHash'] or receipt['completeness']!=control['completeness']:
        raise ServiceFailure(8, 'Receipt/control completeness or policy hash mismatch')
    if receipt['completeness']!='full':
        if value['execution']=='complete':
            raise ServiceFailure(8, 'Partial seal cannot imply complete execution')
        return {'bytesVerified':True,'executionVerified':False,'completeness':'partial',
                'contractExit':7,'reason':'Exact artifacts retained; partial is not full engineering completion'}
    return {'bytesVerified':True,'executionVerified':False,'completeness':'full',
            'contractExit':8,'reason':'Native owned resource/cleanup proof checker not configured; do not trust a Boolean seal marker'}


def execute(action: str, job_path: Path) -> tuple[int, Record]:
    block_started=time.monotonic()
    if not job_path.is_absolute():
        raise ContractError('UnsafePath', '/job', 'Absolute JSON path required')
    with locked_read(job_path) as raw:
        header = strict_json(raw)
    if 'schemaVersion' in header:
        report = inspect_legacy(raw, job_path.parent)
        if action not in ('status', 'preflight'):
            raise ServiceFailure(2, 'Schema1 is read-only; start/cancel/continue cannot upgrade it')
        return (0 if action == 'status' else 3), report
    value = parse_document(raw, job_path.parent)
    if value['schema'] != 'cfd-job-2':
        raise ContractError('UnknownSchema', '/schema', 'Job interface requires cfd-job-2')
    binding=linux_job.runtime_binding(value,job_path.parent)
    if binding is not None:
        preflight(value,job_path.parent,configured=True)
        return configured_action(action,value,binding,job_path,block_started=block_started)
    facts = preflight(value, job_path.parent)
    match action:
        case 'preflight' | 'start':
            # No writes/worker/solver until ALL actual capability prerequisites pass.
            return 3, dict(facts, action=action)
        case 'status':
            state = value['execution']
            # A mutable supplied manifest is not the external verified seal receipt.
            return (8 if state in ('complete', 'running', 'unknown') else 0), {
                'action': action, 'execution': 'unknown' if state in ('complete', 'running', 'unknown') else state,
                'reportedExecution': state, 'recording': 'unknown' if state == 'complete' else value['recording'],
                'reason': 'No verified external receipt/active owner; no automatic reconciliation',
                'jobId': value['jobId'], 'runId': value['runId'], 'solverLaunches': 0,
                'moduleFile': str(Path(__file__).resolve())}
        case 'cancel':
            # No live run was ever created by this service candidate. A supplied
            # pending manifest is not proof of exclusive authority to mutate it.
            return 8, {'action': action, 'execution': 'unknown', 'jobId': value['jobId'],
                       'runId': value['runId'], 'generation': value['generation'],
                       'reason': 'No matching persistent owned-run nonce/cleanup proof; no signal sent', 'signalsSent': 0}
        case 'continue':
            return 3, {'action': action, 'status': 'blocked', 'parentRunId': value['runId'],
                       'reason': 'Explicit continuation requires original owned cleanup/journal proof and fresh preflight',
                       'newRunCreated': False, 'cumulativeWall_s': value['budget']['cumulativeWall_s'],
                       'cumulativeSolverCalls': value['budget']['cumulativeSolverCalls'], 'blockers': facts['blockers']}
        case _:
            raise ServiceFailure(2, 'Unknown public action')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('preflight', 'start', 'status', 'cancel', 'continue'))
    parser.add_argument('--job', required=True, type=Path)
    args = parser.parse_args()
    try:
        code, report = execute(args.action, args.job)
    except ContractError as exc:
        code, report = contract_exit_code(exc), exc.diagnostic()
    except ServiceFailure as exc:
        code, report = exc.code, {'code': exc.code, 'reason': exc.reason}
    except OSError as exc:
        code, report = 5, {'code': 'StorageFailure', 'reason': str(exc), 'nativeError': exc.errno}
    raw = encoded(report)
    if os.write(sys.stdout.fileno(), raw) != len(raw):
        return 5
    return code


# Configured Windows bridge. The fixed manager route is explicit configuration;
# default preflight never chooses it or applies setup. Native filesystems must
# already have been provisioned by the separately reviewed maintainer proposal.
def _linux_path(path:Path)->str:
    absolute=str(path.absolute()).replace('\\','/')
    if not absolute.startswith('C:/'):
        raise ContractError('UnsafePath','/runtime','This registered bridge supports only the current C: checkout/package')
    return '/mnt/c/'+absolute[3:]


def _bridge_argv(binding:Record,job_path:Path,action:str,*,seal_inspection:bool=False)->list[str]:
    bridge=Path(os.environ['SystemRoot'])/'System32/wsl.exe'
    if digest(bridge.read_bytes())!=binding['bridgeSha256']:
        raise ContractError('HashMismatch','/runtime/bridgeSha256','WSL binary identity changed')
    if binding['linuxJobPath']!=_linux_path(job_path):
        raise ContractError('IdentityMismatch','/runtime/linuxJobPath','Windows/Linux job path binding differs')
    helper=binding['linuxSourceRoot']+'/tools/cfd/linux_job.py'
    prefix=[str(bridge),'-d','Ubuntu-24.04']
    if seal_inspection and action != 'inspect':
        raise ContractError('RuntimeBlocked', '', 'Private seal route only uses the existing inspect action')
    if action=='execute' or seal_inspection:
        nonce=uuid.UUID(binding['runId']).hex
        role='cfdinspect' if seal_inspection else 'cfdmgr'
        prefix += ['-u','root','--cd','/','--exec','/usr/bin/systemd-run','--system','--no-ask-password','--quiet',
                    '--unit='+role+nonce+'.service','--slice=cfdr2'+nonce+'.slice',
                   '--property=Type=exec','--property=User=0','--property=MemorySwapMax=0',
                   '--property=NoNewPrivileges=yes','--property=ProtectSystem=strict',
                   '--property=ReadWritePaths=/var/lib/vehicle-cfd-owned/'+binding['runId'],
                   '--property=RuntimeMaxSec='+str(binding['_remaining_s'])+'s',
                   '--property=KillMode=control-group','--expand-environment=no','--wait','--pipe','--']
    else:prefix += ['--cd','/','--exec']
    argv=prefix+['/usr/bin/env','-i','PATH=/usr/bin:/bin','LC_ALL=C','OMP_NUM_THREADS=1','PYTHONDONTWRITEBYTECODE=1',
                    '/usr/bin/python3.12','-I','-S','-B',helper,'manager' if action=='execute' else action,'--job',binding['linuxJobPath']]
    return argv+(['--private-seal'] if seal_inspection else [])


def validate_runtime_authorization(value:Record,binding:Record,job_path:Path,*,native_authority:Record|None=None)->None:
    approval=next(a for a in value['inputArtifacts'] if a['id']==binding['approvalRef'])
    if approval['role']!='environment_authorization':
        raise ContractError('InvalidType','/runtime/approvalRef','Environment authorization artifact required')
    authority=closed(strict_json(read_bytes(job_path.parent,approval['path'])),
                     'decision scope jobId runId generation helperSha256 runtimeBindingSha256')
    if (authority['decision']!='approved' or authority['scope']!='task7_explicit_manager_and_preconfigured_storage'
            or any(authority[k]!=binding[k] for k in ('jobId','runId','generation','helperSha256'))
            or authority['runtimeBindingSha256']!=next(a['sha256'] for a in value['inputArtifacts'] if a['role']=='service_runtime_binding')):
        raise ContractError('IdentityMismatch','/runtime/approvalRef','Approval scope/helper/run does not match')
    if native_authority is not None:
        raise ContractError('RuntimeBlocked', '/runtime/authority',
                            'Host authority objects/JSON are not accepted; native check belongs to the original live owned transaction')

def inspect_runtime(value:Record,binding:Record,job_path:Path,*,deadline:float|None=None)->Record:
    import subprocess
    # Setup authority is an actual referenced Artifact, scoped to this exact
    # job/helper. It is configuration supplied by the authorized maintainer;
    # neither an LLM response nor a fixture flag creates authorization.
    validate_runtime_authorization(value,binding,job_path)
    policy_art=next(a for a in value['outputArtifacts'] if a['role']=='budget_policy')
    policy=strict_json(read_bytes(job_path.parent,policy_art['path']))
    if policy['parallel']['nRanks']!=1:return {'status':'blocked','contractExit':3,'reason':'Explicit MPI adapter unavailable; no serial fallback','solverLaunches':0}
    argv=_bridge_argv(binding,job_path,'inspect')
    if deadline is None:deadline=time.monotonic()+min(30,value['budget']['wall_s'])
    if deadline<=time.monotonic():return {'status':'blocked','contractExit':124,'solverLaunches':0,'reason':'Original inspection/action deadline exhausted'}
    p=subprocess.Popen(argv,cwd=Path(__file__).resolve().parents[2],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:out,err=p.communicate(timeout=max(0,deadline-time.monotonic()))
    except subprocess.TimeoutExpired:
        p.terminate()
        try:out,err=p.communicate(timeout=max(0,deadline-time.monotonic()))
        except subprocess.TimeoutExpired:
            p.kill();p.poll();out,err=b'',b''
        return {'status':'unknown','contractExit':8,'reason':'Read-only bridge timed out; native inspection cleanup not inferred','bridgePid':p.pid,'bridgeExit':p.returncode}
    if len(out)>1048576 or len(err)>1048576:
        return {'status':'blocked','contractExit':3,'reason':'Inspection output exceeded registered parser bound'}
    if p.returncode!=0:
        return {'status':'blocked','contractExit':3,'reason':'Configured native prerequisite query failed',
                'bridgePid':p.pid,'bridgeExit':p.returncode,'stdoutSha256':digest(out),'stderrSha256':digest(err),
                'nativeDiagnostic':out.decode('utf-8','backslashreplace'),'bridgeDiagnostic':err.decode('utf-8','backslashreplace')}
    facts=strict_json(out)
    if 'authority' not in facts:
        raise ContractError('RuntimeBlocked','/runtime/authority','Direct native protected-registry proof missing')
    # This record is data transported by the fixed inspection child. It cannot
    # be passed as the protected-reader capability required by a full receipt.
    from tools.cfd.task20_authority import match_entry
    proof=closed(facts['authority'],'configId registrySha256 entryIndex jobId runId generation bindingSha256 approvalSha256 evidence')
    entry={k:proof[k] for k in ('configId','jobId','runId','generation','bindingSha256','approvalSha256','evidence')}
    binding_art=next(a for a in value['inputArtifacts'] if a['role']=='service_runtime_binding')
    approval_art=next(a for a in value['inputArtifacts'] if a['id']==binding['approvalRef'])
    match_entry(encoded({'entries':[entry]}),value,(binding_art,approval_art))
    return {'status':'prepared_for_explicit_manager','contractExit':0,'nativeFacts':facts,
            'argv':argv,'bridgePid':p.pid,'bridgeExit':p.returncode,'stdoutSha256':digest(out),'stderrSha256':digest(err),
            'solverLaunches':0,'reason':'Configured prerequisite facts; native helper still rechecks actual enforced limits before every launch'}


def configured_action(action:str,value:Record,binding:Record,job_path:Path,*,block_started:float)->tuple[int,Record]:
    import base64
    import queue
    import subprocess
    from multiprocessing.connection import Listener,Client
    from multiprocessing import AuthenticationError
    validate_runtime_authorization(value,binding,job_path)
    if action == 'start' and value['budget']['solverCalls'] < 1:
        raise ContractError('InvalidType', '/budget/solverCalls', 'Explicit start requires a positive solver-call cap')
    if action == 'start':
        from tools.cfd.task20_dispatch import start
        return start(value, binding, job_path, block_started)
    global_root=Path(binding['windowsRoot'])
    expected_root=Path(os.environ['LOCALAPPDATA'])/'vehicle-cfd-offline-service'
    if global_root.absolute()!=expected_root.absolute():
        raise ContractError('UnsafePath','/runtime/windowsRoot','One fixed per-user global service root is required')
    if not global_root.is_absolute() or not global_root.is_dir():
        return 3,{'status':'blocked','reason':'Explicit persistent Windows service root not preconfigured'}
    if global_root.is_symlink() or getattr(global_root.stat(),'st_file_attributes',0)&0x400:
        raise ContractError('UnsafePath','/runtime/windowsRoot','Service root alias rejected')
    run_root=global_root/value['runId']
    pipe=r'\\.\pipe\vehicle-cfd-'+value['runId']
    auth=binding['nonce'].encode('utf-8')
    if action=='cancel':
        try:
            with Client(pipe,family='AF_PIPE',authkey=auth) as connection:
                connection.send_bytes(encoded({'action':'cancel','jobId':value['jobId'],'runId':value['runId'],
                                               'generation':value['generation'],'nonce':binding['nonce']}))
                reply=strict_json(connection.recv_bytes(65536))
                return (0 if reply.get('accepted') else 8),reply
        except (OSError,EOFError,AuthenticationError) as exc:
            return 8,{'execution':'unknown','reason':'Original owner control pipe unavailable; no PID signal sent','detail':str(exc)}
    if action=='status':
        if not run_root.exists():return 0,{'execution':'created','reason':'No owned block launched'}
        terminal=run_root/'terminal.json'
        if terminal.exists():
            try:
                checked=LogicalWriter(run_root,binding['windowsPartition_bytes'],binding['diagnosticReserve_bytes'],value['runId'],value['generation'],binding['nonce'],create=False)
                if checked.poisoned:raise ServiceFailure(8,'Unresolved journal reservation')
                record=strict_json(read_bytes(run_root,'terminal.json'))
                if record.get('execution')=='complete':return 8,{'execution':'unknown','reason':'Complete requires external full seal, not a terminal Boolean'}
                return 0,record
            except (ServiceFailure,ContractError,OSError) as exc:return 8,{'execution':'unknown','reason':str(exc)}
        return 8,{'execution':'unknown','reason':'No verified terminal/seal receipt; no automatic recovery'}
    if action=='continue':
        if value['parentRunId'] is None:
            return 3, {'execution': 'blocked', 'contractExit': 3, 'newRunCreated': False,
                'reason': 'A concrete fresh prepared-child job2/continue_intent with actual roots and registration is required; parent is immutable',
                'parentRunId': value['runId'], 'solverLaunches': 0}
        from tools.cfd.task20_continue import continue_prepared
        return continue_prepared(value, binding, job_path, block_started)
    end=block_started+value['budget']['wall_s']
    if time.monotonic()>=end-binding['stopSealReserve_s']:return 124,{'execution':'timed_out','reason':'Block budget exhausted during parsing/preflight'}
    readiness=inspect_runtime(value,binding,job_path,deadline=end)
    if action=='preflight':return readiness['contractExit'],readiness
    if readiness['contractExit']!=0:return readiness['contractExit'],readiness
    if run_root.exists():return 8,{'execution':'unknown','reason':'Existing run directory never overwritten/reclaimed'}
    # The persistent global claim survives crashes. All configured instances use
    # this one root; no user/host fallback or hidden next block is available.
    owner=dict(native_owner(),jobId=value['jobId'],runId=value['runId'],generation=value['generation'],nonce=binding['nonce'])
    started=block_started
    with claim(global_root,owner,writer_factory=lambda stream:LogicalWriter(run_root,binding['windowsPartition_bytes'],binding['diagnosticReserve_bytes'],value['runId'],value['generation'],binding['nonce'],service_handles={'service-control/active.claim':stream})) as writer:
        writer.write('owner.json',encoded(owner))
        writer.write('request.json',encoded(value))
        stopped=threading.Event();cancel=threading.Event()
        listener=Listener(pipe,family='AF_PIPE',authkey=auth)
        def control()->None:
            while not stopped.is_set():
                try:
                    with listener.accept() as connection:
                        request=strict_json(connection.recv_bytes(4096))
                        valid=all(request.get(k)==owner[k] for k in ('jobId','runId','generation','nonce'))
                        if valid and request.get('action')=='cancel':
                            
                            if 'cancel-request.json' not in writer.paths:writer.write('cancel-request.json',encoded(request))
                            cancel.set()
                            connection.send_bytes(encoded({'accepted':True,'jobId':value['jobId'],'runId':value['runId'],'generation':value['generation']}))
                        else:connection.send_bytes(encoded({'accepted':False,'reason':'Stale or wrong owner tuple'}))
                except (OSError,EOFError,ContractError):
                    stopped.set();cancel.set()
        controller=threading.Thread(target=control,daemon=True);controller.start()
        from tools.cfd.task20_configuration import load_configuration
        from tools.cfd.task20_accounting import SharedLogs,account_bridge
        from tools.cfd.task20_protocol import Deadline, guest_deadline
        from tools.cfd.task20_io import bounded_write,cancel_owned_io
        configuration=load_configuration(value,job_path.parent)
        logs=SharedLogs(writer,value['budget']['log_bytes'])
        log_grant=logs.allocate(configuration.manager_log_bytes)
        native_binding=dict(binding,_budget=value['budget'],_remaining_s=end-time.monotonic())
        argv=_bridge_argv(native_binding,job_path,'execute')
        child=subprocess.Popen(argv,cwd=Path(__file__).resolve().parents[2],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        sample_nonce=str(uuid.uuid4());sample_h0=time.monotonic()
        bounded_write(child.stdin,encoded({'action':'deadline_sample_request',**{k:owner[k] for k in ('jobId','runId','generation','nonce')},
                                          'sampleNonce':sample_nonce,'logGrant':log_grant}),Deadline(end,0))
        events=queue.Queue(maxsize=4)
        def enqueue(item)->None:
            while not stopped.is_set() and time.monotonic()<end:
                try:events.put(item,timeout=min(.05,max(0,end-time.monotonic())));return
                except queue.Full:continue
        def read_events()->None:
            try:
                while True:
                    raw=child.stdout.readline(1048577)
                    if not raw:break
                    if len(raw)>1048576:raise ContractError('InvalidJson','','Native frame too large')
                    enqueue(('event',raw))
            except (OSError,ContractError) as exc:enqueue(('error',str(exc).encode()))
            finally:enqueue(('eof',b''))
        def read_bridge_errors()->None:
            try:
                while raw:=child.stderr.read(32768):enqueue(('stderr',raw))
            except OSError as exc:enqueue(('error',str(exc).encode()))
        readers=[threading.Thread(target=read_events,daemon=True),threading.Thread(target=read_bridge_errors,daemon=True)]
        for thread in readers:thread.start()
        native_finished=None;exports={};owner_event=None;events_count=0;bridge_log=0;next_lease=0;clock_granted=False
        try:
            while time.monotonic()<end-binding['stopSealReserve_s']:
                now=time.monotonic()
                if clock_granted and now>=next_lease and child.poll() is None:
                    message={'action':'cancel' if cancel.is_set() else 'lease',**{k:owner[k] for k in ('jobId','runId','generation','nonce')}}
                    bounded_write(child.stdin,encoded(message),Deadline(end,0));next_lease=now+min(1,binding['lease_s']/2)
                try:kind,raw=events.get(timeout=min(.1,max(.001,end-now)))
                except queue.Empty:continue
                if kind=='eof':break
                if kind=='error':raise ServiceFailure(8,raw.decode('utf-8','backslashreplace'))
                event=account_bridge(logs,kind,raw)
                if kind=='stderr':
                    continue
                name=event.get('event')
                if name=='deadline_sample':
                    if (clock_granted or event.get('sampleNonce')!=sample_nonce
                            or any(event.get(k)!=owner[k] for k in ('jobId','runId','generation','nonce'))):
                        raise ServiceFailure(8,'Replayed or wrong original deadline sample')
                    dg=guest_deadline(event,Deadline(end,binding['stopSealReserve_s']),
                                      (sample_h0,time.monotonic(),configuration.clock_error_s))
                    bounded_write(child.stdin,encoded({'action':'deadline_grant',**{k:owner[k] for k in ('jobId','runId','generation','nonce')},
                                                      'sampleNonce':sample_nonce,'guestDeadline_s':dg.end}),Deadline(end,0));clock_granted=True
                if name=='artifact_chunk':
                    relative='partial/'+event['path'];safe_relative(relative)
                    chunk=b''.join(base64.b64decode(part,validate=True) for part in event['base64'])
                    current=writer.paths.get(relative,(0,''))[0]
                    if current!=event['offset']:raise ServiceFailure(8,'Native export offset changed')
                    writer.write(relative,chunk,append=relative in writer.paths)
                elif name=='artifact_end':
                    relative='partial/'+event['path'];safe_relative(relative)
                    if relative not in writer.paths:writer.write(relative,b'')
                    if writer.paths[relative]!=(event['bytes'],event['sha256']):raise ServiceFailure(5,'Native export exact-byte hash mismatch')
                    exports[event['path']]={'path':event['path'],'bytes':event['bytes'],'sha256':event['sha256']}
                else:
                    events_count+=1;writer.write(f'native-event-{events_count:06d}.json',raw)
                    if name=='owner':owner_event=event
                    if name=='finished':native_finished=event
            if child.poll() is None:
                child.stdin.close()
                try:child.wait(timeout=max(.001,min(5,end-time.monotonic())))
                except subprocess.TimeoutExpired:raise ServiceFailure(8,'Bridge still active; native cleanup unknown')
            for thread in readers:thread.join(timeout=max(.001,min(1,end-time.monotonic())))
            # A bridge exit is insufficient. No full completion is issued until
            # the separate actual kernel/unit/PID cleanup query and full seal.
            code=8 if native_finished is None or owner_event is None else native_finished['contractExit']
            terminal={'execution':'unknown' if code==8 else ('partial' if code==0 else 'failed'),
                      'contractExit':8 if code==0 else code,'bridgeExit':child.returncode,
                      'nativeReceipt':native_finished,'nativeOwner':owner_event,'exports':list(exports.values()),
                      'wall_s':time.monotonic()-started,'recording':'unsealed',
                      'reason':'Actual configured stages/export retained; complete requires independent native-empty readback and atomic full seal'}
            writer.write('terminal.json',encoded(terminal),diagnostic=True)
            raise ServiceFailure(terminal['contractExit'],'Configured raw run retained at '+str(run_root)+'; native cleanup/full seal reconciliation still required; persistent claim retained')
        finally:
            stopped.set()
            for thread in readers+[controller]:cancel_owned_io(thread)
            listener.close()
            if child.stdin and not child.stdin.closed:child.stdin.close()
            for stream in (child.stdout,child.stderr):
                if stream:stream.close()
            for thread in readers+[controller]:thread.join(timeout=max(0,end-time.monotonic()))
            writer.write('thread-cleanup.json',encoded({'threads':[{'name':t.name,'nativeId':t.native_id,'joined':not t.is_alive()} for t in readers+[controller]],
                                                        'complete':all(not t.is_alive() for t in readers+[controller])}),diagnostic=True)
            if any(t.is_alive() for t in readers+[controller]):raise ServiceFailure(8,'Owned readers/controller did not exit before original deadline')
            # No global shutdown or unknown PID kill; unresolved native ownership
            # retains the persistent claim through the exception path above.

if __name__ == '__main__':
    raise SystemExit(main())
