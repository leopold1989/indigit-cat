"""Bounded root-manager phase over existing private stdio and owned resources."""
from __future__ import annotations

from contextlib import ExitStack
from itertools import chain
import os
from pathlib import Path
import re
import select
import stat
import subprocess
import time
import uuid

from tools.cfd.contracts import ContractError, Record, closed, digest, encoded
from tools.cfd.task20_configuration import (
    load_configuration, require_accounted_unit_clients, unit_argv, verify_dependencies, verify_loaded_closure,
)
from tools.cfd.task20_manager import handover_root, unit_identity
from tools.cfd.task20_protocol import Deadline, DeadlineGuard, FdChannel, Owner, ReadyGate, TighteningDeadline
from tools.cfd.task20_io import bounded_launcher
from tools.cfd.task20_native_seal import clock_identity
from tools.cfd.task20_wait4 import DirectChildWait4


def aggregate_scope(value: Record) -> Record:
    """No cgroup writes: Task25 must have provisioned this exact aggregate slice."""
    from tools.cfd.linux_job import process_identity
    me = process_identity(os.getpid())
    nonce = uuid.UUID(value['runId']).hex
    root = Path('/sys/fs/cgroup') / ('cfdr2' + nonce + '.slice')
    if os.getuid() != 0 or Path(me.cgroup_path) != root / ('cfdmgr' + nonce + '.service'):
        raise ContractError('RuntimeBlocked', '', 'Root manager is not inside the registered aggregate owned slice')
    expected = {'cpu.max': f"{value['budget']['cpuWorkers'] * 100000} 100000", 'memory.max': str(value['budget']['memory_bytes']),
                'memory.swap.max': '0', 'memory.oom.group': '1'}
    if {k: (root / k).read_text().strip() for k in expected} != expected:
        raise ContractError('RuntimeBlocked', '', 'All-phase aggregate slice limits differ from original request')
    return {'path': str(root), 'inode': root.stat().st_ino, **expected}


def transport_scope_coverage(native_actors: list, cpu_scope: dict | None) -> dict:
    """Stage self-reports prove neither all writers nor transport CPU coverage."""
    return {
        'nativePayloadMonotone': False,
        'nativePayloadTasks': 'controller + lease reader + single serial stage',
        'allNativeTransportAndUnitActors': False,
        'missing': [
            'actual all-writer isolation and positive logical growth history',
            'actual final CPU scope for native activation/inspection transport clients',
            'launcher executable/cgroup continuity and waited-descendant CPU overlap evidence'],
    }


def stop_original(config, identity: Record, deadline: DeadlineGuard, *, query=None) -> Record:
    """Signal a pinned original unit only, and prove all descendants empty."""
    nonce=uuid.UUID(config.run_id).hex
    expected=Path('/sys/fs/cgroup')/('cfdr2'+nonce+'.slice')/('cfdjob'+nonce+'.service')/'supervisor'
    if Path(identity['cgroupPath'])!=expected or identity['unitName']!='cfdjob'+nonce+'.service':
        raise ContractError('OwnershipOrRecoveryUnknown','','Shared or foreign cgroup cannot be stopped')
    if query is None:
        raise ContractError('RuntimeBlocked', '', 'Owned stop requires the original accounted systemctl client')
    root = expected.parent
    deadline.remaining(time.monotonic())
    try:
        before = root.stat(follow_symlinks=False)
    except OSError as exc:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original cgroup cannot be inspected before stop') from exc
    deadline.remaining(time.monotonic())
    if not stat.S_ISDIR(before.st_mode):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original cgroup is not a directory')
    original_id = (before.st_dev, before.st_ino)

    def require_original_group() -> None:
        deadline.remaining(time.monotonic())
        try:
            current = root.stat(follow_symlinks=False)
        except OSError as exc:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original cgroup disappeared during stop') from exc
        deadline.remaining(time.monotonic())
        if not stat.S_ISDIR(current.st_mode) or (current.st_dev, current.st_ino) != original_id:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original cgroup replaced during stop')

    first = unit_identity(config, deadline, query=query)
    if any(first[k] != identity[k] for k in ('bootId', 'startTicks', 'pid', 'unitInvocationId', 'cgroupInode')):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original unit changed before owned stop')
    sent = []
    for signal in ('SIGTERM', 'SIGKILL'):
        require_original_group()
        argv = ['/usr/bin/systemctl', 'kill', '--kill-whom=all', '--signal=' + signal, identity['unitName']]
        query(argv)
        deadline.remaining(time.monotonic())
        require_original_group()
        code = 0
        sent.append({'signal': signal, 'exit': code})
        empty = True
        for group in chain((root,), root.rglob('*')):
            deadline.remaining(time.monotonic())
            if group.is_dir():
                processes = (group / 'cgroup.procs').read_text().split()
                deadline.remaining(time.monotonic())
                if processes:
                    empty = False
                    break
        require_original_group()
        if empty:
            from tools.cfd.task20_native_view import _counters
            events = _counters((root / 'cgroup.events').read_text(), 'cgroup.events', ('populated',))
            require_original_group()
            if events['populated'] not in ('0', '1'):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original cgroup populated state is invalid')
            if events['populated'] == '0':
                deadline.remaining(time.monotonic())
                return {'controlledEmpty': True, 'originalCgroupInode': before.st_ino, 'signals': sent}
    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original recursive cgroup not empty within cancellation deadline')


def _read_private_chunk(target: FdChannel) -> None:
    raw = os.read(target.read_fd, target.max_bytes + 1 - len(target.pending))
    if not raw:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private frame EOF/overflow')
    target.pending += raw
    if len(target.pending) > target.max_bytes and b'\n' not in target.pending[:target.max_bytes]:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private frame EOF/overflow')


