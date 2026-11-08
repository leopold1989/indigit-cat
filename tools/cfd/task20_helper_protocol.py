"""Bounded manager-helper precharges and original-spool commit acknowledgements."""
from __future__ import annotations

import base64
import binascii
import math
import re
import time
import uuid
from typing import Callable

from tools.cfd.contracts import ContractError, Record, closed, digest, strict_json
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_protocol import DeadlineGuard, Owner, check_inspector_identity


UNIT_IDENTITY_FIELDS = (
    'MainPID', 'InvocationID', 'ControlGroup', 'DynamicUser', 'User', 'SystemCallFilter',
    'NoNewPrivileges', 'CapabilityBoundingSet', 'AmbientCapabilities', 'LimitFSIZE',
    'LimitFSIZESoft', 'LimitNPROC', 'LimitNPROCSoft',
)
CLEANUP_IDENTITY_FIELDS = ('InvocationID', 'ActiveState', 'ControlGroup', 'LoadState')
INSPECTOR_QUERY_LIMIT = 2


def parse_unit_properties(raw: bytes, fields: tuple[str, ...]) -> dict[str, str]:
    if type(raw) is not bytes:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unit property output is not bytes')
    try:
        lines = raw.decode('utf-8').splitlines()
    except UnicodeDecodeError as exc:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unit property output is not UTF-8') from exc
    expected = set(fields)
    values: dict[str, str] = {}
    for line in lines:
        key, separator, value = line.partition('=')
        if not separator or key not in expected or key in values:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unit property output is malformed or ambiguous')
        values[key] = value
    if values.keys() != expected:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unit property output is incomplete')
    return values


HELPER_TARGETS = {
    'control/helper-events.jsonl': 'events',
    'control/initialization.stdout': 'stdout',
    'control/initialization.stderr': 'stderr',
}

MANAGER_SPOOL_NAMES = ('manager.stderr', 'manager-helper.events',
                       'manager-helper.stdout', 'manager-helper.stderr')
INSPECTOR_SPOOL_NAMES = ('inspector-helper.events', 'inspector-helper.stdout',
                         'inspector-helper.stderr')
EXTERNAL_SPOOL_NAMES = MANAGER_SPOOL_NAMES + INSPECTOR_SPOOL_NAMES


def spool_segment_name(name: str, index: int) -> str:
    if name not in EXTERNAL_SPOOL_NAMES or type(index) is not int or index < 0:
        raise ContractError('InvalidType', '', 'A declared external spool segment is required')
    return name if index == 0 else name + '.' + str(index).zfill(8)


def spool_segment_count(file_bytes: int, manager_bytes: int) -> int:
    if (type(file_bytes) is not int or file_bytes <= 0
            or type(manager_bytes) is not int or manager_bytes <= 0):
        raise ContractError('InvalidType', '', 'Positive spool file and manager limits required')
    return (manager_bytes + file_bytes - 1) // file_bytes


def spool_directory_bytes(file_bytes: int, manager_bytes: int, block_bytes: int) -> int:
    if type(block_bytes) is not int or block_bytes <= 0:
        raise ContractError('InvalidType', '', 'Positive spool directory block size required')
    segments = spool_segment_count(file_bytes, manager_bytes)
    # Sequential streams share one nonrefundable grant: sum(ceil(bytes_i/f))
    # is at most ceil(grant/f) + stream_count - 1. Retain the old manager-only
    # conservative bound as well; this is a capacity request, not writer proof.
    shared = min(len(EXTERNAL_SPOOL_NAMES) * segments,
                 segments + len(EXTERNAL_SPOOL_NAMES) - 1, manager_bytes)
    entries = max(len(MANAGER_SPOOL_NAMES) * segments, shared) + 16
    return (entries * 264 + block_bytes - 1) // block_bytes * block_bytes


def _failure(reason: str) -> ContractError:
    return ContractError('OwnershipOrRecoveryUnknown', '', reason)


