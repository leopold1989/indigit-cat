"""Original native stdout/stderr precharge identity and host journal ordering."""
from __future__ import annotations

import base64
import hashlib
import os
import re
import time
from typing import TYPE_CHECKING, Callable

from tools.cfd.contracts import ContractError, Record, closed, locked_open, safe_relative
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_protocol import DeadlineGuard, Owner

if TYPE_CHECKING:
    from tools.cfd.job import LogicalWriter


def is_native_log_export(path: object) -> bool:
    return type(path) is str and (path.startswith('native-logs/') or path == 'native.events.jsonl'
                                  or path.startswith('native.events.jsonl.'))


def decode_export_chunk(frame: Record) -> bytes:
    parts = frame.get('base64')
    if not isinstance(parts, list) or any(type(part) is not str for part in parts):
        raise ContractError('InvalidType', '', 'Native export chunk must contain base64 text parts')
    try:
        raw = b''.join(base64.b64decode(part, validate=True) for part in parts)
    except ValueError as exc:
        raise ContractError('InvalidType', '', 'Native export chunk contains invalid base64') from exc
    if len(raw) > 32768:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native export chunk exceeds its bounded size')
    return raw


def native_log_identity(frame: Record, owner: Owner, sequence: int, stage: str) -> Record:
    closed(frame, 'event jobId runId generation nonce sequence stream bytes sha256')
    owner.require(frame)
    stream = frame['stream']
    if (frame['event'] != 'log_precharge'
            or type(frame['sequence']) is not int or frame['sequence'] != sequence
            or (stream != 'native.events.jsonl' and
                (stage not in ('blockMesh', 'checkMesh', 'simpleFoam')
                 or stream not in (stage + '.stdout', stage + '.stderr')))
            or type(frame['bytes']) is not int or not 0 < frame['bytes'] <= 65536
            or type(frame['sha256']) is not str
            or re.fullmatch('[0-9a-f]{64}', frame['sha256']) is None):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original native log precharge differs')
    return {key: frame[key] for key in ('sequence', 'stream', 'bytes', 'sha256')}


def native_log_ack(owner: Owner, identity: Record) -> Record:
    return {'action': 'native_log_precharge_ack', **owner.frame(), **identity}


