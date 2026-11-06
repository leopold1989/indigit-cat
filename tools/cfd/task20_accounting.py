"""Manager/native log grants persisted by the existing LogicalWriter journal."""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable, Protocol

from tools.cfd.contracts import ArtifactBytes, ContractError, Record, closed, encoded, read_bytes, strict_json


class Writer(Protocol):
    root: Path
    paths: dict[str, tuple[int, str]]
    poisoned: bool
    mutex: threading.Lock

    def inspect_original(self, relative: str, *, check: Callable[[], float] | None = None) -> ArtifactBytes: ...

    def write(self, relative: str, raw: bytes, *, diagnostic: bool = False, append: bool = False) -> None: ...


class SharedLogs:
    """Mutable monotone charges; failed/pending writes never refund or regrant."""
    def __init__(self, writer: Writer, limit: int):
        if type(limit) is not int or not 0 < limit <= 67108864:
            raise ContractError('InvalidType', '', 'Original aggregate log budget required')
        self.writer, self.limit = writer, limit
        self.lock = threading.Lock()
        self.capacities: dict[str, int] = {}
        self.charged = {'manager': 0, 'native': 0}
        self.path = 'control/log-grants.jsonl'
        if self.path in writer.paths:
            for raw in read_bytes(writer.root, self.path).splitlines():
                row = strict_json(raw)
                closed(row, 'event stream bytes limit')
                if row['limit'] != limit or type(row['bytes']) is not int or row['bytes'] < 0:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Log history changed or invalid')
                match row['event']:
                    case 'grant':
                        if row['stream'] not in self.charged or row['stream'] in self.capacities:
                            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Log grant replay')
                        self.capacities[row['stream']] = row['bytes']
                    case 'charge':
                        if row['stream'] not in self.capacities:
                            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unallocated log charge')
                        self.charged[row['stream']] += row['bytes']
                    case unsupported:
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unknown persisted log event: ' + str(unsupported))
            self._check()

    def _check(self) -> None:
        # A live write marks its reservation pending under the writer mutex.
        # Inspect only after that transaction commits or fails.
        with self.writer.mutex:
            poisoned = self.writer.poisoned
        if (poisoned or sum(self.capacities.values()) > self.limit
                or any(self.charged[k] > self.capacities.get(k, 0) for k in self.charged)):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unresolved/overdrawn original log journal')

    def _event(self, kind: str, stream: str, count: int) -> None:
        self.writer.write(self.path, encoded({'event': kind, 'stream': stream, 'bytes': count, 'limit': self.limit}),
                          append=self.path in self.writer.paths)

    def allocate(self, manager_bytes: int) -> Record:
        with self.lock:
            self._check()
            if self.capacities or type(manager_bytes) is not int or not 0 <= manager_bytes <= self.limit:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'One finite manager/native split only')
            native = self.limit - manager_bytes
            self._event('grant', 'manager', manager_bytes)
            self.capacities['manager'] = manager_bytes
            self._event('grant', 'native', native)
            self.capacities['native'] = native
            return {'manager_bytes': manager_bytes, 'native_bytes': native, 'log_bytes': self.limit}

    def append(self, stream: str, target: str, raw: bytes) -> None:
        with self.lock:
            self._charge(stream, len(raw))
            self.writer.write(target, raw, append=target in self.writer.paths)

    def _charge(self, stream: str, count: int) -> None:
        self._check()
        if (type(count) is not int or count < 0 or stream not in self.capacities
                or self.charged[stream] + count > self.capacities[stream]):
            raise ContractError('LogBudgetExceeded', '', 'Shared manager/native aggregate log grant exhausted')
        self._event('charge', stream, count)
        self.charged[stream] += count

    def charge(self, stream: str, count: int) -> None:
        """Account remote spool bytes in the original journal without a refund."""
        with self.lock:
            self._charge(stream, count)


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
            if event['log_bytes'] != logs.charged['native']:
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