def require_stderr_precharge(candidate: object, expected: Record) -> None:
    identity = closed(candidate, 'sequence bytes sha256')
    if any(type(identity[key]) is not type(expected[key]) or identity[key] != expected[key]
           for key in ('sequence', 'bytes', 'sha256')):
        raise _failure('Suspended manager stderr identity differs from its original precharge')


def _identity(frame: Record) -> Record:
    return {key: frame[key] for key in ('sequence', 'stream', 'bytes', 'sha256')}


def _ack(action: str, owner: Owner, frame: Record, *, spool: bool = False) -> Record:
    result = {'action': action, **owner.frame(), **_identity(frame)}
    if spool:
        result.update({key: frame[key] for key in ('segmentIndex', 'device', 'inode', 'spoolBytes')})
    return result


def _advance_spool(previous: Record | None, used: set[tuple[int, int]], part: Record,
                   remaining: int, file_bytes: int) -> tuple[Record, int]:
    closed(part, 'segmentIndex device inode spoolBytes')
    if (type(remaining) is not int or remaining <= 0
            or any(type(part[key]) is not int for key in ('segmentIndex', 'device', 'inode', 'spoolBytes'))
            or part['segmentIndex'] < 0 or part['device'] < 0 or part['inode'] <= 0):
        raise _failure('Invalid manager spool segment identity')
    next_segment = previous is None or previous['spoolBytes'] == file_bytes
    index = 0 if previous is None else previous['segmentIndex'] + int(next_segment)
    before = 0 if next_segment else previous['spoolBytes']
    identity = (part['device'], part['inode'])
    if (part['segmentIndex'] != index
            or next_segment and identity in used
            or not next_segment and identity != (previous['device'], previous['inode'])):
        raise _failure('Manager spool segment order or inode differs')
    count = min(remaining, file_bytes - before)
    if count <= 0 or part['spoolBytes'] != before + count:
        raise _failure('Manager spool segment length differs from its precharge')
    if next_segment:
        used.add(identity)
    return dict(part), count


def validate_spool_append(local: Record, previous: Record | None, cursor: Record | None,
                          inodes: set[tuple[int, int]], file_bytes: int,
                          count: int) -> tuple[Record, set[tuple[int, int]]]:
    closed(local, 'device inode bytes segment total segments identities')
    if (any(type(local[key]) is not int for key in ('device', 'inode', 'bytes', 'segment', 'total'))
            or type(local['segments']) is not list or not 1 <= len(local['segments']) <= count
            or type(local['identities']) is not list
            or local['total'] != (previous['total'] if previous else 0) + count):
        raise _failure('Manager spool readback is incomplete')
    used, remaining = set(inodes), count
    identities = [list(pair) for pair in previous['identities']] if previous else []
    for part in local['segments']:
        cursor, part_count = _advance_spool(cursor, used, part, remaining, file_bytes)
        pair = [cursor['device'], cursor['inode']]
        if cursor['segmentIndex'] == len(identities):
            identities.append(pair)
        elif identities[cursor['segmentIndex']] != pair:
            raise _failure('Manager spool segment identity history differs')
        remaining -= part_count
    if (remaining or (local['segment'], local['device'], local['inode'], local['bytes'])
            != (cursor['segmentIndex'], cursor['device'], cursor['inode'], cursor['spoolBytes'])
            or local['identities'] != identities):
        raise _failure('Manager spool readback differs after append')
    return cursor, used