class NativeLogLedger:
    """One host precharge is complete only after its original event and ACK."""

    def __init__(self, owner: Owner):
        self.owner = owner
        self.sequence = 0
        self.pending: Record | None = None
        self.usable = True
        self.failed = False
        self.chunks: dict[str, list[tuple[int, str]]] = {}

    def precharge(self, frame: Record, stage: str, logs: SharedLogs, deadline: DeadlineGuard) -> Record:
        if not self.usable or self.pending is not None:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log precharge remains unresolved')
        identity = native_log_identity(frame, self.owner, self.sequence + 1, stage)
        deadline.remaining(time.monotonic())
        self.usable = False
        logs.charge('native', identity['bytes'], deadline=deadline)
        deadline.remaining(time.monotonic())
        self.pending = identity
        return native_log_ack(self.owner, identity)

    def complete(self) -> None:
        if self.failed or self.usable or self.pending is None:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'No native log precharge to complete')
        self.chunks.setdefault(self.pending['stream'], []).append(
            (self.pending['bytes'], self.pending['sha256']))
        self.sequence = self.pending['sequence']
        self.pending = None
        self.usable = True

    def invalidate(self) -> None:
        self.usable = False
        self.failed = True

    def verify_exports(self, writer: LogicalWriter, exports: dict[str, Record], file_bytes: int,
                       deadline: DeadlineGuard, check: Callable[[], None]) -> None:
        """Bind retained host copies to ordered precharges, not to an independent guest read."""
        def boundary() -> None:
            deadline.remaining(time.monotonic())
            check()
            deadline.remaining(time.monotonic())

        boundary()
        if self.failed or not self.usable or self.pending is not None:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log precharge is unresolved')
        if type(file_bytes) is not int or file_bytes <= 0:
            raise ContractError('RuntimeBlocked', '', 'A positive native per-file limit is required')
        streams = ('snapshot.stdout', 'snapshot.stderr',
                   'blockMesh.stdout', 'blockMesh.stderr',
                   'checkMesh.stdout', 'checkMesh.stderr',
                   'simpleFoam.stdout', 'simpleFoam.stderr', 'native.events.jsonl')
        inventory: dict[str, dict[int, str]] = {stream: {} for stream in streams}
        prefix = 'native/native-logs/'
        for path in exports:
            boundary()
            if path.startswith(prefix):
                name = path[len(prefix):]
                candidates = streams[:-1]
            elif path == 'native/native.events.jsonl' or path.startswith('native/native.events.jsonl.'):
                name = path[len('native/'):]
                candidates = (streams[-1],)
            else:
                continue
            for stream in candidates:
                if name == stream:
                    index = 0
                elif name.startswith(stream + '.'):
                    suffix = name[len(stream) + 1:]
                    if (stream.startswith('snapshot.') or re.fullmatch('[0-9]{8}', suffix) is None
                            or int(suffix) == 0):
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Noncanonical native log segment')
                    index = int(suffix)
                else:
                    continue
                if index in inventory[stream]:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Duplicate native log segment')
                inventory[stream][index] = path
                break
            else:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unknown native log stream')

        seen: set[tuple[int, int]] = set()
        for name in streams:
            parts = sorted(inventory[name].items())
            if not parts:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log segment inventory is missing')
            expected_chunks = self.chunks.get(name, [])
            chunk_index = 0
            remaining = expected_chunks[0][0] if expected_chunks else 0
            chunk_hash = hashlib.sha256()
            for expected_index, (index, relative) in enumerate(parts):
                boundary()
                if index != expected_index:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log segment order differs')
                metadata = exports[relative]
                size, expected_hash = metadata['bytes'], metadata['sha256']
                if (type(size) is not int or not 0 <= size <= file_bytes
                        or expected_index < len(parts) - 1 and size != file_bytes
                        or expected_index > 0 and size == 0
                        or name.startswith('snapshot.') and size != 0):
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log segment length differs')
                with writer.mutex:
                    deadline.remaining(time.monotonic())
                    if writer.poisoned or writer.pending or writer.paths.get(relative) != (size, expected_hash):
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log copy differs from its journal')
                    identity = writer.file_ids.get(relative)
                if identity is None or identity in seen:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log copy identity is missing or aliased')
                seen.add(identity)
                target = writer.root.joinpath(*safe_relative(relative))
                boundary()
                try:
                    with locked_open(target) as source:
                        boundary()
                        before = os.fstat(source.fileno())
                        boundary()
                        named = target.lstat()
                        boundary()
                        if ((before.st_dev, before.st_ino) != identity
                                or (named.st_dev, named.st_ino) != identity or before.st_size != size):
                            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log copy was replaced')
                        count, segment_hash = 0, hashlib.sha256()
                        while True:
                            boundary()
                            raw = source.read(32768)
                            boundary()
                            if not raw:
                                break
                            count += len(raw)
                            if count > size:
                                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log copy grew')
                            segment_hash.update(raw)
                            offset = 0
                            while offset < len(raw):
                                if chunk_index >= len(expected_chunks):
                                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log bytes were not precharged')
                                take = min(remaining, len(raw) - offset)
                                chunk_hash.update(memoryview(raw)[offset:offset + take])
                                remaining -= take
                                offset += take
                                if remaining == 0:
                                    if chunk_hash.hexdigest() != expected_chunks[chunk_index][1]:
                                        raise ContractError('HashMismatch', '', 'Native log bytes differ from the precharge')
                                    chunk_index += 1
                                    chunk_hash = hashlib.sha256()
                                    if chunk_index < len(expected_chunks):
                                        remaining = expected_chunks[chunk_index][0]
                        after = os.fstat(source.fileno())
                        boundary()
                        named = target.lstat()
                        boundary()
                        if ((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns)
                                != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)
                                or (named.st_dev, named.st_ino) != identity or after.st_nlink != 1
                                or count != size or segment_hash.hexdigest() != expected_hash):
                            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log copy changed during readback')
                except FileNotFoundError as exc:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log copy is missing') from exc
                boundary()
            if chunk_index != len(expected_chunks):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Precharged native log bytes are missing')
        boundary()
