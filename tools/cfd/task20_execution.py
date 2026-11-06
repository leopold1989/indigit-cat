"""Bounded root-manager phase over existing private stdio and owned resources."""
from __future__ import annotations

from contextlib import ExitStack
import os
from pathlib import Path
import select
import subprocess
import time
import uuid

from tools.cfd.contracts import ContractError, Record, closed, digest, encoded
from tools.cfd.task20_configuration import load_configuration, unit_argv, verify_dependencies, verify_loaded_closure
from tools.cfd.task20_manager import handover_root, unit_identity
from tools.cfd.task20_protocol import Deadline, FdChannel, Owner, ReadyGate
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


def stop_original(config, identity: Record, deadline: Deadline, *, query=None) -> Record:
    """Signal a pinned original unit only, and prove all descendants empty."""
    nonce=uuid.UUID(config.run_id).hex
    expected=Path('/sys/fs/cgroup')/('cfdr2'+nonce+'.slice')/('cfdjob'+nonce+'.service')/'supervisor'
    if Path(identity['cgroupPath'])!=expected or identity['unitName']!='cfdjob'+nonce+'.service':
        raise ContractError('OwnershipOrRecoveryUnknown','','Shared or foreign cgroup cannot be stopped')
    root = expected.parent
    before_inode = root.stat().st_ino
    first = unit_identity(config, deadline, query=query)
    if any(first[k] != identity[k] for k in ('bootId', 'startTicks', 'pid', 'unitInvocationId', 'cgroupInode')):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original unit changed before owned stop')
    sent = []
    for signal in ('SIGTERM', 'SIGKILL'):
        deadline.remaining(time.monotonic())
        if root.stat().st_ino != before_inode:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original cgroup replaced before stop')
        argv = ['/usr/bin/systemctl', 'kill', '--kill-whom=all', '--signal=' + signal, identity['unitName']]
        if query is None:
            result = subprocess.run(argv, capture_output=True, timeout=deadline.remaining(time.monotonic()), check=True)
            code = result.returncode
        else:
            query(argv)
            code = 0
        sent.append({'signal': signal, 'exit': code})
        if not any((group / 'cgroup.procs').read_text().split() for group in (root, *root.rglob('*')) if group.is_dir()):
            events = dict(line.split() for line in (root / 'cgroup.events').read_text().splitlines())
            if events.get('populated') == '0':
                return {'controlledEmpty': True, 'originalCgroupInode': before_inode, 'signals': sent}
    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original recursive cgroup not empty within cancellation deadline')


def _read_private_chunk(target: FdChannel) -> None:
    raw = os.read(target.read_fd, target.max_bytes + 1 - len(target.pending))
    if not raw:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private frame EOF/overflow')
    target.pending += raw
    if len(target.pending) > target.max_bytes and b'\n' not in target.pending[:target.max_bytes]:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private frame EOF/overflow')


