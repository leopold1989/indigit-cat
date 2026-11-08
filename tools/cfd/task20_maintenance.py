"""Maintenance phases bound to one original manager, journal and absolute end.

This is an in-process extension of the fixed startup helper, not an authority
loader. Only the owned root manager can open it; JSON never supplies a session.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import os
from pathlib import Path
import select
import time

from tools.cfd.contracts import ContractError, Record, closed, digest, encoded, read_bytes, strict_json
from tools.cfd.job import ServiceFailure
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
                 request: Record, bounds: Record, identity: Record, *, control: FdChannel | None = None):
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
        self._control = control
        self._control_eof = False
        self._pending_inputs = []
        self._input_record_failed = False
        self.logs = SharedLogs(writer, bounds['budget']['log_bytes'], deadline=self.cutoff)
        self.logs.allocate(bounds['managerLog_bytes'], deadline=self.cutoff)
        try:
            self.verify_manager_unit()
            self.writer.write('control/maintenance-session.json', encoded({**self.owner.frame(),
                'requestSha256': self.request_hash, 'manifestSha256': manifest.sha256,
                'manager': identity, 'deadline_s': deadline.end, 'reserve_s': deadline.reserve}), deadline=self.cutoff)
        except (ContractError, OSError, ServiceFailure):
            try:
                if not self._input_record_failed:
                    self._retain_unprocessed_input()
                    self._flush_control()
            finally:
                self._control = None
            raise

    def verify_manager_unit(self) -> None:
        """Pin current manager to the actual original system-manager MainPID."""
        from tools.cfd.task20_initialization import run_pinned_helper
        import uuid
        unit = 'cfdmgr' + uuid.UUID(self.owner.run_id).hex + '.service'
        fields = ('MainPID', 'InvocationID', 'ControlGroup', 'ActiveState', 'DynamicUser')
        self.logs = SharedLogs(self.writer, self.bounds['budget']['log_bytes'], deadline=self.cutoff)
        raw = run_pinned_helper(self.request, ['/usr/bin/systemctl', 'show', unit,
            *('--property=' + k for k in fields)], self.logs, self.cutoff,
            pulse=self._helper_pulse(), stop_deadline=lambda: self.cancel_deadline)
        values = dict(line.split('=', 1) for line in raw.decode('ascii').splitlines() if '=' in line)
        if (set(values) != set(fields) or values['MainPID'] != str(self.identity['pid'])
                or values['InvocationID'] != self.identity['unitInvocationId']
                or '/sys/fs/cgroup' + values['ControlGroup'] != self.identity['cgroupPath']
                or values['ActiveState'] != 'active' or values['DynamicUser'] != 'no'):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original root manager invocation/unit changed')

    @property
    def cutoff(self) -> Deadline:
        return self.cancel_deadline or self.deadline

    def _observe_cancel(self, observed_at: float) -> None:
        if self.cancel_deadline is None:
            self.cancel_deadline = self.deadline.cancel(observed_at, self.bounds['budget']['cancelGrace_s'])

    def _helper_pulse(self):
        return self._poll_control if getattr(self, '_control', None) is not None else None

    def _accept_control(self, frame: Record, raw: bytes, received_at: float, *, active: bool) -> None:
        self._pending_inputs.append((frame, raw, 'control/maintenance.input'))
        if len(self._pending_inputs) > 8:
            raise ContractError('RuntimeBlocked', '', 'Finite maintenance command inventory exhausted')
        closed(frame, 'action jobId runId generation nonce requestSha256')
        self.owner.require(frame)
        if frame['requestSha256'] != self.request_hash:
            raise ContractError('HashMismatch', '', 'Private phase belongs to a different request')
        action = frame['action']
        if type(action) is not str or action not in ('initialize', 'probe', 'collect', 'rollback', 'cancel'):
            raise ContractError('RuntimeBlocked', '', 'Unsupported private maintenance action')
        first_cancel = action == 'cancel' and self.cancel_deadline is None
        if action == 'cancel':
            self._observe_cancel(received_at)
            self.cutoff.remaining(time.monotonic())
        if active and first_cancel:
            raise ContractError('Cancelled', '', 'Original maintenance cancellation received during a phase')

    def _invalid_input(self, raw: bytes) -> None:
        self._pending_inputs.append((None, raw, 'control/maintenance.input-invalid'))

    def _retain_unprocessed_input(self) -> None:
        channel = getattr(self, '_control', None)
        if channel is not None and channel.pending:
            self._pending_inputs.append((None, channel.pending, 'control/maintenance.input-unprocessed'))
            channel.pending = b''

    def _consume_control_bytes(self, channel: FdChannel, received_at: float, *, active: bool) -> None:
        while b'\n' in channel.pending:
            raw, channel.pending = channel.pending.split(b'\n', 1)
            raw += b'\n'
            if len(raw) > channel.max_bytes:
                self._invalid_input(raw)
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private frame exceeds its fixed bound')
            try:
                frame = strict_json(raw)
            except ContractError:
                self._invalid_input(raw)
                raise
            self._accept_control(frame, raw, received_at, active=active)
        if len(channel.pending) >= channel.max_bytes:
            self._invalid_input(channel.pending)
            channel.pending = b''
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private frame exceeds its fixed bound')

    def _read_control(self, *, wait: bool) -> None:
        channel = self._control
        if channel is None:
            return
        while True:
            if channel.interrupted():
                raise ContractError('Cancelled', '', 'Private control reader stopped')
            remaining = self.cutoff.remaining(time.monotonic())
            if b'\n' in channel.pending:
                self._consume_control_bytes(channel, time.monotonic(), active=not wait)
                if wait and self._pending_inputs:
                    return
            if self._control_eof:
                if wait:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private control pipe reached EOF')
                return
            ready = select.select([channel.read_fd], [], [], min(.05, remaining) if wait else 0)[0]
            if not ready:
                if wait:
                    continue
                return
            self.cutoff.remaining(time.monotonic())
            raw = os.read(channel.read_fd, channel.max_bytes)
            received_at = time.monotonic()
            self.cutoff.remaining(received_at)
            if not raw:
                if channel.pending:
                    self._invalid_input(channel.pending)
                    channel.pending = b''
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private control pipe ended mid-frame')
                self._control_eof = True
                if wait or not self._pending_inputs or self._pending_inputs[-1][0].get('action') != 'rollback':
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private control pipe reached EOF')
                return
            channel.pending += raw
            self._consume_control_bytes(channel, received_at, active=not wait)
            if wait and self._pending_inputs:
                return

    def _poll_control(self) -> None:
        self._read_control(wait=False)
        if self.phase is Phase.ROLLED_BACK and self._pending_inputs:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private commands followed rollback')

    def _persist_control(self) -> Record | None:
        frame, raw, target = self._pending_inputs.pop(0)
        try:
            self.cutoff.remaining(time.monotonic())
            self.logs = SharedLogs(self.writer, self.bounds['budget']['log_bytes'], deadline=self.cutoff)
            self.logs.append('manager', target, raw, deadline=self.cutoff)
            self.cutoff.remaining(time.monotonic())
        except (ContractError, OSError, ServiceFailure):
            self._input_record_failed = True
            raise
        return frame

    def _flush_control(self) -> None:
        while self._pending_inputs:
            self._persist_control()

    def _next_control(self, channel) -> str:
        if self._control is None:
            frame = channel.receive()
            self._accept_control(frame, encoded(frame), time.monotonic(), active=False)
        elif not self._pending_inputs:
            self._read_control(wait=True)
        frame = self._persist_control()
        return frame['action']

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
        if action == 'cancel':
            self._observe_cancel(time.monotonic())
        from tools.cfd.task20_initialization import initialize, collect, rollback, run_probe
        if self.cancel_deadline is not None and action in ('initialize', 'probe'):
            raise ContractError('Cancelled', '', 'Cancelled maintenance cannot start another write phase')
        self.check()
        if self.operations >= 8:
            raise ContractError('RuntimeBlocked', '', 'Finite maintenance command inventory exhausted')
        self.operations += 1
        if action == 'cancel':
            self.cutoff.remaining(time.monotonic())
            result = self._record('cancel', {'cancelDeadline_s': self.cancel_deadline.end})
            self.cutoff.remaining(time.monotonic())
            return result
        allowed = {'initialize': (Phase.FRESH,), 'probe': (Phase.INITIALIZED,),
                   'collect': (Phase.INITIALIZED, Phase.PROBED, Phase.UNKNOWN),
                   'rollback': (Phase.PROBED, Phase.COLLECTED, Phase.UNKNOWN)}
        if action not in allowed or self.phase not in allowed[action]:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Missing, repeated or out-of-order maintenance phase')
        self._record(action + '_intent', {})
        try:
            match action:
                case 'initialize':
                    self.facts = initialize(self.request, self.writer, self.cutoff,
                        pulse=self._helper_pulse(), stop_deadline=lambda: self.cancel_deadline)
                    self.phase = Phase.INITIALIZED
                    result = self.facts
                case 'probe':
                    if self.facts is None:
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original initialization originals missing')
                    self.native = run_probe(self.request, self.facts, self.writer, self.cutoff,
                        self.manifest.verify(self.request_path), self.request_path,
                        pulse=self._helper_pulse(), stop_deadline=lambda: self.cancel_deadline)
                    self.phase = Phase.PROBED
                    result = self.native
                case 'collect':
                    result = collect(self.request, self.writer, self.cutoff, facts=self.facts, native=self.native,
                                     pulse=self._helper_pulse(), stop_deadline=lambda: self.cancel_deadline)
                    self.phase = Phase.COLLECTED
                case 'rollback':
                    if self.facts is None or self.native is None:
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'No exact initialization/native owner to roll back')
                    result = rollback(self.request, self.facts, {'writer': self.writer, 'deadline': self.cutoff,
                        'job': self.request, 'binding': {'nonce': self.owner.nonce}, 'nativeOwner': self.native['nativeOwner']},
                        pulse=self._helper_pulse(), stop_deadline=lambda: self.cancel_deadline)
                    self.phase = Phase.ROLLED_BACK
                case unsupported:
                    raise ContractError('RuntimeBlocked', '', 'Unsupported maintenance action: ' + unsupported)
        except (ContractError, OSError, ServiceFailure) as exc:
            self.phase = Phase.UNKNOWN
            if hasattr(self, '_pending_inputs') and not self._input_record_failed:
                self._retain_unprocessed_input()
                self._flush_control()
            original_owner = 'control/maintenance-probe-owner.json'
            if self.native is None and original_owner in self.writer.paths and not self.writer.poisoned:
                self.writer.inspect_original(original_owner, deadline=self.cutoff)
                self.native = {'nativeOwner': strict_json(read_bytes(self.writer.root, original_owner)), 'probe': None}
            self._record('interrupted', {'action': action, 'reason': str(exc)})
            raise
        self.check()
        return self._record(action, result)

    def _record(self, event: str, result: Record) -> Record:
        row = {'event': event, **self.owner.frame(), 'requestSha256': self.request_hash,
               'phase': self.phase.value, 'deadline_s': self.deadline.end, 'result': result,
               'runtimeReady': False, 'solverLaunches': 0}
        self.logs = SharedLogs(self.writer, self.bounds['budget']['log_bytes'], deadline=self.cutoff)
        self.logs.append('manager', 'control/maintenance-phases.jsonl', encoded(row), deadline=self.cutoff)
        return row

    def serve(self, channel: FdChannel, first: str) -> int:
        """Private inherited stdio only, bounded commands and exact owner tuple."""
        original = getattr(self, '_control', None)
        if original is not channel:
            if original is not None or getattr(self, '_pending_inputs', []):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original private control input remains unresolved')
            self._control = channel if isinstance(channel, FdChannel) else None
            self._control_eof = False
            self._pending_inputs = []
            self._input_record_failed = False
        try:
            return self._serve(channel, first)
        except (ContractError, OSError, ServiceFailure):
            if not self._input_record_failed:
                self._retain_unprocessed_input()
                self._flush_control()
            raise
        finally:
            self._control = None

    def _serve(self, channel, first: str) -> int:
        action = first
        while True:
            report = self.dispatch(action)
            if self.phase is Phase.ROLLED_BACK:
                self._poll_control()
            reply = {k: report[k] for k in ('event', 'jobId', 'runId', 'generation', 'nonce', 'phase', 'deadline_s', 'runtimeReady', 'solverLaunches')}
            reply['journalHash'] = self.writer.last_hash
            reply['journalSeq'] = self.writer.seq
            reply['resultSha256'] = digest(encoded(report['result']))
            self.logs = SharedLogs(self.writer, self.bounds['budget']['log_bytes'], deadline=self.cutoff)
            self.logs.append('manager', 'control/maintenance.transport', encoded(reply), deadline=self.cutoff)
            channel.deadline = self.cutoff
            if self._control is None:
                channel.send(reply)
            else:
                channel.send(reply, pulse=self._poll_control)
            if self.phase is Phase.ROLLED_BACK:
                return 0
            action = self._next_control(channel)


def open_session(request_path: Path, manifest: Manifest, writer, deadline: Deadline, *,
                 control: FdChannel | None = None) -> MaintenanceSession:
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
    return MaintenanceSession(request_path, manifest, writer, deadline, request, bounds, identity, control=control)
