"""Manager/native log grants persisted by the existing LogicalWriter journal."""
from __future__ import annotations

import hashlib
import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol

from tools.cfd.contracts import ArtifactBytes, ContractError, MAX_DOCUMENT, Record, closed, encoded, locked_open, strict_json
from tools.cfd.task20_protocol import DeadlineGuard


@dataclass(slots=True)
class _LogState:
    limit: int
    capacities: dict[str, int] = field(default_factory=dict)
    charged: dict[str, int] = field(default_factory=lambda: {'manager': 0, 'native': 0})
    version: tuple[int, str] | None = None


class Writer(Protocol):
    root: Path
    paths: dict[str, tuple[int, str]]
    file_ids: dict[str, tuple[int, int]]
    poisoned: bool
    mutex: threading.Lock
    log_accounting_lock: threading.Lock
    log_accounting_state: _LogState | None

    def inspect_original(self, relative: str, *, check: Callable[[], float] | None = None,
                         deadline: DeadlineGuard | None = None) -> ArtifactBytes: ...

    def write(self, relative: str, raw: bytes, *, diagnostic: bool = False, append: bool = False,
              deadline: DeadlineGuard | None = None) -> None: ...


class SharedLogs:
    """Mutable monotone charges; failed/pending writes never refund or regrant."""
    def __init__(self, writer: Writer, limit: int, *, deadline: DeadlineGuard | None = None):
        if type(limit) is not int or not 0 < limit <= 67108864:
            raise ContractError('InvalidType', '', 'Original aggregate log budget required')
        self.writer, self.limit = writer, limit
        self.lock = writer.log_accounting_lock
        self.path = 'control/log-grants.jsonl'
        with self.lock:
            state = writer.log_accounting_state
            self._state = _LogState(limit) if state is None else state
            if self._state.limit != limit:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original log limit changed')
            self._check(replay=True, deadline=deadline)
            if state is None:
                writer.log_accounting_state = self._state

    @property
    def capacities(self) -> dict[str, int]:
        return self._state.capacities.copy()

    @property
    def charged(self) -> dict[str, int]:
        return self._state.charged.copy()

    def snapshot(self, *, deadline: DeadlineGuard | None = None) -> tuple[dict[str, int], dict[str, int]]:
        """Return verified copies; properties alone expose only the last synchronized counters."""
        with self.lock:
            if deadline is not None:
                deadline.remaining(time.monotonic())
            self._check(replay=True, deadline=deadline)
            if deadline is not None:
                deadline.remaining(time.monotonic())
            return self.capacities, self.charged

    def _check(self, *, replay: bool = False, deadline: DeadlineGuard | None = None) -> None:
        def check_deadline() -> None:
            if deadline is not None:
                deadline.remaining(time.monotonic())

        check_deadline()
        with self.writer.mutex:
            check_deadline()
            if self.writer.poisoned:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unresolved original log journal')
            version = self.writer.paths.get(self.path)
            if replay or version != self._state.version:
                if version is None and self._state.version is not None:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original log journal disappeared')
                capacities: dict[str, int] = {}
                charged = {'manager': 0, 'native': 0}
                if version is not None:
                    with locked_open(self.writer.root / self.path) as source:
                        info = os.fstat(source.fileno())
                        check_deadline()
                        if ((info.st_dev, info.st_ino) != self.writer.file_ids.get(self.path)
                                or info.st_size != version[0]):
                            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original log journal identity or length changed')
                        count, hasher = 0, hashlib.sha256()
                        while True:
                            check_deadline()
                            raw = source.readline(MAX_DOCUMENT + 1)
                            check_deadline()
                            if not raw:
                                break
                            if len(raw) > MAX_DOCUMENT or not raw.endswith(b'\n'):
                                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Incomplete or oversized log journal row')
                            count += len(raw)
                            hasher.update(raw)
                            row = strict_json(raw)
                            closed(row, 'event stream bytes limit')
                            if (type(row['limit']) is not int or row['limit'] != self.limit
                                    or type(row['bytes']) is not int or row['bytes'] < 0
                                    or type(row['stream']) is not str):
                                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Log history changed or invalid')
                            match row['event']:
                                case 'grant':
                                    if row['stream'] not in charged or row['stream'] in capacities:
                                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Log grant replay')
                                    capacities[row['stream']] = row['bytes']
                                case 'charge':
                                    if row['stream'] not in capacities:
                                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unallocated log charge')
                                    charged[row['stream']] += row['bytes']
                                case unsupported:
                                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unknown persisted log event: ' + str(unsupported))
                        if (count, hasher.hexdigest()) != version:
                            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original log journal bytes changed')
                    check_deadline()
                if (sum(capacities.values()) > self.limit
                        or any(charged[k] > capacities.get(k, 0) for k in charged)):
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Overdrawn original log journal')
                self._state.capacities = capacities
                self._state.charged = charged
                self._state.version = version
            if (sum(self.capacities.values()) > self.limit
                    or any(self.charged[k] > self.capacities.get(k, 0) for k in self.charged)):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Overdrawn original log journal')

    def _event(self, kind: str, stream: str, count: int, *, deadline: DeadlineGuard | None = None) -> None:
        raw = encoded({'event': kind, 'stream': stream, 'bytes': count, 'limit': self.limit})
        previous_size = self._state.version[0] if self._state.version is not None else 0
        self.writer.write(self.path, raw, append=self.path in self.writer.paths, deadline=deadline)
        with self.writer.mutex:
            version = self.writer.paths.get(self.path)
            if version is not None and version[0] == previous_size + len(raw):
                if kind == 'grant':
                    self._state.capacities[stream] = count
                else:
                    self._state.charged[stream] += count
                self._state.version = version
                return
        self._check(deadline=deadline)

    def allocate(self, manager_bytes: int, *, deadline: DeadlineGuard | None = None) -> Record:
        with self.lock:
            if deadline is not None:
                deadline.remaining(time.monotonic())
            self._check(deadline=deadline)
            if deadline is not None:
                deadline.remaining(time.monotonic())
            if self.capacities or type(manager_bytes) is not int or not 0 <= manager_bytes <= self.limit:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'One finite manager/native split only')
            native = self.limit - manager_bytes
            self._event('grant', 'manager', manager_bytes, deadline=deadline)
            if deadline is not None:
                deadline.remaining(time.monotonic())
            self._event('grant', 'native', native, deadline=deadline)
            if deadline is not None:
                deadline.remaining(time.monotonic())
            return {'manager_bytes': manager_bytes, 'native_bytes': native, 'log_bytes': self.limit}

    def append(self, stream: str, target: str, raw: bytes, *, deadline: DeadlineGuard | None = None) -> None:
        def check() -> None:
            if deadline is not None:
                deadline.remaining(time.monotonic())

        with self.lock:
            check()
            self._charge(stream, len(raw), deadline=deadline)
            check()
            self.writer.write(target, raw, append=target in self.writer.paths, deadline=deadline)
            check()

    def _charge(self, stream: str, count: int, *, deadline: DeadlineGuard | None = None) -> None:
        self._check(deadline=deadline)
        if deadline is not None:
            deadline.remaining(time.monotonic())
        if (type(count) is not int or count < 0 or stream not in self.capacities
                or self.charged[stream] + count > self.capacities[stream]):
            raise ContractError('LogBudgetExceeded', '', 'Shared manager/native aggregate log grant exhausted')
        self._event('charge', stream, count, deadline=deadline)

    def charge(self, stream: str, count: int, *, deadline: DeadlineGuard | None = None) -> None:
        """Account remote spool bytes in the original journal without a refund."""
        with self.lock:
            if deadline is not None:
                deadline.remaining(time.monotonic())
            self._charge(stream, count, deadline=deadline)
            if deadline is not None:
                deadline.remaining(time.monotonic())


