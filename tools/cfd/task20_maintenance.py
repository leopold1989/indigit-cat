"""Maintenance phases bound to one original manager, journal and absolute end.

This is an in-process extension of the fixed startup helper, not an authority
loader. Only the owned root manager can open it; JSON never supplies a session.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import os
from pathlib import Path
import time

from tools.cfd.contracts import ContractError, Record, closed, digest, encoded, read_bytes, strict_json
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_protocol import Deadline, FdChannel, Owner


class Phase(StrEnum):
    FRESH = 'fresh'
    INITIALIZED = 'initialized'
    PROBED = 'probed'
    COLLECTED = 'collected'
    ROLLED_BACK = 'rolled_back'
    UNKNOWN = 'unknown'


@dataclass(frozen=True, slots=True)
class Manifest:
    path: Path
    sha256: str

    def verify(self, request_path: Path) -> Record:
        """Recheck the reviewed local bytes at entry and before every phase."""
        from tools.cfd.task20_preparation import host_path
        raw = self.path.read_bytes()
        if digest(raw) != self.sha256:
            raise ContractError('HashMismatch', '', 'Reviewed maintenance manifest changed')
        manifest = strict_json(raw)
        request = manifest['request']
        if (host_path(request['path']).resolve() != request_path.resolve()
                or digest(request_path.read_bytes()) != request['sha256']):
            raise ContractError('HashMismatch', '', 'Original maintenance request changed')
        for item in manifest['source'] + manifest['resources']:
            content = host_path(item['path']).read_bytes()
            if len(content) != item['bytes'] or digest(content) != item['sha256']:
                raise ContractError('HashMismatch', '', 'Reviewed maintenance source/resource changed: ' + item['path'])
        return manifest


def manager_identity(request: Record, bounds: Record) -> Record:
    """Read the current root manager birth/scope; no caller-supplied proof."""
    from tools.cfd.task20_initialization import _manager_scope
    from tools.cfd.linux_job import process_identity
    scope = _manager_scope(request, bounds)
    actual = process_identity(os.getpid())
    invocation = os.environ.get('INVOCATION_ID', '')
    if len(invocation) != 32 or any(c not in '0123456789abcdef' for c in invocation):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original system manager invocation is missing')
    return {'pid': actual.pid, 'startTicks': actual.start_ticks, 'bootId': actual.boot_id,
            'cgroupPath': actual.cgroup_path, 'cgroupInode': actual.cgroup_inode,
            'unitInvocationId': invocation, 'scope': scope}


class MaintenanceSession:
    """Mutable one-shot phases using the actual original writer and deadline.

    Construction is internal to open_session. Phase failures retain the phase
    intent and charges. A new process cannot adopt or reset this session.
    """
    def __init__(self, request_path: Path, manifest: Manifest, writer, deadline: Deadline,
                 request: Record, bounds: Record, identity: Record):
        self.request_path, self.manifest = request_path, manifest
        self.writer, self.deadline, self.request, self.bounds = writer, deadline, request, bounds
        self.owner = Owner(request['jobId'], request['runId'], request['generation'], request['nonce'])
        self.identity = identity
        self.request_hash = digest(request_path.read_bytes())
        self.phase = Phase.FRESH
        self.facts: Record | None = None
        self.native: Record | None = None
        self.cancel_deadline: Deadline | None = None
        self.operations = 0
        self.logs = SharedLogs(writer, bounds['budget']['log_bytes'])
        self.logs.allocate(bounds['managerLog_bytes'])
        self.verify_manager_unit()
        self.writer.write('control/maintenance-session.json', encoded({**self.owner.frame(),
            'requestSha256': self.request_hash, 'manifestSha256': manifest.sha256,
            'manager': identity, 'deadline_s': deadline.end, 'reserve_s': deadline.reserve}))

    def verify_manager_unit(self) -> None:
        """Pin current manager to the actual original system-manager MainPID."""
        from tools.cfd.task20_initialization import run_pinned_helper
        import uuid
        unit = 'cfdmgr' + uuid.UUID(self.owner.run_id).hex + '.service'
        fields = ('MainPID', 'InvocationID', 'ControlGroup', 'ActiveState', 'DynamicUser')
        self.logs = SharedLogs(self.writer, self.bounds['budget']['log_bytes'])
        raw = run_pinned_helper(self.request, ['/usr/bin/systemctl', 'show', unit,
            *('--property=' + k for k in fields)], self.logs, self.cutoff)
        values = dict(line.split('=', 1) for line in raw.decode('ascii').splitlines() if '=' in line)
        if (set(values) != set(fields) or values['MainPID'] != str(self.identity['pid'])
                or values['InvocationID'] != self.identity['unitInvocationId']
                or '/sys/fs/cgroup' + values['ControlGroup'] != self.identity['cgroupPath']
                or values['ActiveState'] != 'active' or values['DynamicUser'] != 'no'):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original root manager invocation/unit changed')

    @property
    def cutoff(self) -> Deadline:
        return self.cancel_deadline or self.deadline

    def check(self) -> None:
        self.cutoff.remaining(time.monotonic())
        if self.writer.poisoned or manager_identity(self.request, self.bounds) != self.identity:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original manager or journal is unresolved/replaced')
        if (self.writer.run_id, self.writer.generation, self.writer.nonce, self.writer.limit) != (
                self.owner.run_id, self.owner.generation, self.owner.nonce, self.bounds['W']):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Phase cannot substitute a writer or partition')
        from tools.cfd.task20_initialization import verify_target_dependencies
        verify_target_dependencies(self.manifest.verify(self.request_path)['targetDependencies'], self.cutoff)
        self.verify_manager_unit()
        if len(self.writer.paths) >= self.bounds['journalOperationsBound']:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Finite maintenance operation inventory exhausted')

    def dispatch(self, action: str) -> Record:
        """Every phase is callable only on this live original object."""
        from tools.cfd.task20_initialization import initialize, collect, rollback, run_probe
        self.check()
        if self.operations >= 8:
            raise ContractError('RuntimeBlocked', '', 'Finite maintenance command inventory exhausted')
        self.operations += 1
        if action == 'cancel':
            if self.cancel_deadline is None:
                self.cancel_deadline = self.deadline.cancel(time.monotonic(), self.bounds['budget']['cancelGrace_s'])
            return self._record('cancel', {'cancelDeadline_s': self.cancel_deadline.end})
        if self.cancel_deadline is not None and action in ('initialize', 'probe'):
            raise ContractError('Cancelled', '', 'Cancelled maintenance cannot start another write phase')
        allowed = {'initialize': (Phase.FRESH,), 'probe': (Phase.INITIALIZED,),
                   'collect': (Phase.INITIALIZED, Phase.PROBED, Phase.UNKNOWN),
                   'rollback': (Phase.PROBED, Phase.COLLECTED, Phase.UNKNOWN)}
        if action not in allowed or self.phase not in allowed[action]:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Missing, repeated or out-of-order maintenance phase')
        self._record(action + '_intent', {})
        try:
            match action:
                case 'initialize':
                    self.facts = initialize(self.request, self.writer, self.cutoff)
                    self.phase = Phase.INITIALIZED
                    result = self.facts
                case 'probe':
                    if self.facts is None:
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original initialization originals missing')
                    self.native = run_probe(self.request, self.facts, self.writer, self.cutoff,
                                            self.manifest.verify(self.request_path), self.request_path)
                    self.phase = Phase.PROBED
                    result = self.native
                case 'collect':
                    result = collect(self.request, self.writer, self.cutoff, facts=self.facts, native=self.native)
                    self.phase = Phase.COLLECTED
                case 'rollback':
                    if self.facts is None or self.native is None:
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'No exact initialization/native owner to roll back')
                    result = rollback(self.request, self.facts, {'writer': self.writer, 'deadline': self.cutoff,
                        'job': self.request, 'binding': {'nonce': self.owner.nonce}, 'nativeOwner': self.native['nativeOwner']})
                    self.phase = Phase.ROLLED_BACK
                case unsupported:
                    raise ContractError('RuntimeBlocked', '', 'Unsupported maintenance action: ' + unsupported)
        except (ContractError, OSError) as exc:
            self.phase = Phase.UNKNOWN
            original_owner = 'control/maintenance-probe-owner.json'
            if self.native is None and original_owner in self.writer.paths and not self.writer.poisoned:
                self.writer.inspect_original(original_owner, check=lambda: self.cutoff.remaining(time.monotonic()))
                self.native = {'nativeOwner': strict_json(read_bytes(self.writer.root, original_owner)), 'probe': None}
            self._record('interrupted', {'action': action, 'reason': str(exc)})
            raise
        self.check()
        return self._record(action, result)

    def _record(self, event: str, result: Record) -> Record:
        row = {'event': event, **self.owner.frame(), 'requestSha256': self.request_hash,
               'phase': self.phase.value, 'deadline_s': self.deadline.end, 'result': result,
               'runtimeReady': False, 'solverLaunches': 0}
        self.logs = SharedLogs(self.writer, self.bounds['budget']['log_bytes'])
        self.logs.append('manager', 'control/maintenance-phases.jsonl', encoded(row))
        return row

    def serve(self, channel: FdChannel, first: str) -> int:
        """Private inherited stdio only, bounded commands and exact owner tuple."""
        action = first
        while True:
            report = self.dispatch(action)
            reply = {k: report[k] for k in ('event', 'jobId', 'runId', 'generation', 'nonce', 'phase', 'deadline_s', 'runtimeReady', 'solverLaunches')}
            reply['journalHash'] = self.writer.last_hash
            reply['journalSeq'] = self.writer.seq
            reply['resultSha256'] = digest(encoded(report['result']))
            self.logs = SharedLogs(self.writer, self.bounds['budget']['log_bytes'])
            self.logs.append('manager', 'control/maintenance.transport', encoded(reply))
            channel.deadline = self.cutoff
            channel.send(reply)
            if self.phase is Phase.ROLLED_BACK:
                return 0
            frame = channel.receive()
            self.logs.append('manager', 'control/maintenance.input', encoded(frame))
            closed(frame, 'action jobId runId generation nonce requestSha256')
            self.owner.require(frame)
            if frame['requestSha256'] != self.request_hash:
                raise ContractError('HashMismatch', '', 'Private phase belongs to a different request')
            action = frame['action']


def open_session(request_path: Path, manifest: Manifest, writer, deadline: Deadline) -> MaintenanceSession:
    """Attach the existing journal once; never create/reset it from phase JSON."""
    from tools.cfd.task20_preparation import derive_request, host_path
    manifest.verify(request_path)
    request = strict_json(request_path.read_bytes())
    bounds = derive_request(request)
    deadline.remaining(time.monotonic())
    if deadline.end - time.monotonic() > bounds['budget']['wall_s'] or deadline.reserve != 0:
        raise ContractError('RuntimeBlocked', '', 'Maintenance end exceeds its original finite action')
    identity = manager_identity(request, bounds)
    expected_root = host_path(request['windowsRoot']) / request['runId']
    if writer.root.resolve() != expected_root.resolve() or writer.limit != bounds['W']:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original maintenance writer root/partition differs')
    if any(name in writer.paths for name in ('control/maintenance-session.json', 'control/log-grants.jsonl')):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Existing maintenance cannot be restarted or regranted')
    from tools.cfd.task20_initialization import verify_target_dependencies
    verify_target_dependencies(manifest.verify(request_path)['targetDependencies'], deadline)
    return MaintenanceSession(request_path, manifest, writer, deadline, request, bounds, identity)
