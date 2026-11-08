"""Original manager's finite non-root probe, over its inherited private pipes."""
from __future__ import annotations
from dataclasses import dataclass
import os
from pathlib import Path
import select
import subprocess
import time
from typing import Callable
from tools.cfd.contracts import ContractError, Record, encoded
from tools.cfd.task20_accounting import SharedLogs, Writer
from tools.cfd.task20_io import bounded_launcher
from tools.cfd.task20_protocol import Deadline, FdChannel

@dataclass(frozen=True, slots=True)
class ProbeLayout:
    run_id: str
    image_bytes: int
    inodes: int
    block_bytes: int
    file_bytes: int
    directory_bytes: int
    dependencies: tuple[tuple[str, str], ...]

    @property
    def parent(self) -> str:
        return '/var/lib/vehicle-cfd-owned/' + self.run_id


def run_probe(request: Record, facts: Record, writer: Writer, deadline: Deadline,
              manifest: Record, request_path: Path, *,
              pulse: Callable[[], None] | None = None,
              stop_deadline: Callable[[], Deadline | None] | None = None) -> Record:
    """Original root manager starts only the fixed non-root maintenance probe."""
    from tools.cfd.task20_initialization import _check_control, _manager_scope, verify_target_dependencies, run_pinned_helper
    from tools.cfd.task20_configuration import sandbox_argv
    from tools.cfd.task20_execution import stop_original
    from tools.cfd.task20_manager import handover_root, unit_identity
    from tools.cfd.task20_preparation import derive_request, host_path
    from tools.cfd.task20_protocol import Owner, ReadyGate
    from tools.cfd.linux_job import inspect_native_cleanup
    bounds = derive_request(request)
    _manager_scope(request, bounds)
    _check_control(deadline, pulse)
    if any(facts.get(k) != request[k] for k in ('runId', 'nonce')):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Probe cannot adopt another filesystem')
    verify_target_dependencies(manifest['targetDependencies'], deadline)
    _check_control(deadline, pulse)
    dependencies = {entry['path']: entry['sha256'] for entry in manifest['targetDependencies']}
    for entry in manifest['targetDependencies']:
        dependencies[entry['resolved']] = entry['sha256']
    native_resources = [entry for entry in manifest['resources'] if entry['path'] == request['dependencyInput']['path']]
    for entry in manifest['source'] + native_resources + [manifest['request']]:
        dependencies[str(host_path(entry['path']))] = entry['sha256']
    geometry = facts['geometry']
    layout = ProbeLayout(request['runId'], geometry['imageBytes'], geometry['inodes'], geometry['blockBytes'],
                         bounds['f'], bounds['d'], tuple(sorted(dependencies.items())))
    helper = str(host_path(request['sourceRoot']) / 'tools/cfd/task20_initialization.py')
    argv = sandbox_argv(layout, bounds['budget'], deadline.remaining(time.monotonic()), bounds['budget']['cancelGrace_s'],
                        ['/usr/bin/python3.12', '-I', '-S', '-B', helper, 'probe', '--native',
                         '--request', str(request_path), '--deadline-s', str(deadline.end)])
    logs = SharedLogs(writer, bounds['budget']['log_bytes'], deadline=deadline)
    owner = Owner(request['jobId'], request['runId'], request['generation'], request['nonce'])
    gate = ReadyGate(owner, deadline)
    actual = None
    cleaned = False
    launcher = [item for item in manifest['targetDependencies'] if argv[0] in (item['path'], item['resolved'])]
    if len(launcher) != 1:
        raise ContractError('RuntimeBlocked', '', 'One exact pinned systemd launcher is required')
    verify_target_dependencies(launcher, deadline)
    _check_control(deadline, pulse)
    with bounded_launcher(argv, deadline, stop_deadline=stop_deadline) as child:
        channel = FdChannel(child.stdout.fileno(), child.stdin.fileno(), deadline)
        stdout_fd, stderr_fd = child.stdout.fileno(), child.stderr.fileno()
        stderr_open = True

        def capture_stderr() -> None:
            nonlocal stderr_open
            _check_control(deadline, pulse)
            raw = os.read(stderr_fd, 32768)
            _check_control(deadline, pulse)
            if raw:
                logs.append('native', 'control/probe.stderr', raw, deadline=deadline)
                _check_control(deadline, pulse)
            else:
                stderr_open = False

        def receive() -> Record:
            while True:
                _check_control(deadline, pulse)
                if b'\n' in channel.pending:
                    frame = channel.receive()
                    _check_control(deadline, pulse)
                    logs.append('manager', 'control/probe.transport', encoded(frame), deadline=deadline)
                    _check_control(deadline, pulse)
                    return frame
                reads = [stdout_fd] + ([stderr_fd] if stderr_open else [])
                remaining = deadline.remaining(time.monotonic())
                ready = select.select(reads, [], [], min(.05, remaining) if pulse is not None else remaining)[0]
                _check_control(deadline, pulse)
                if not ready:
                    if pulse is not None:
                        continue
                    raise ContractError('BlockBudgetExceeded', '', 'Probe exceeded original maintenance end')
                if stderr_open and stderr_fd in ready:
                    capture_stderr()
                if stdout_fd in ready:
                    raw = os.read(stdout_fd, channel.max_bytes + 1 - len(channel.pending))
                    _check_control(deadline, pulse)
                    if not raw or len(channel.pending) + len(raw) > channel.max_bytes:
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private frame EOF/overflow')
                    channel.pending += raw

        def reject_extra_stdout(raw: bytes) -> None:
            _check_control(deadline, pulse)
            logs.append('manager', 'control/probe.unexpected.stdout', raw, deadline=deadline)
            _check_control(deadline, pulse)
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native bytes followed its probe report')

        def drain_tail() -> None:
            if channel.pending:
                reject_extra_stdout(channel.pending)
            stdout_open = True
            while stdout_open or stderr_open:
                _check_control(deadline, pulse)
                reads = ([stdout_fd] if stdout_open else []) + ([stderr_fd] if stderr_open else [])
                remaining = deadline.remaining(time.monotonic())
                ready = select.select(reads, [], [], min(.05, remaining) if pulse is not None else remaining)[0]
                _check_control(deadline, pulse)
                if not ready:
                    if pulse is not None:
                        continue
                    raise ContractError('BlockBudgetExceeded', '', 'Probe tail exceeded original maintenance end')
                if stderr_open and stderr_fd in ready:
                    capture_stderr()
                if stdout_open and stdout_fd in ready:
                    raw = os.read(stdout_fd, 32768)
                    _check_control(deadline, pulse)
                    if raw:
                        reject_extra_stdout(raw)
                    stdout_open = False

        try:
            hello = receive()
            query = lambda args: run_pinned_helper(request, args, logs, deadline,
                                                   pulse=pulse, stop_deadline=stop_deadline)
            observed = unit_identity(layout, deadline, query=query)
            observed['storageRegistration'] = facts['storageRegistration']
            gate.accept_hello(hello, observed)
            actual = observed
            native_owner = {'event': 'native_owner', **owner.frame(), **{k: actual[k] for k in
                ('uid', 'pid', 'startTicks', 'bootId', 'cgroupPath', 'cgroupInode', 'unitName', 'unitInvocationId', 'sessionId', 'pgid')},
                'storage': facts['storageRegistration'],
                'confinement': actual['unitReadback']}
            writer.write('control/maintenance-probe-owner.json', encoded(native_owner), deadline=deadline)
            _check_control(deadline, pulse)
            ready = gate.ownership_ready(handover_root(layout, actual, deadline, query=query), time.monotonic())
            capacities, _ = logs.snapshot(deadline=deadline)
            _check_control(deadline, pulse)
            ready['logGrant'] = {'manager_bytes': capacities['manager'], 'native_bytes': capacities['native'],
                                 'log_bytes': logs.limit}
            logs.append('manager', 'control/probe.input', encoded(ready), deadline=deadline)
            _check_control(deadline, pulse)
            channel.send(ready, pulse=pulse)
            report = receive()
            owner.require(report)
            denied = report.get('denied')
            if (report.get('event') != 'maintenance_probe' or type(report.get('solverLaunches')) is not int
                    or report['solverLaunches'] != 0
                    or report.get('runtimeReady') is not False or type(report.get('payloadBytes')) is not int
                    or report['payloadBytes'] != bounds['f']
                    or not isinstance(denied, list) or len(denied) != 4
                    or any(not isinstance(item, dict) or type(item.get('operation')) is not str
                           or type(item.get('errno')) is not int or item['errno'] not in (1, 13, 27)
                           for item in denied)
                    or {item['operation'] for item in denied} !=
                    {'append-over-fsize', 'symlink', 'hardlink', 'fifo'}):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native probe originals are missing or misleading')
            child.stdin.close()
            drain_tail()
            while True:
                remaining = _check_control(deadline, pulse)
                try:
                    child.wait(timeout=min(.05, remaining) if pulse is not None else remaining)
                    break
                except subprocess.TimeoutExpired as exc:
                    if pulse is None:
                        raise ContractError('BlockBudgetExceeded', '', 'Probe launcher exceeded original maintenance end') from exc
            _check_control(deadline, pulse)
            if child.returncode != 0:
                raise ContractError('RuntimeBlocked', '', 'Native probe did not exit normally')
            cleanup = inspect_native_cleanup(request, {'nonce': request['nonce']}, native_owner,
                query=lambda args: run_pinned_helper(request, args, logs, deadline,
                                                     pulse=pulse, stop_deadline=stop_deadline),
                deadline=deadline, pulse=pulse)
            if not cleanup['controlledEmpty']:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original probe unit/descendants have not exited')
            cleaned = True
            _check_control(deadline, pulse)
        finally:
            if actual is not None and not cleaned:
                try:
                    stop_end = stop_deadline() if stop_deadline is not None else None
                    if stop_end is None:
                        stop_end = deadline.cancel(time.monotonic(), bounds['budget']['cancelGrace_s'])
                    elif stop_end.end > deadline.end:
                        stop_end = deadline
                    stop_end.remaining(time.monotonic())
                    stop_original(layout, actual, stop_end,
                        query=lambda args: run_pinned_helper(request, args, logs, stop_end))
                    stop_end.remaining(time.monotonic())
                    if child.poll() is None:
                        child.wait(timeout=stop_end.remaining(time.monotonic()))
                except (ContractError, OSError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
                    raise ContractError('OwnershipOrRecoveryUnknown', '',
                                        'Original probe unit stop/cleanup was not established within its stop deadline') from exc
    result = {'nativeOwner': native_owner, 'probe': report, 'cleanup': cleanup,
              'runtimeReady': False, 'solverLaunches': 0}
    writer.write('control/maintenance-probe.json', encoded(result), deadline=deadline)
    _check_control(deadline, pulse)
    return result