def _advance_manager_frame_budget(used: int, limit: int, frame: Record) -> int:
    count = len(encoded(frame))
    cost = count if frame.get('event') == 'artifact_chunk' else 2 * count
    if frame.get('event') == 'artifact_chunk':
        from tools.cfd.task20_native_protocol import decode_export_chunk, is_native_log_export
        if is_native_log_export(frame.get('path')):
            cost += len(decode_export_chunk(frame))
    if used + cost > limit:
        raise ContractError('LogBudgetExceeded', '', 'Manager spool and transport share one grant')
    return used + cost


def enter_configured_manager(value: Record, binding: Record, package_root: Path) -> int:
    """Root orchestrates one non-root unit; it never enters execute_configured."""
    config = load_configuration(value, package_root)
    require_accounted_unit_clients(config)
    verify_dependencies(config)
    verify_loaded_closure(config)
    if binding['lease_s'] + config.stop_bound_s > value['budget']['cancelGrace_s']:
        raise ContractError('RuntimeBlocked', '', 'Original lease detection plus stop/proof does not fit cancellation grace')
    from tools.cfd.linux_job import installed_adapter
    installed_adapter(value,binding,package_root)
    scope = aggregate_scope(value)
    owner = Owner(value['jobId'], value['runId'], value['generation'], binding['nonce'])
    bootstrap = FdChannel(0, 1, Deadline(time.monotonic() + binding['lease_s'], 0))
    request = bootstrap.receive()
    closed(request, 'action jobId runId generation nonce sampleNonce logGrant')
    owner.require(request)
    if request['action'] != 'deadline_sample_request':
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original clock sample request required')
    grant = closed(request['logGrant'], 'manager_bytes native_bytes log_bytes')
    if (any(type(grant[k]) is not int or grant[k] < 0 for k in grant)
            or grant['manager_bytes'] + grant['native_bytes'] != grant['log_bytes']
            or grant['log_bytes'] != value['budget']['log_bytes']
            or grant['manager_bytes'] != config.manager_log_bytes):
        raise ContractError('RuntimeBlocked', '', 'Manager/native grant is not the one shared original log partition')
    sample = {'event': 'deadline_sample', **owner.frame(), 'sampleNonce': request['sampleNonce'],
              **clock_identity(), 'guestMonotonic_s': time.monotonic()}
    manager_logs = len(encoded(sample))
    if manager_logs > grant['manager_bytes']:
        raise ContractError('LogBudgetExceeded', '', 'Manager grant cannot cover its first control frame')
    bootstrap.send(sample)
    response = bootstrap.receive()
    closed(response, 'action jobId runId generation nonce sampleNonce guestDeadline_s')
    owner.require(response)
    if response['action'] != 'deadline_grant' or response['sampleNonce'] != request['sampleNonce']:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Clock grant is stale')
    deadline = Deadline(response['guestDeadline_s'], binding['stopSealReserve_s'])
    argv = unit_argv(config, dict(binding, _budget=value['budget']), deadline.remaining(time.monotonic()))
    channel = bootstrap
    channel.deadline = deadline
    channel.max_bytes = 1048576
    gate = ReadyGate(owner, deadline)
    runtime_deadline = TighteningDeadline(deadline)
    actual = None
    native_owner = None
    root_bound = False
    native_actors = []
    cancel_received = False
    host_channel_usable = True

    def tighten_cancel(proposed: Deadline, *, host_control: bool = True) -> None:
        nonlocal cancel_received
        if host_control:
            cancel_received = True
        gate.cancel_deadline = Deadline(min((gate.cancel_deadline or deadline).end, proposed.end), 0)
        runtime_deadline.shorten(gate.cancel_deadline)

    def observe_cancel() -> None:
        nonlocal cancel_received
        cancel_received = True
        if gate.cancel_deadline is None:
            tighten_cancel(deadline.cancel(time.monotonic(), value['budget']['cancelGrace_s']))

    def send_host(frame: Record, *, expires_at: float | None = None, pulse=None) -> None:
        nonlocal manager_logs, host_channel_usable
        if not host_channel_usable:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original manager control write has unresolved delivery')
        manager_logs = _advance_manager_frame_budget(manager_logs, grant['manager_bytes'], frame)
        original_deadline = channel.deadline
        if expires_at is not None:
            channel.deadline = Deadline(min(original_deadline.end, expires_at), 0)
        host_channel_usable = False
        try:
            if pulse is None:
                channel.send(frame)
            else:
                channel.send(frame, pulse=pulse)
            host_channel_usable = True
        finally:
            channel.deadline = original_deadline
    with bounded_launcher(argv, deadline, stop_deadline=lambda: gate.cancel_deadline) as child, ExitStack() as cleanup:
        startup_owned = False

        def preserve_unbound_unit(_exc_type, exc, _traceback) -> bool:
            if not startup_owned and (exc is None or isinstance(exc, Exception)):
                reason = 'Native unit identity and cleanup were not confirmed after launcher creation; preserve resources for reconciliation'
                if exc is not None:
                    reason += ': ' + type(exc).__name__ + ': ' + str(exc)
                raise ContractError('OwnershipOrRecoveryUnknown', '', reason) from exc
            return False

        cleanup.push(preserve_unbound_unit)
        activation = cleanup.enter_context(DirectChildWait4(child, binding['managerSha256'], runtime_deadline))
        native = FdChannel(child.stdout.fileno(), child.stdin.fileno(), deadline)
        native.max_bytes = 1048576
        stderr_open = True
        stderr_sequence = 0
        stderr_original = None
        stderr_cursor = None
        stderr_inodes: set[tuple[int, int]] = set()
        stderr_transaction_open = False
        stderr_pending_identity = None
        stderr_expected_ack = None
        native_log_pending = None
        native_log_sequence = 0
        pending_startup_frame = None

        def capture_stderr(raw: bytes, *, allow_root_binding: bool = False,
                           expected_origin_ack: Record | None = None,
                           expected_helper_ack: Record | None = None,
                           active: bool = False, native_control: bool = False,
                           cleanup_helper: bool = False) -> None:
            nonlocal manager_logs, stderr_sequence, stderr_original, stderr_cursor, stderr_inodes
            nonlocal stderr_transaction_open, stderr_pending_identity, stderr_expected_ack, pending_startup_frame
            if stderr_transaction_open:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original manager stderr transaction remains unresolved')
            stderr_transaction_open = True
            manager_logs += len(raw)
            if manager_logs > grant['manager_bytes']:
                raise ContractError('LogBudgetExceeded', '', 'One manager grant exhausted')
            identity = {'sequence': stderr_sequence + 1, 'bytes': len(raw), 'sha256': digest(raw)}
            stderr_pending_identity = identity

            def control(allow_ack: bool, expected_ack: Record) -> bool:
                nonlocal pending_startup_frame
                if active:
                    frame = receive_active_control()
                else:
                    cutoff = runtime_deadline if cleanup_helper else deadline
                    cutoff.remaining(time.monotonic())
                    original_deadline = channel.deadline
                    channel.deadline = Deadline(min(original_deadline.end, cutoff.end), 0)
                    try:
                        frame = channel.receive()
                    finally:
                        channel.deadline = original_deadline
                    cutoff.remaining(time.monotonic())
                owner.require(frame)
                action = frame.get('action')
                if active and action == 'native_log_precharge_ack':
                    accept_native_log_ack(frame)
                    return False
                if action in ('manager_log_precharge_ack', 'manager_log_commit_ack'):
                    keys = 'action jobId runId generation nonce sequence bytes sha256'
                    integers = ('sequence', 'bytes')
                    if action == 'manager_log_commit_ack':
                        keys += ' segmentIndex device inode spoolBytes'
                        integers += ('segmentIndex', 'device', 'inode', 'spoolBytes')
                    closed(frame, keys)
                    if (not allow_ack or any(type(frame[key]) is not int for key in integers)
                            or frame != expected_ack):
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Manager stderr acknowledgement differs or was replayed')
                    if active:
                        Deadline(active_cutoff(), 0).remaining(time.monotonic())
                    else:
                        (runtime_deadline if cleanup_helper else deadline).remaining(time.monotonic())
                    return True
                if active:
                    if action == 'lease':
                        closed(frame, 'action jobId runId generation nonce')
                        renew_lease()
                        if native_control:
                            send_native_active(frame)
                        return False
                    if action == 'cancel_deadline':
                        closed(frame, 'action jobId runId generation nonce guestDeadline_s')
                        proposed = Deadline(frame['guestDeadline_s'], 0)
                        tighten_cancel(proposed)
                    elif action == 'cancel':
                        closed(frame, 'action jobId runId generation nonce')
                        observe_cancel()
                    else:
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unexpected control during manager stderr acknowledgement')
                    if native_control:
                        send_native_active(frame)
                    raise ContractError('Cancelled', '', 'Cancellation observed before manager stderr commit')
                candidate = startup_control(frame, allow_root_binding=allow_root_binding,
                                            expected_origin_ack=expected_origin_ack,
                                            expected_helper_ack=expected_helper_ack,
                                            cleanup_helper=cleanup_helper)
                (gate.cancel_deadline or deadline).remaining(time.monotonic())
                if candidate is None:
                    return False
                if pending_startup_frame is not None:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Repeated startup control during manager stderr acknowledgement')
                pending_startup_frame = candidate
                return False

            def exchange(event: Record, expected_ack: Record) -> None:
                nonlocal stderr_expected_ack
                stderr_expected_ack = expected_ack
                send_host(event, expires_at=active_cutoff() if active else
                          runtime_deadline.end if cleanup_helper else None)
                while not control(True, expected_ack):
                    pass
                stderr_expected_ack = None
                while channel.pending or select.select([0], [], [], 0)[0]:
                    control(False, expected_ack)

            precharge = {'event': 'manager_log_precharge', **owner.frame(), **identity}
            precharge_ack = {'action': 'manager_log_precharge_ack', **owner.frame(), **identity}
            exchange(precharge, precharge_ack)
            write_deadline = (Deadline(active_cutoff(), 0) if active else
                              (runtime_deadline if cleanup_helper else deadline))
            write_deadline.remaining(time.monotonic())
            from tools.cfd.task20_manager import append_manager_stderr
            from tools.cfd.task20_helper_protocol import validate_spool_append
            local = append_manager_stderr(config, raw, write_deadline, previous=stderr_original)
            write_deadline.remaining(time.monotonic())
            while channel.pending or select.select([0], [], [], 0)[0]:
                control(False, precharge_ack)
            cursor, inodes = validate_spool_append(local, stderr_original, stderr_cursor,
                                                   stderr_inodes, config.file_bytes, len(raw))
            for part in local['segments']:
                commit = {'event': 'manager_log_commit', **owner.frame(), **identity, **part}
                acknowledgement = {'action': 'manager_log_commit_ack', **owner.frame(), **identity, **part}
                exchange(commit, acknowledgement)
            stderr_original, stderr_cursor, stderr_inodes = local, cursor, inodes
            stderr_sequence = identity['sequence']
            stderr_pending_identity = None
            stderr_transaction_open = False

        def startup_control(frame: Record, *, allow_root_binding: bool,
                            expected_origin_ack: Record | None = None,
                            expected_helper_ack: Record | None = None,
                            expected_cleanup_ack: Record | None = None,
                            cleanup_helper: bool = False) -> Record | None:
            nonlocal stderr_expected_ack
            owner.require(frame)
            if frame.get('action') == 'cancel_deadline':
                closed(frame, 'action jobId runId generation nonce guestDeadline_s')
                proposed = Deadline(frame['guestDeadline_s'], 0)
                tighten_cancel(proposed)
            elif frame.get('action') == 'cancel':
                closed(frame, 'action jobId runId generation nonce')
                observe_cancel()
            elif frame.get('action') == 'root_binding' and allow_root_binding:
                closed(frame, 'action jobId runId generation nonce rootBindingSha256')
                if (not isinstance(frame['rootBindingSha256'], str)
                        or re.fullmatch('[0-9a-f]{64}', frame['rootBindingSha256']) is None):
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original root binding hash is invalid')
                return frame
            elif frame.get('action') == 'seal_origin_precharge_ack' and expected_origin_ack is not None:
                closed(frame, 'action jobId runId generation nonce rootBindingSha256 bytes sha256')
                if type(frame['bytes']) is not int or frame != expected_origin_ack:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original seal precharge acknowledgement differs')
                return frame
            elif frame.get('action') in ('manager_helper_precharge_ack', 'manager_helper_commit_ack') and expected_helper_ack is not None:
                keys = 'action jobId runId generation nonce sequence stream bytes sha256'
                if frame['action'] == 'manager_helper_commit_ack':
                    keys += ' segmentIndex device inode spoolBytes'
                closed(frame, keys)
                integers = ('sequence', 'bytes') + (('segmentIndex', 'device', 'inode', 'spoolBytes')
                            if frame['action'] == 'manager_helper_commit_ack' else ())
                if any(type(frame[key]) is not int for key in integers) or frame != expected_helper_ack:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original helper acknowledgement differs')
                return frame
            elif (cleanup_helper and stderr_transaction_open
                  and frame.get('action') in ('manager_log_precharge_ack', 'manager_log_commit_ack')):
                keys = 'action jobId runId generation nonce sequence bytes sha256'
                integers = ('sequence', 'bytes')
                if frame['action'] == 'manager_log_commit_ack':
                    keys += ' segmentIndex device inode spoolBytes'
                    integers += ('segmentIndex', 'device', 'inode', 'spoolBytes')
                closed(frame, keys)
                if (stderr_expected_ack is None or any(type(frame[key]) is not int for key in integers)
                        or frame != stderr_expected_ack):
                    raise ContractError('OwnershipOrRecoveryUnknown', '',
                        'Late manager stderr acknowledgement differs or was replayed')
                stderr_expected_ack = None
                return None
            elif frame.get('action') == 'manager_cleanup_begin_ack' and expected_cleanup_ack is not None:
                closed(frame, 'action jobId runId generation nonce guestDeadline_s stderrPrecharge')
                from tools.cfd.task20_helper_protocol import require_stderr_precharge
                require_stderr_precharge(frame['stderrPrecharge'], expected_cleanup_ack['stderrPrecharge'])
                if (type(frame['guestDeadline_s']) is not type(expected_cleanup_ack['guestDeadline_s'])
                        or frame['guestDeadline_s'] != expected_cleanup_ack['guestDeadline_s']):
                    raise ContractError('OwnershipOrRecoveryUnknown', '',
                        'Suspended stderr cleanup acknowledgement changed its deadline')
                if stderr_expected_ack is not None:
                    raise ContractError('OwnershipOrRecoveryUnknown', '',
                        'Original stderr acknowledgement was not observed before cleanup confirmation')
                return frame
            else:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unexpected control before native ready')
            if cleanup_helper:
                return None
            raise ContractError('Cancelled', '', 'Cancellation observed before native ready')

        def receive_startup_control(*, allow_root_binding: bool = False,
                                    expected_origin_ack: Record | None = None,
                                    expected_helper_ack: Record | None = None,
                                    cleanup_helper: bool = False) -> Record:
            nonlocal stderr_open, pending_startup_frame
            while True:
                cutoff = runtime_deadline if cleanup_helper else deadline
                cutoff.remaining(time.monotonic())
                if pending_startup_frame is not None:
                    frame, pending_startup_frame = pending_startup_frame, None
                    return frame
                if b'\n' in channel.pending:
                    original_deadline = channel.deadline
                    channel.deadline = Deadline(min(original_deadline.end, cutoff.end), 0)
                    try:
                        frame = channel.receive()
                    finally:
                        channel.deadline = original_deadline
                    cutoff.remaining(time.monotonic())
                    return frame
                reads = [0] + ([child.stderr.fileno()] if stderr_open and
                               not (cleanup_helper and stderr_transaction_open) else [])
                ready_fds = select.select(reads, [], [], cutoff.remaining(time.monotonic()))[0]
                if not ready_fds:
                    raise ContractError('BlockBudgetExceeded', '', 'Native readiness exceeded original deadline')
                if 0 in ready_fds:
                    _read_private_chunk(channel)
                    continue
                if (stderr_open and not (cleanup_helper and stderr_transaction_open)
                        and child.stderr.fileno() in ready_fds):
                    raw = os.read(child.stderr.fileno(), 32768)
                    if raw:
                        capture_stderr(raw, allow_root_binding=allow_root_binding,
                                       expected_origin_ack=expected_origin_ack,
                                       expected_helper_ack=expected_helper_ack,
                                       cleanup_helper=cleanup_helper)
                    else:
                        stderr_open = False

        def reject_pending_startup_control() -> None:
            while pending_startup_frame is not None or channel.pending or select.select([0], [], [], 0)[0]:
                startup_control(receive_startup_control(), allow_root_binding=False)

        helper_client = None
        helper_cleanup = False
        cleanup_marker_sent = False

        def announce_cleanup() -> None:
            nonlocal cleanup_marker_sent
            if cleanup_marker_sent:
                return
            if not cancel_received or gate.cancel_deadline is None:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original host cancellation was not observed')
            if native_log_pending is not None:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original native log precharge remains unresolved')
            if helper_client is not None and not helper_client.usable:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original helper transaction remains unresolved')
            marker = {'event': 'manager_cleanup_begin', **owner.frame(),
                      'guestDeadline_s': runtime_deadline.end}
            if stderr_transaction_open:
                if stderr_pending_identity is None:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original stderr precharge identity is unavailable')
                marker['stderrPrecharge'] = dict(stderr_pending_identity)
            send_host(marker, expires_at=runtime_deadline.end)
            if stderr_transaction_open:
                expected = {'action': 'manager_cleanup_begin_ack', **owner.frame(),
                            'guestDeadline_s': marker['guestDeadline_s'],
                            'stderrPrecharge': marker['stderrPrecharge']}
                while True:
                    frame = receive_startup_control(cleanup_helper=True)
                    candidate = startup_control(frame, allow_root_binding=False,
                                                expected_cleanup_ack=expected, cleanup_helper=True)
                    if candidate is not None:
                        helper_control_pulse(None, runtime_deadline)
                        break
            cleanup_marker_sent = True

        def helper_control_pulse(expected: Record | None, helper_end: DeadlineGuard) -> None:
            nonlocal pending_startup_frame
            while True:
                cutoff = helper_end
                cutoff.remaining(time.monotonic())
                if b'\n' not in channel.pending:
                    if not select.select([0], [], [], 0)[0]:
                        return
                    _read_private_chunk(channel)
                    cutoff.remaining(time.monotonic())
                    if b'\n' not in channel.pending:
                        continue
                frame = channel.receive()
                candidate = startup_control(frame, allow_root_binding=False,
                                            expected_helper_ack=expected, cleanup_helper=helper_cleanup)
                if candidate is not None:
                    if pending_startup_frame is not None:
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Repeated helper acknowledgement')
                    pending_startup_frame = candidate

        def helper_exchange(frame: Record, expected: Record, helper_end: DeadlineGuard) -> Record:
            nonlocal manager_logs
            if frame['event'] == 'manager_helper_precharge':
                manager_logs += frame['bytes']
                if manager_logs > grant['manager_bytes']:
                    raise ContractError('LogBudgetExceeded', '', 'Helper original exceeds the one manager grant')
            cutoff = helper_end
            send_host(frame, expires_at=cutoff.end,
                      pulse=lambda: helper_control_pulse(expected, helper_end))
            while True:
                received = receive_startup_control(expected_helper_ack=expected,
                                                   cleanup_helper=helper_cleanup)
                candidate = startup_control(received, allow_root_binding=False,
                                            expected_helper_ack=expected, cleanup_helper=helper_cleanup)
                if candidate is not None:
                    helper_control_pulse(None, helper_end)
                    return candidate

        def query_for(helper_end: DeadlineGuard, *, cleanup_helper: bool = False):
            def query(args: list[str]) -> bytes:
                nonlocal helper_client, helper_cleanup, stderr_open
                from tools.cfd.task20_helper_protocol import HelperSpoolClient, validate_helper_argv
                from tools.cfd.task20_initialization import run_helper
                from tools.cfd.task20_manager import append_manager_helper
                validate_helper_argv(owner, args)
                helper = config.manager_helper
                if helper is None:
                    raise ContractError('RuntimeBlocked', '', 'Original manager helper pin is missing')
                program = {'path': helper.path, 'resolved': helper.resolved,
                           'bytes': helper.size, 'sha256': helper.sha256}
                if helper_client is None:
                    helper_client = HelperSpoolClient(owner, helper_exchange,
                        lambda stream, raw, end, previous: append_manager_helper(
                            config, stream, raw, end, previous=previous), config.file_bytes)
                if helper_cleanup:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Nested helper client is unavailable')
                helper_cleanup = cleanup_helper
                runtime_deadline.shorten(Deadline(helper_end.end, 0))

                def pulse() -> None:
                    nonlocal stderr_open
                    helper_control_pulse(None, runtime_deadline)
                    while (stderr_open and not (helper_cleanup and stderr_transaction_open)
                           and select.select([child.stderr.fileno()], [], [], 0)[0]):
                        raw = os.read(child.stderr.fileno(), 32768)
                        if raw:
                            capture_stderr(raw, cleanup_helper=helper_cleanup)
                        else:
                            stderr_open = False
                        helper_control_pulse(None, runtime_deadline)

                def begin_helper_cleanup() -> None:
                    nonlocal helper_cleanup
                    if not cancel_received or not host_channel_usable or not helper_client.usable:
                        raise ContractError('OwnershipOrRecoveryUnknown', '',
                            'Interrupted helper or host transaction cannot be resumed')
                    helper_cleanup = True
                    announce_cleanup()

                try:
                    return run_helper(args, helper_client, runtime_deadline, program=program, pulse=pulse,
                                      stop_deadline=lambda: gate.cancel_deadline,
                                      cancel_cleanup=begin_helper_cleanup)
                finally:
                    helper_cleanup = False
            return query

        def receive_hello() -> Record:
            nonlocal stderr_open
            stdout_fd, stderr_fd = child.stdout.fileno(), child.stderr.fileno()
            while True:
                deadline.remaining(time.monotonic())
                if b'\n' in channel.pending:
                    startup_control(channel.receive(), allow_root_binding=False)
                hello_complete = b'\n' in native.pending
                if hello_complete and not channel.pending and not select.select([0], [], [], 0)[0]:
                    return native.receive()
                reads = [0] + ([] if hello_complete else [stdout_fd]) + ([stderr_fd] if stderr_open else [])
                ready_fds = select.select(reads, [], [], deadline.remaining(time.monotonic()))[0]
                if not ready_fds:
                    raise ContractError('BlockBudgetExceeded', '', 'Native HELLO exceeded original deadline')
                if 0 in ready_fds:
                    _read_private_chunk(channel)
                    continue
                if stderr_open and stderr_fd in ready_fds:
                    raw = os.read(stderr_fd, 32768)
                    if raw:
                        capture_stderr(raw)
                    else:
                        stderr_open = False
                if stdout_fd in ready_fds:
                    _read_private_chunk(native)

        first = receive_hello()
        actual = unit_identity(config, deadline, query=query_for(deadline))
        actual['storageRegistration']=binding['storage']
        gate.accept_hello(first, actual)
        finished_record = None
        finished_drained = False
        cleanup_started = False

        def stop_if_owned() -> None:
            nonlocal cleanup_started
            if cleanup_started:
                return
            cleanup_started = True
            try:
                if activation.poll() is None or not finished_drained:
                    stop_deadline = gate.cancel_deadline or Deadline(min(deadline.end, time.monotonic() + value['budget']['cancelGrace_s']), 0)
                    tighten_cancel(stop_deadline, host_control=False)
                    if cancel_received:
                        announce_cleanup()
                    stop_original(config, actual, runtime_deadline,
                                  query=query_for(runtime_deadline, cleanup_helper=True))
                    activation.wait(timeout=runtime_deadline.remaining(time.monotonic()))
            except (ContractError, OSError, subprocess.SubprocessError) as exc:
                if isinstance(exc, ContractError) and exc.code == 'OwnershipOrRecoveryUnknown':
                    raise
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                    'Original unit stop/empty and launcher wait4 were not confirmed: ' + str(exc)) from exc

        cleanup.callback(stop_if_owned)
        startup_owned = True
        ready = gate.ownership_ready(handover_root(config, actual, deadline, query=query_for(deadline)), time.monotonic())
        ready['logGrant'] = grant
        send_host({'event': 'ownership_ready', **owner.frame(), 'nativeOwner': actual, 'guestDeadline_s': deadline.end})
        # The native controller remains at HELLO. Root binding and its protected
        # original record must exist before readiness permits any payload write.
        root_frame = startup_control(receive_startup_control(allow_root_binding=True), allow_root_binding=True)
        reject_pending_startup_control()
        initial_owner = {'event': 'owner', **owner.frame(), **{k: actual[k] for k in
            ('uid', 'sessionId', 'pid', 'startTicks', 'pgid', 'bootId', 'cgroupPath', 'cgroupInode', 'unitName', 'unitInvocationId')},
            'storage': binding['storage'], 'confinement': {'phase': 'actual-kernel-HELLO-before-first-native-write'}}
        from tools.cfd.task20_manager import seal_origin_bytes, persist_seal_origin
        origin = seal_origin_bytes(config, value, binding, initial_owner, root_frame['rootBindingSha256'],
                                   deadline, query=query_for(deadline))
        manager_logs += len(origin)
        if manager_logs > grant['manager_bytes']:
            raise ContractError('LogBudgetExceeded', '', 'Original seal record exceeds same manager grant')
        origin_identity = {'rootBindingSha256': root_frame['rootBindingSha256'],
                           'bytes': len(origin), 'sha256': digest(origin)}
        send_host({'event': 'seal_origin_precharge', **owner.frame(), **origin_identity})
        expected_origin_ack = {'action': 'seal_origin_precharge_ack', **owner.frame(), **origin_identity}
        startup_control(receive_startup_control(expected_origin_ack=expected_origin_ack),
                        allow_root_binding=False, expected_origin_ack=expected_origin_ack)
        reject_pending_startup_control()
        written = persist_seal_origin(config, value, binding, initial_owner, root_frame['rootBindingSha256'],
                                      deadline, precharged_origin=origin, query=query_for(deadline))
        if type(written) is not int or written != len(origin):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Persisted seal origin differs from precharge')
        root_bound = True
        reject_pending_startup_control()
        native.send(ready)
        send_host({'event': 'root_binding_saved', **owner.frame(), 'rootBindingSha256': root_frame['rootBindingSha256'],
                   'originBytes': len(origin), 'originSha256': digest(origin)})
        last_lease = time.monotonic()
        exit_code = 8

        def active_cutoff() -> float:
            return min((gate.cancel_deadline or deadline).end, last_lease + binding['lease_s'])

        def renew_lease() -> None:
            nonlocal last_lease
            now = time.monotonic()
            Deadline(active_cutoff(), 0).remaining(now)
            last_lease = now

        def receive_active_control() -> Record:
            cutoff = Deadline(active_cutoff(), 0)
            cutoff.remaining(time.monotonic())
            original_deadline = channel.deadline
            channel.deadline = Deadline(min(original_deadline.end, cutoff.end), 0)
            try:
                frame = channel.receive()
            finally:
                channel.deadline = original_deadline
            cutoff.remaining(time.monotonic())
            return frame

        def payload_precharge_control(frame: Record, expected_ack: Record | None) -> bool:
            owner.require(frame)
            action = frame.get('action')
            if action == 'lease':
                closed(frame, 'action jobId runId generation nonce')
                renew_lease()
                return False
            if action == 'payload_exit_precharge_ack' and expected_ack is not None:
                closed(frame, 'action jobId runId generation nonce rootBindingSha256 bytes sha256')
                if type(frame['bytes']) is not int or frame != expected_ack:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native payload precharge acknowledgement differs')
                Deadline(active_cutoff(), 0).remaining(time.monotonic())
                return True
            if action == 'cancel_deadline':
                closed(frame, 'action jobId runId generation nonce guestDeadline_s')
                proposed = Deadline(frame['guestDeadline_s'], 0)
                tighten_cancel(proposed)
                raise ContractError('Cancelled', '', 'Cancellation observed before native payload commit')
            if action == 'cancel':
                closed(frame, 'action jobId runId generation nonce')
                observe_cancel()
                raise ContractError('Cancelled', '', 'Cancellation observed before native payload commit')
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unexpected native payload precharge action')

        def drain_payload_control() -> None:
            while channel.pending or select.select([0], [], [], 0)[0]:
                payload_precharge_control(receive_active_control(), None)
            Deadline(active_cutoff(), 0).remaining(time.monotonic())

        def send_native_active(frame: Record) -> None:
            original_deadline = native.deadline
            native.deadline = Deadline(min(original_deadline.end, active_cutoff()), 0)
            try:
                if frame.get('action') in ('cancel_deadline', 'cancel'):
                    now = time.monotonic()
                    remaining = native.deadline.remaining(now)
                    native.deadline = Deadline(now + min(.05, remaining / 4), 0)
                    try:
                        native.send(frame)
                    except ContractError as exc:
                        if exc.code == 'BlockBudgetExceeded':
                            raise ContractError('OwnershipOrRecoveryUnknown', '',
                                'Native cancellation delivery is unconfirmed; preserve time for original stop') from exc
                        raise
                else:
                    native.send(frame)
            finally:
                native.deadline = original_deadline

        def accept_native_log_ack(frame: Record) -> None:
            nonlocal native_log_pending, native_log_sequence
            from tools.cfd.task20_native_protocol import native_log_ack
            owner.require(frame)
            closed(frame, 'action jobId runId generation nonce sequence stream bytes sha256')
            if (native_log_pending is None or frame != native_log_ack(owner, native_log_pending)
                    or type(frame['sequence']) is not int or type(frame['bytes']) is not int):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log precharge ACK differs or was replayed')
            Deadline(active_cutoff(), 0).remaining(time.monotonic())
            send_native_active(frame)
            native_log_sequence += 1
            native_log_pending = None

        def drain_finished_launcher() -> None:
            nonlocal stderr_open
            child.stdin.close()
            if native.pending:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native bytes followed its finish frame')
            stdout_open = True
            while True:
                if activation.poll() is not None and not stdout_open and not stderr_open:
                    return
                now = time.monotonic()
                cutoff = gate.cancel_deadline or deadline
                cutoff.remaining(now)
                if now - last_lease >= binding['lease_s']:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Host lease lost during launcher tail')
                read_fds = [0]
                if stdout_open:
                    read_fds.append(child.stdout.fileno())
                if stderr_open:
                    read_fds.append(child.stderr.fileno())
                buffered = b'\n' in channel.pending
                timeout = 0 if buffered else min(.05, cutoff.remaining(now),
                                                  binding['lease_s'] - (now - last_lease))
                ready_fds = set(select.select(read_fds, [], [], timeout)[0])
                if buffered:
                    ready_fds.add(0)
                if 0 in ready_fds and b'\n' not in channel.pending:
                    _read_private_chunk(channel)
                    if b'\n' not in channel.pending:
                        ready_fds.remove(0)
                if 0 in ready_fds:
                    original_deadline = channel.deadline
                    channel.deadline = Deadline(min(original_deadline.end, cutoff.end,
                                                    last_lease + binding['lease_s']), 0)
                    try:
                        frame = channel.receive()
                    finally:
                        channel.deadline = original_deadline
                    owner.require(frame)
                    match frame.get('action'):
                        case 'lease':
                            closed(frame, 'action jobId runId generation nonce')
                            renew_lease()
                        case 'cancel_deadline':
                            closed(frame, 'action jobId runId generation nonce guestDeadline_s')
                            proposed = Deadline(frame['guestDeadline_s'], 0)
                            tighten_cancel(proposed)
                            raise ContractError('Cancelled', '', 'Cancellation observed during launcher tail')
                        case 'cancel':
                            closed(frame, 'action jobId runId generation nonce')
                            observe_cancel()
                            raise ContractError('Cancelled', '', 'Cancellation observed during launcher tail')
                        case unsupported:
                            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unexpected launcher tail action: ' + str(unsupported))
                if stdout_open and child.stdout.fileno() in ready_fds:
                    if os.read(child.stdout.fileno(), 32768):
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native bytes followed its finish frame')
                    stdout_open = False
                if stderr_open and child.stderr.fileno() in ready_fds:
                    raw = os.read(child.stderr.fileno(), 32768)
                    if raw:
                        capture_stderr(raw, active=True)
                    else:
                        stderr_open = False

        try:
            # A reaped launcher can still leave unread frames in its pipe.
            while (activation.poll() is None or b'\n' in native.pending
                   or select.select([child.stdout.fileno()], [], [], 0)[0]):
                now = time.monotonic()
                cutoff = gate.cancel_deadline or deadline
                cutoff.remaining(now)
                if now - last_lease >= binding['lease_s']:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Host lease lost; no new native phase')
                buffered = ([0] if b'\n' in channel.pending else []) + ([child.stdout.fileno()] if b'\n' in native.pending else [])
                read_fds = [0, child.stdout.fileno()]
                if stderr_open:
                    read_fds.append(child.stderr.fileno())
                ready_fds = select.select(read_fds, [], [],
                                         0 if buffered else min(cutoff.remaining(now), binding['lease_s'] - (now - last_lease)))[0]
                ready_fds = set(ready_fds) | set(buffered)
                if 0 in ready_fds and b'\n' not in channel.pending:
                    _read_private_chunk(channel)
                    if b'\n' not in channel.pending:
                        ready_fds.remove(0)
                if 0 in ready_fds:
                    frame = channel.receive()
                    owner.require(frame)
                    match frame.get('action'):
                        case 'cancel_deadline':
                            closed(frame, 'action jobId runId generation nonce guestDeadline_s')
                            proposed = Deadline(frame['guestDeadline_s'], 0)
                            tighten_cancel(proposed)
                            send_native_active(frame)
                            raise ContractError('Cancelled', '', 'Cancellation deadline observed; begin original stop')
                        case 'cancel':
                            closed(frame, 'action jobId runId generation nonce')
                            observe_cancel()
                            send_native_active(frame)
                            raise ContractError('Cancelled', '', 'Cancellation observed; begin original stop')
                        case 'lease':
                            closed(frame, 'action jobId runId generation nonce')
                            renew_lease()
                            send_native_active(frame)
                        case 'native_log_precharge_ack':
                            accept_native_log_ack(frame)
                        case 'root_binding':
                            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original root binding cannot be replayed')
                        case unsupported:
                            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unexpected host action: ' + str(unsupported))
                if child.stdout.fileno() in ready_fds and b'\n' not in native.pending:
                    _read_private_chunk(native)
                    if b'\n' not in native.pending:
                        ready_fds.remove(child.stdout.fileno())
                if child.stdout.fileno() in ready_fds:
                    event = native.receive()
                    if native_log_pending is not None:
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native event preceded its original log acknowledgement')
                    if event.get('event') == 'owner':
                        owner.require(event)
                        if native_owner is not None:
                            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original native owner frame replay')
                        if any(type(event[k]) is not type(actual[k]) or event[k] != actual[k] for k in
                               ('pid', 'startTicks', 'uid', 'bootId', 'cgroupPath', 'cgroupInode', 'unitInvocationId')):
                            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native owner differs from actual manager/kernel observation')
                        native_owner = event
                    if event.get('event') == 'stage_started':
                        if native_owner is None:
                            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native stage preceded original owner')
                        native_actors.append({**event, 'bootId': actual['bootId'],
                            'uid': actual['uid'], 'cgroupPath': actual['cgroupPath'],
                            'unitInvocationId': actual['unitInvocationId']})
                    if event.get('event') == 'log_precharge':
                        if (native_owner is None or
                                (event.get('stream') != 'native.events.jsonl' and not native_actors)):
                            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log precharge preceded its original stage')
                        from tools.cfd.task20_native_protocol import native_log_identity
                        native_log_pending = native_log_identity(event, owner, native_log_sequence + 1,
                                                                 native_actors[-1]['name'] if native_actors else '')
                    if event.get('event') == 'solver_slot_reserved':
                        slot = gate.reserve_solver(time.monotonic(), value['budget']['solverWall_s'], lambda _: None)
                        if event['guestDeadline_s'] > slot['guestDeadline_s']:
                            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native solver deadline exceeds original manager budget')
                        send_native_active({'action': 'solver_deadline_ack', **owner.frame(), 'guestDeadline_s': event['guestDeadline_s']})
                    if event.get('event') == 'finished':
                        if native_owner is None or type(event.get('contractExit')) is not int:
                            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native finish lacks original owner or integer exit')
                        exit_code = event['contractExit']
                        finished_record = event
                    if event.get('event') == 'finished':
                        drain_finished_launcher()
                        finished_drained = True
                        send_host(event, expires_at=min((gate.cancel_deadline or deadline).end,
                                                        last_lease + binding['lease_s']))
                        break
                    send_host(event, expires_at=active_cutoff())
                if stderr_open and child.stderr.fileno() in ready_fds:
                    raw = os.read(child.stderr.fileno(), 32768)
                    if not raw:
                        stderr_open = False
                    if raw:
                        capture_stderr(raw, active=True, native_control=True)
            if finished_record is None:
                child.stdin.close()
            activation.wait(timeout=deadline.remaining(time.monotonic()))
            if aggregate_scope(value) != scope:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Aggregate owned resource identity changed')
            if root_bound:
                from tools.cfd.task20_manager import persist_payload_exit
                from tools.cfd.linux_job import process_identity
                manager = process_identity(os.getpid())
                body = {'jobId': value['jobId'], 'runId': value['runId'], 'generation': value['generation'],
                    'nonce': binding['nonce'], 'nativeActors': native_actors,
                    'nativeOwner': native_owner or initial_owner, 'nativeUnitWaitExit': child.returncode,
                    'manager': {'pid': manager.pid, 'startTicks': manager.start_ticks, 'bootId': manager.boot_id,
                                'uid': manager.uid, 'cgroupPath': manager.cgroup_path},
                    'nativeLauncherWait4': activation.receipt(),
                    'managerExitPending': True, 'runFinal': False}
                if finished_record:
                    cpu_scope = finished_record.get('cpuScope')
                    body['scopeCoverage'] = transport_scope_coverage(native_actors, cpu_scope)
                raw = encoded(body)
                count, payload_hash = len(raw), digest(raw)
                manager_logs += count
                if manager_logs > grant['manager_bytes']:
                    raise ContractError('LogBudgetExceeded', '', 'Final native payload original exceeds original grant')
                payload_identity = {'rootBindingSha256': root_frame['rootBindingSha256'],
                                    'bytes': count, 'sha256': payload_hash}
                send_host({'event': 'payload_exit_precharge', **owner.frame(), **payload_identity},
                          expires_at=active_cutoff())
                expected_ack = {'action': 'payload_exit_precharge_ack', **owner.frame(), **payload_identity}
                while not payload_precharge_control(receive_active_control(), expected_ack):
                    pass
                drain_payload_control()
                written = persist_payload_exit(config, body, Deadline(active_cutoff(), 0),
                                               precharged_payload=raw)
                if type(written) is not int or written != count:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Persisted native payload differs from precharge')
                drain_payload_control()
                if finished_record is not None:
                    send_host({'event': 'manager_finished', **owner.frame(),
                               'nativeUnitWaitExit': child.returncode, 'managerContractExit': exit_code,
                               'payloadExitBytes': count, 'payloadExitSha256': payload_hash},
                              expires_at=active_cutoff())
                    while True:
                        cutoff = Deadline(active_cutoff(), 0)
                        cutoff.remaining(time.monotonic())
                        original_deadline = channel.deadline
                        channel.deadline = Deadline(min(original_deadline.end, cutoff.end), 0)
                        try:
                            frame = channel.receive()
                        finally:
                            channel.deadline = original_deadline
                        cutoff.remaining(time.monotonic())
                        owner.require(frame)
                        action = frame.get('action')
                        if action == 'lease':
                            closed(frame, 'action jobId runId generation nonce')
                            renew_lease()
                        elif action == 'manager_finish_ack':
                            closed(frame, 'action jobId runId generation nonce payloadExitBytes payloadExitSha256')
                            if (type(frame['payloadExitBytes']) is not int or frame['payloadExitBytes'] != count
                                    or frame['payloadExitSha256'] != payload_hash):
                                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Manager finish acknowledgement differs from payload precharge')
                            cutoff.remaining(time.monotonic())
                            break
                        elif action == 'cancel_deadline':
                            closed(frame, 'action jobId runId generation nonce guestDeadline_s')
                            proposed = Deadline(frame['guestDeadline_s'], 0)
                            tighten_cancel(proposed)
                        elif action == 'cancel':
                            closed(frame, 'action jobId runId generation nonce')
                            observe_cancel()
                            raise ContractError('Cancelled', '', 'Cancellation observed before manager finish acknowledgement')
                        else:
                            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unexpected manager finish acknowledgement action')
            return exit_code if child.returncode == 0 else 8
        finally:
            stop_if_owned()
