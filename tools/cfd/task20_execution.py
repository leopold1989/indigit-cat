"""Bounded root-manager phase over existing private stdio and owned resources."""
from __future__ import annotations

import os
from pathlib import Path
import select
import subprocess
import time
import uuid

from tools.cfd.contracts import ContractError, Record, closed, encoded
from tools.cfd.task20_configuration import load_configuration, unit_argv, verify_dependencies
from tools.cfd.task20_manager import handover_root, unit_identity
from tools.cfd.task20_protocol import Deadline, FdChannel, Owner, ReadyGate
from tools.cfd.task20_io import bounded_launcher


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


def enter_configured_manager(value: Record, binding: Record, package_root: Path) -> int:
    """Root orchestrates one non-root unit; it never enters execute_configured."""
    config = load_configuration(value, package_root)
    verify_dependencies(config)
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
    sample = {'event': 'deadline_sample', **owner.frame(), 'sampleNonce': request['sampleNonce'], 'guestMonotonic_s': time.monotonic()}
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
    def send_host(frame: Record) -> None:
        nonlocal manager_logs
        count = len(encoded(frame))
        if manager_logs + count > grant['manager_bytes']:
            raise ContractError('LogBudgetExceeded', '', 'Manager spool and transport share one grant')
        manager_logs += count
        channel.send(frame)
    with bounded_launcher(argv,deadline) as child:
        native = FdChannel(child.stdout.fileno(), child.stdin.fileno(), deadline)
        native.max_bytes = 1048576
        first = native.receive()
        actual = unit_identity(config, deadline)
        actual['storageRegistration']=binding['storage']
        gate.accept_hello(first, actual)
        ready = gate.ownership_ready(handover_root(config, actual, deadline), time.monotonic())
        ready['logGrant'] = grant
        native.send(ready)
        send_host({'event': 'ownership_ready', **owner.frame(), 'nativeOwner': actual, 'guestDeadline_s': deadline.end})
        last_lease = time.monotonic()
        exit_code = 8
        try:
            while child.poll() is None or b'\n' in native.pending:
                now = time.monotonic()
                cutoff = gate.cancel_deadline or deadline
                cutoff.remaining(now)
                if now - last_lease >= binding['lease_s']:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Host lease lost; no new native phase')
                buffered = ([0] if b'\n' in channel.pending else []) + ([child.stdout.fileno()] if b'\n' in native.pending else [])
                ready_fds = select.select([0, child.stdout.fileno(), child.stderr.fileno()], [], [],
                                         0 if buffered else min(cutoff.remaining(now), binding['lease_s'] - (now - last_lease)))[0]
                ready_fds = set(ready_fds) | set(buffered)
                if 0 in ready_fds:
                    frame = channel.receive()
                    owner.require(frame)
                    match frame.get('action'):
                        case 'cancel':
                            if gate.cancel_deadline is None:
                                gate.cancel_deadline = deadline.cancel(time.monotonic(), value['budget']['cancelGrace_s'])
                            native.send(frame)
                        case 'lease':
                            last_lease = time.monotonic()
                            native.send(frame)
                        case unsupported:
                            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unexpected host action: ' + str(unsupported))
                if child.stderr.fileno() in ready_fds:
                    raw = os.read(child.stderr.fileno(), 32768)
                    manager_logs += len(raw)
                    if manager_logs > grant['manager_bytes']:
                        raise ContractError('LogBudgetExceeded', '', 'One manager grant exhausted')
                    if raw:
                        send_host({'event': 'manager_log_precharge', **owner.frame(), 'bytes': len(raw)})
                        # Dedicated root diagnostic spool; no journald/terminal tee.
                        path = Path(config.parent) / 'manager.stderr'
                        with path.open('ab') as stream:
                            if stream.write(raw) != len(raw):
                                raise OSError('Short manager spool write')
                            stream.flush()
                            os.fsync(stream.fileno())
                if child.stdout.fileno() in ready_fds:
                    event = native.receive()
                    if event.get('event') == 'solver_slot_reserved':
                        slot = gate.reserve_solver(time.monotonic(), value['budget']['solverWall_s'], lambda _: None)
                        if event['guestDeadline_s'] > slot['guestDeadline_s']:
                            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native solver deadline exceeds original manager budget')
                        native.send({'action': 'solver_deadline_ack', **owner.frame(), 'guestDeadline_s': event['guestDeadline_s']})
                    send_host(event)
                    if event.get('event') == 'finished':
                        exit_code = event['contractExit']
                        break
            child.stdin.close()
            child.wait(timeout=deadline.remaining(time.monotonic()))
            if aggregate_scope(value) != scope:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Aggregate owned resource identity changed')
            return exit_code if child.returncode == 0 else 8
        finally:
            if child.poll() is None and actual is not None:
                stop_original(config, actual, gate.cancel_deadline or Deadline(min(deadline.end, time.monotonic() + value['budget']['cancelGrace_s']), 0))
                child.wait(timeout=deadline.remaining(time.monotonic()))