class StderrLedger:
    """Host-side stderr precharge and per-segment durable-commit ordering."""

    def __init__(self, owner: Owner, file_bytes: int):
        if type(file_bytes) is not int or file_bytes <= 0:
            raise ContractError('InvalidType', '', 'Original spool file limit required')
        self.owner, self.file_bytes = owner, file_bytes
        self.sequence = 0
        self.pending: tuple[Record, int] | None = None
        self.cursor: Record | None = None
        self.inodes: set[tuple[int, int]] = set()
        self.usable = True

    def precharge(self, frame: Record, logs: SharedLogs, deadline: DeadlineGuard) -> Record:
        closed(frame, 'event jobId runId generation nonce sequence bytes sha256')
        self.owner.require(frame)
        if (not self.usable or self.pending is not None or frame['event'] != 'manager_log_precharge'
                or type(frame['sequence']) is not int or frame['sequence'] != self.sequence + 1
                or type(frame['bytes']) is not int or not 0 < frame['bytes'] <= 32768
                or not isinstance(frame['sha256'], str) or re.fullmatch('[0-9a-f]{64}', frame['sha256']) is None):
            raise _failure('Invalid, repeated or out-of-order manager stderr precharge')
        identity = {key: frame[key] for key in ('sequence', 'bytes', 'sha256')}
        deadline.remaining(time.monotonic())
        self.usable = False
        logs.charge('manager', identity['bytes'], deadline=deadline)
        deadline.remaining(time.monotonic())
        self.pending = (identity, 0)
        self.usable = True
        return {'action': 'manager_log_precharge_ack', **self.owner.frame(), **identity}

    def commit(self, frame: Record, deadline: DeadlineGuard) -> Record:
        closed(frame, 'event jobId runId generation nonce sequence bytes sha256 segmentIndex device inode spoolBytes')
        self.owner.require(frame)
        if not self.usable or self.pending is None or frame['event'] != 'manager_log_commit':
            raise _failure('Manager stderr commit has no outstanding precharge')
        identity, offset = self.pending
        if (type(frame['sequence']) is not int or type(frame['bytes']) is not int
                or type(frame['sha256']) is not str
                or {key: frame[key] for key in identity} != identity):
            raise _failure('Manager stderr commit differs from its original precharge')
        part = {key: frame[key] for key in ('segmentIndex', 'device', 'inode', 'spoolBytes')}
        used = set(self.inodes)
        cursor, count = _advance_spool(self.cursor, used, part, identity['bytes'] - offset, self.file_bytes)
        deadline.remaining(time.monotonic())
        self.usable = False
        self.cursor, self.inodes = cursor, used
        offset += count
        if offset < identity['bytes']:
            self.pending = (identity, offset)
        else:
            self.sequence = identity['sequence']
            self.pending = None
        deadline.remaining(time.monotonic())
        self.usable = True
        return {'action': 'manager_log_commit_ack', **self.owner.frame(), **identity, **part}

    def require_complete(self) -> None:
        if not self.usable or self.pending is not None:
            raise _failure('Original manager stderr commit remains unconfirmed')

    def invalidate(self) -> None:
        self.usable = False


def validate_helper_argv(owner: Owner, argv: object) -> None:
    try:
        unit = 'cfdjob' + uuid.UUID(owner.run_id).hex + '.service'
    except (ValueError, AttributeError) as exc:
        raise _failure('Original helper run identity is malformed') from exc
    shows = [['/usr/bin/systemctl', 'show', unit, *('--property=' + field for field in fields)]
             for fields in (UNIT_IDENTITY_FIELDS, CLEANUP_IDENTITY_FIELDS)]
    kills = [['/usr/bin/systemctl', 'kill', '--kill-whom=all', '--signal=' + signal, unit]
             for signal in ('SIGTERM', 'SIGKILL')]
    if type(argv) is not list or argv not in (*shows, *kills):
        raise _failure('Helper argv is outside the original unit-client inventory')


def validate_inspector_helper_argv(owner: Owner, argv: object) -> None:
    try:
        run = uuid.UUID(owner.run_id)
        if str(run) != owner.run_id:
            raise ValueError('run identity must be canonical')
    except (ValueError, AttributeError) as exc:
        raise _failure('Original inspector helper run identity is malformed') from exc
    expected = ['/usr/bin/systemctl', 'show', 'cfdjob' + run.hex + '.service',
                *('--property=' + field for field in CLEANUP_IDENTITY_FIELDS)]
    if type(argv) is not list or argv != expected:
        raise _failure('Inspector helper argv is outside the original read-only cleanup query')