def enter_configured_manager(value: Record, binding: Record, package_root: Path) -> int:
    """Root orchestrates one non-root unit; it never enters execute_configured."""
    config = load_configuration(value, package_root)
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
    actual = None
    native_owner = None
    root_bound = False
    native_actors = []
    def send_host(frame: Record, *, expires_at: float | None = None) -> None:
        nonlocal manager_logs
        count = len(encoded(frame))
        if manager_logs + count > grant['manager_bytes']:
            raise ContractError('LogBudgetExceeded', '', 'Manager spool and transport share one grant')
        manager_logs += count
        original_deadline = channel.deadline
        if expires_at is not None:
            channel.deadline = Deadline(min(original_deadline.end, expires_at), 0)
        try:
            channel.send(frame)
        finally:
            channel.deadline = original_deadline
    with bounded_launcher(argv, deadline, stop_deadline=lambda: gate.cancel_deadline) as child, \
            DirectChildWait4(child, binding['managerSha256'], deadline) as activation, ExitStack() as cleanup:
        native = FdChannel(child.stdout.fileno(), child.stdin.fileno(), deadline)
        native.max_bytes = 1048576
        stderr_open = True

        def capture_stderr(raw: bytes, *, expires_at: float | None = None) -> None:
            nonlocal manager_logs
            manager_logs += len(raw)
            if manager_logs > grant['manager_bytes']:
                raise ContractError('LogBudgetExceeded', '', 'One manager grant exhausted')
            send_host({'event': 'manager_log_precharge', **owner.frame(), 'bytes': len(raw)},
                      expires_at=expires_at)
            path = Path(config.parent) / 'manager.stderr'
            with path.open('ab') as stream:
                if stream.write(raw) != len(raw):
                    raise OSError('Short manager spool write')
                stream.flush()
                os.fsync(stream.fileno())

        def startup_control(frame: Record, *, allow_root_binding: bool) -> Record:
            owner.require(frame)
            if frame.get('action') == 'cancel_deadline':
                closed(frame, 'action jobId runId generation nonce guestDeadline_s')
                proposed = Deadline(frame['guestDeadline_s'], 0)
                gate.cancel_deadline = Deadline(min(deadline.end, proposed.end), 0)
            elif frame.get('action') == 'cancel':
                closed(frame, 'action jobId runId generation nonce')
                gate.cancel_deadline = deadline.cancel(time.monotonic(), value['budget']['cancelGrace_s'])
            elif frame.get('action') == 'root_binding' and allow_root_binding:
                return closed(frame, 'action jobId runId generation nonce rootBindingSha256')
            else:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unexpected control before native ready')
            raise ContractError('Cancelled', '', 'Cancellation observed before native ready')

        def receive_startup_control() -> Record:
            nonlocal stderr_open
            while b'\n' not in channel.pending:
                reads = [0] + ([child.stderr.fileno()] if stderr_open else [])
                ready_fds = select.select(reads, [], [], deadline.remaining(time.monotonic()))[0]
                if not ready_fds:
                    raise ContractError('BlockBudgetExceeded', '', 'Native readiness exceeded original deadline')
                if 0 in ready_fds:
                    _read_private_chunk(channel)
                    continue
                if stderr_open and child.stderr.fileno() in ready_fds:
                    raw = os.read(child.stderr.fileno(), 32768)
                    if raw:
                        capture_stderr(raw)
                    else:
                        stderr_open = False
            deadline.remaining(time.monotonic())
            return channel.receive()

        def reject_pending_startup_control() -> None:
            while channel.pending or select.select([0], [], [], 0)[0]:
                startup_control(receive_startup_control(), allow_root_binding=False)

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
        actual = unit_identity(config, deadline)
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
            if activation.poll() is None or not finished_drained:
                stop_deadline = gate.cancel_deadline or Deadline(min(deadline.end, time.monotonic() + value['budget']['cancelGrace_s']), 0)
                gate.cancel_deadline = stop_deadline
                stop_original(config, actual, stop_deadline)
                activation.wait(timeout=stop_deadline.remaining(time.monotonic()))

        cleanup.callback(stop_if_owned)
        ready = gate.ownership_ready(handover_root(config, actual, deadline), time.monotonic())
        ready['logGrant'] = grant
        send_host({'event': 'ownership_ready', **owner.frame(), 'nativeOwner': actual, 'guestDeadline_s': deadline.end})
        # The native controller remains at HELLO. Root binding and its protected
        # original record must exist before readiness permits any payload write.
        root_frame = startup_control(receive_startup_control(), allow_root_binding=True)
        reject_pending_startup_control()
        initial_owner = {'event': 'owner', **owner.frame(), **{k: actual[k] for k in
            ('uid', 'sessionId', 'pid', 'startTicks', 'pgid', 'bootId', 'cgroupPath', 'cgroupInode', 'unitName', 'unitInvocationId')},
            'storage': binding['storage'], 'confinement': {'phase': 'actual-kernel-HELLO-before-first-native-write'}}
        from tools.cfd.task20_manager import seal_origin_bytes, persist_seal_origin
        origin = seal_origin_bytes(config, value, binding, initial_owner, root_frame['rootBindingSha256'], deadline)
        manager_logs += len(origin)
        if manager_logs > grant['manager_bytes']:
            raise ContractError('LogBudgetExceeded', '', 'Original seal record exceeds same manager grant')
        send_host({'event': 'manager_log_precharge', **owner.frame(), 'bytes': len(origin)})
        persist_seal_origin(config, value, binding, initial_owner, root_frame['rootBindingSha256'], deadline)
        root_bound = True
        reject_pending_startup_control()
        native.send(ready)
        send_host({'event': 'root_binding_saved', **owner.frame(), 'rootBindingSha256': root_frame['rootBindingSha256']})
        last_lease = time.monotonic()
        exit_code = 8

        def active_cutoff() -> float:
            return min((gate.cancel_deadline or deadline).end, last_lease + binding['lease_s'])

        def renew_lease() -> None:
            nonlocal last_lease
            now = time.monotonic()
            Deadline(active_cutoff(), 0).remaining(now)
            last_lease = now

        def send_native_active(frame: Record) -> None:
            original_deadline = native.deadline
            native.deadline = Deadline(min(original_deadline.end, active_cutoff()), 0)
            try:
                native.send(frame)
            finally:
                native.deadline = original_deadline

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
                            gate.cancel_deadline = Deadline(min(cutoff.end, proposed.end), 0)
                            raise ContractError('Cancelled', '', 'Cancellation observed during launcher tail')
                        case 'cancel':
                            closed(frame, 'action jobId runId generation nonce')
                            if gate.cancel_deadline is None:
                                gate.cancel_deadline = deadline.cancel(time.monotonic(), value['budget']['cancelGrace_s'])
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
                        capture_stderr(raw, expires_at=min(cutoff.end, last_lease + binding['lease_s']))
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
                            old = gate.cancel_deadline or deadline
                            gate.cancel_deadline = Deadline(min(old.end, proposed.end), 0)
                            send_native_active(frame)
                        case 'cancel':
                            closed(frame, 'action jobId runId generation nonce')
                            if gate.cancel_deadline is None:
                                gate.cancel_deadline = deadline.cancel(time.monotonic(), value['budget']['cancelGrace_s'])
                            send_native_active(frame)
                        case 'lease':
                            closed(frame, 'action jobId runId generation nonce')
                            renew_lease()
                            send_native_active(frame)
                        case 'root_binding':
                            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original root binding cannot be replayed')
                        case unsupported:
                            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unexpected host action: ' + str(unsupported))
                if stderr_open and child.stderr.fileno() in ready_fds:
                    raw = os.read(child.stderr.fileno(), 32768)
                    if not raw:
                        stderr_open = False
                    if raw:
                        capture_stderr(raw, expires_at=active_cutoff())
                if child.stdout.fileno() in ready_fds and b'\n' not in native.pending:
                    _read_private_chunk(native)
                    if b'\n' not in native.pending:
                        ready_fds.remove(child.stdout.fileno())
                if child.stdout.fileno() in ready_fds:
                    event = native.receive()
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
                send_host({'event': 'manager_log_precharge', **owner.frame(), 'bytes': count},
                          expires_at=active_cutoff())
                persist_payload_exit(config, body, deadline)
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
                            gate.cancel_deadline = Deadline(min((gate.cancel_deadline or deadline).end, proposed.end), 0)
                        elif action == 'cancel':
                            closed(frame, 'action jobId runId generation nonce')
                            raise ContractError('Cancelled', '', 'Cancellation observed before manager finish acknowledgement')
                        else:
                            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unexpected manager finish acknowledgement action')
            return exit_code if child.returncode == 0 else 8
        finally:
            stop_if_owned()