def account_bridge(logs: SharedLogs, kind: str, raw: bytes) -> Record | None:
    """The executed bridge's transport and remote spools consume the same grant."""
    logs.append('manager', 'bridge.stderr' if kind == 'stderr' else 'control/bridge.transport', raw)
    if kind == 'stderr':
        return None
    event = strict_json(raw)
    match event.get('event'):
        case 'manager_log_precharge':
            logs.charge('manager', event['bytes'])
        case 'log_precharge':
            logs.charge('native', event['bytes'])
        case 'finished':
            if event['log_bytes'] != logs.snapshot()[1]['native']:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log total differs from same-journal precharges')
    return event


def verify_reservations(reservations: list[Record], partitions: list[Record], proofs: list[Record]) -> None:
    """Match frozen reservations to registered real-root identity/usage evidence."""
    if len(reservations) != len(partitions) or len(proofs) != len(partitions):
        raise ContractError('RuntimeBlocked', '/policy/storageReservations', 'Every root requires a unique actual reservation proof')
    roots = set()
    for reservation, partition, proof in zip(reservations, partitions, proofs, strict=True):
        if (reservation['root'] in roots or proof['root'] != reservation['root']
                or proof['fileId'] != reservation['fileId'] or proof['backend'] != reservation['backend']
                or reservation['limit_bytes'] != partition['limit_bytes']
                or any(type(reservation[k]) is not int or reservation[k] < 0
                       for k in ('used_bytes', 'free_bytes', 'diagnosticReserve_bytes'))
                or reservation['used_bytes'] + reservation['free_bytes'] != reservation['limit_bytes']
                or reservation['diagnosticReserve_bytes'] != partition['diagnosticReserve_bytes']
                or reservation['used_bytes'] != proof['used_bytes'] or proof['pending_bytes'] != 0):
            raise ContractError('OwnershipOrRecoveryUnknown', '/policy/storageReservations', 'Root identity, unmetered/pending bytes or frozen reservation mismatch')
        roots.add(reservation['root'])