class HelperLedger:
    """Host-side state; input alone is not kernel or production authority."""

    def __init__(self, owner: Owner, helper_sha256: str, boot_id: str, file_bytes: int):
        if (not isinstance(helper_sha256, str) or re.fullmatch('[0-9a-f]{64}', helper_sha256) is None
                or not isinstance(boot_id, str) or not boot_id
                or type(file_bytes) is not int or file_bytes <= 0):
            raise ContractError('InvalidType', '', 'Original helper hash, guest boot and file limit required')
        try:
            nonce = uuid.UUID(owner.run_id).hex
        except (ValueError, AttributeError) as exc:
            raise _failure('Original helper run identity is malformed') from exc
        self.owner, self.helper_sha256, self.boot_id, self.file_bytes = owner, helper_sha256, boot_id, file_bytes
        self.unit = 'cfdjob' + nonce + '.service'
        self.manager_group = '/sys/fs/cgroup/cfdr2' + nonce + '.slice/cfdmgr' + nonce + '.service'
        self.sequence = 0
        self.pending: tuple[Record, bytes, Record, int] | None = None
        self.active: Record | None = None
        self.seen: set[tuple[str, int, int]] = set()
        self.spools: dict[str, Record] = {}
        self.spool_inodes: set[tuple[int, int]] = set()
        self.parent_pid: int | None = None
        self.cgroup_inode: int | None = None
        self.receipts: list[Record] = []
        self.usable = True

    def _argv(self, argv: object) -> None:
        validate_helper_argv(self.owner, argv)

    def _transition(self, stream: str, raw: bytes) -> Record | None:
        if stream != 'events':
            if self.active is None:
                raise _failure('Helper output has no committed direct-child birth')
            count = self.active['streams'][stream] + len(raw)
            if count > 32768:
                raise ContractError('LogBudgetExceeded', '', 'Finite helper stream inventory exhausted')
            return {'kind': 'output', 'stream': stream, 'count': count}

        row = strict_json(raw)
        if row.get('event') == 'created':
            closed(row, 'event argv pid startTicks bootId cgroupPath cgroupInode programSha256')
            self._argv(row['argv'])
            if (self.active is not None
                    or any(type(row[key]) is not int or row[key] <= 0
                           for key in ('pid', 'startTicks', 'cgroupInode'))
                    or row['bootId'] != self.boot_id or row['cgroupPath'] != self.manager_group
                    or row['programSha256'] != self.helper_sha256
                    or (row['bootId'], row['pid'], row['startTicks']) in self.seen
                    or self.cgroup_inode is not None and row['cgroupInode'] != self.cgroup_inode):
                raise _failure('Helper birth, executable, cgroup or one-shot identity differs')
            return {'kind': 'created', 'birth': row}
        if row.get('event') != 'exited':
            raise _failure('Unknown helper lifecycle event')
        closed(row, 'event argv pid startTicks bootId exit wait4')
        if self.active is None:
            raise _failure('Helper exit has no committed direct-child birth')
        birth = self.active['birth']
        self._argv(row['argv'])
        if (row['argv'] != birth['argv'] or type(row['exit']) is not int
                or any(type(row[key]) is not type(birth[key]) or row[key] != birth[key]
                       for key in ('pid', 'startTicks', 'bootId'))):
            raise _failure('Helper exit differs from the original direct child')
        receipt = closed(row['wait4'],
            'kind pid startTicks bootId uid parentPid cgroupPath cgroupInode cgroupScope '
            'executableSha256 executableScope exit user_s system_s total_s cpuScope')
        if (receipt['kind'] != 'linux-wait4-direct-child' or receipt['uid'] != 0
                or type(receipt['uid']) is not int or type(receipt['parentPid']) is not int
                or receipt['parentPid'] <= 0 or self.parent_pid is not None and receipt['parentPid'] != self.parent_pid
                or receipt['cgroupScope'] != 'sampled-at-bind'
                or receipt['executableScope'] != 'sampled-at-bind'
                or receipt['cpuScope'] != 'child-and-waited-descendants'
                or receipt['executableSha256'] != self.helper_sha256
                or type(receipt['exit']) is not int or receipt['exit'] != row['exit']
                or any(type(receipt[key]) is not type(birth[key]) or receipt[key] != birth[key]
                       for key in ('pid', 'startTicks', 'bootId', 'cgroupPath', 'cgroupInode'))):
            raise _failure('Helper wait4 receipt is not bound to the committed birth')
        if (any(type(receipt[key]) not in (int, float) or receipt[key] < 0
                or receipt[key] > 9007199254740991 or not math.isfinite(receipt[key])
                for key in ('user_s', 'system_s', 'total_s'))
                or receipt['total_s'] != receipt['user_s'] + receipt['system_s']):
            raise _failure('Helper wait4 CPU totals are invalid')
        return {'kind': 'exited', 'receipt': receipt}

    def precharge(self, frame: Record, logs: SharedLogs, deadline: DeadlineGuard) -> Record:
        closed(frame, 'event jobId runId generation nonce sequence stream bytes sha256 data')
        self.owner.require(frame)
        if (not self.usable or frame['event'] != 'manager_helper_precharge' or self.pending is not None
                or type(frame['sequence']) is not int or frame['sequence'] != self.sequence + 1
                or frame['stream'] not in ('events', 'stdout', 'stderr')
                or type(frame['bytes']) is not int or not 0 < frame['bytes'] <= 32768
                or not isinstance(frame['sha256'], str) or re.fullmatch('[0-9a-f]{64}', frame['sha256']) is None
                or type(frame['data']) is not list or not 1 <= len(frame['data']) <= 11
                or any(type(part) is not str or not 0 < len(part) <= 4096 for part in frame['data'])):
            raise _failure('Invalid, repeated or out-of-order helper precharge')
        try:
            parts = [base64.b64decode(part, validate=True) for part in frame['data']]
        except (binascii.Error, ValueError) as exc:
            raise _failure('Malformed helper original bytes') from exc
        raw = b''.join(parts)
        if (any(base64.b64encode(part).decode('ascii') != text
                for part, text in zip(parts, frame['data'], strict=True))
                or any(len(part) != 3072 for part in parts[:-1])
                or not 0 < len(parts[-1]) <= 3072
                or len(raw) != frame['bytes'] or digest(raw) != frame['sha256']):
            raise _failure('Helper original bytes differ from their precharge')
        transition = self._transition(frame['stream'], raw)
        deadline.remaining(time.monotonic())
        self.usable = False
        logs.charge('manager', len(raw), deadline=deadline)
        deadline.remaining(time.monotonic())
        self.pending = (dict(frame), raw, transition, 0)
        self.usable = True
        return _ack('manager_helper_precharge_ack', self.owner, frame)

    def commit(self, frame: Record, deadline: DeadlineGuard) -> Record:
        closed(frame, 'event jobId runId generation nonce sequence stream bytes sha256 segmentIndex device inode spoolBytes')
        self.owner.require(frame)
        if not self.usable or frame['event'] != 'manager_helper_commit' or self.pending is None:
            raise _failure('Helper original commit has no outstanding precharge')
        original, raw, transition, offset = self.pending
        previous = self.spools.get(original['stream'])
        if (type(frame['sequence']) is not int or type(frame['bytes']) is not int
                or type(frame['stream']) is not str or type(frame['sha256']) is not str
                or _identity(frame) != _identity(original)):
            raise _failure('Helper spool commit differs from its original precharge')
        part = {key: frame[key] for key in ('segmentIndex', 'device', 'inode', 'spoolBytes')}
        used = set(self.spool_inodes)
        current, count = _advance_spool(previous, used, part, len(raw) - offset, self.file_bytes)
        deadline.remaining(time.monotonic())
        self.usable = False
        self.spools[frame['stream']] = current
        self.spool_inodes = used
        offset += count
        if offset < len(raw):
            self.pending = (original, raw, transition, offset)
        else:
            if transition['kind'] == 'created':
                birth = transition['birth']
                self.active = {'birth': birth, 'streams': {'stdout': 0, 'stderr': 0}}
                self.seen.add((birth['bootId'], birth['pid'], birth['startTicks']))
                self.cgroup_inode = birth['cgroupInode']
            elif transition['kind'] == 'output':
                self.active['streams'][transition['stream']] = transition['count']
            else:
                self.parent_pid = transition['receipt']['parentPid']
                self.receipts.append(transition['receipt'])
                self.active = None
            self.sequence = frame['sequence']
            self.pending = None
        deadline.remaining(time.monotonic())
        self.usable = True
        return _ack('manager_helper_commit_ack', self.owner, frame, spool=True)

    def require_complete(self) -> None:
        if not self.usable or self.pending is not None or self.active is not None:
            raise _failure('Helper original or final wait4 remains unconfirmed')

    def invalidate(self) -> None:
        self.usable = False


class InspectorHelperLedger(HelperLedger):
    """Bind read-only helper records to the sampled inspector, not the manager."""

    def __init__(self, owner: Owner, helper_sha256: str, original_clock: Record,
                 file_bytes: int, inspector: Record):
        identity = dict(check_inspector_identity(owner.run_id, inspector, original_clock))
        super().__init__(owner, helper_sha256, identity['bootId'], file_bytes)
        self.manager_group = identity['cgroupPath']
        self.cgroup_inode = identity['cgroupInode']
        self.parent_pid = identity['pid']

    def _argv(self, argv: object) -> None:
        validate_inspector_helper_argv(self.owner, argv)

    def _transition(self, stream: str, raw: bytes) -> Record | None:
        transition = super()._transition(stream, raw)
        if transition is not None and transition['kind'] == 'created' and len(self.seen) >= INSPECTOR_QUERY_LIMIT:
            raise _failure('Inspector helper query inventory is exhausted')
        return transition


class HelperSpoolClient:
    """Guest-side transport plus exact local spool; failed transactions cannot retry."""

    def __init__(self, owner: Owner,
                 exchange: Callable[[Record, Record, DeadlineGuard], Record],
                 spool: Callable[[str, bytes, DeadlineGuard, Record | None], Record], file_bytes: int):
        if type(file_bytes) is not int or file_bytes <= 0:
            raise ContractError('InvalidType', '', 'Original spool file limit required')
        self.owner, self.exchange, self.spool, self.file_bytes = owner, exchange, spool, file_bytes
        self.sequence = 0
        self.previous: dict[str, Record] = {}
        self.cursors: dict[str, Record] = {}
        self.spool_inodes: set[tuple[int, int]] = set()
        self.usable = True

    def append(self, stream: str, target: str, raw: bytes, *, deadline: DeadlineGuard | None = None) -> None:
        if (not self.usable or stream != 'manager' or target not in HELPER_TARGETS
                or type(raw) is not bytes or not 0 < len(raw) <= 32768 or deadline is None):
            raise _failure('Exact live helper stream and original deadline required')
        name = HELPER_TARGETS[target]
        identity = {'sequence': self.sequence + 1, 'stream': name, 'bytes': len(raw), 'sha256': digest(raw)}
        precharge = {'event': 'manager_helper_precharge', **self.owner.frame(), **identity,
                     'data': [base64.b64encode(raw[index:index + 3072]).decode('ascii')
                              for index in range(0, len(raw), 3072)]}
        self.usable = False
        deadline.remaining(time.monotonic())
        expected = _ack('manager_helper_precharge_ack', self.owner, precharge)
        if self.exchange(precharge, expected, deadline) != expected:
            raise _failure('Helper precharge acknowledgement differs')
        deadline.remaining(time.monotonic())
        local = self.spool(name, raw, deadline, self.previous.get(name))
        previous = self.previous.get(name)
        cursor, used = validate_spool_append(local, previous, self.cursors.get(name),
                                             self.spool_inodes, self.file_bytes, len(raw))
        for part in local['segments']:
            deadline.remaining(time.monotonic())
            commit = {'event': 'manager_helper_commit', **self.owner.frame(), **identity, **part}
            expected = _ack('manager_helper_commit_ack', self.owner, commit, spool=True)
            if self.exchange(commit, expected, deadline) != expected:
                raise _failure('Helper commit acknowledgement differs')
        deadline.remaining(time.monotonic())
        self.previous[name] = dict(local)
        self.cursors[name] = cursor
        self.spool_inodes = used
        self.sequence = identity['sequence']
        self.usable = True
