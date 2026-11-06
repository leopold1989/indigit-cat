"""Original manager's finite non-root probe, over its inherited private pipes."""
from __future__ import annotations
from dataclasses import dataclass
import os
from pathlib import Path
import select
import subprocess
import time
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
              manifest: Record, request_path: Path) -> Record:
    """Original root manager starts only the fixed non-root maintenance probe."""
    from tools.cfd.task20_initialization import _manager_scope, verify_target_dependencies, run_pinned_helper
    from tools.cfd.task20_configuration import sandbox_argv
    from tools.cfd.task20_execution import stop_original
    from tools.cfd.task20_manager import handover_root, unit_identity
    from tools.cfd.task20_preparation import derive_request, host_path
    from tools.cfd.task20_protocol import Owner, ReadyGate
    from tools.cfd.linux_job import inspect_native_cleanup
    bounds = derive_request(request)
    _manager_scope(request, bounds)
    if any(facts.get(k) != request[k] for k in ('runId', 'nonce')):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Probe cannot adopt another filesystem')
    verify_target_dependencies(manifest['targetDependencies'], deadline)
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
    logs = SharedLogs(writer, bounds['budget']['log_bytes'])
    owner = Owner(request['jobId'], request['runId'], request['generation'], request['nonce'])
    gate = ReadyGate(owner, deadline)
    actual = None
    launcher = [item for item in manifest['targetDependencies'] if argv[0] in (item['path'], item['resolved'])]
    if len(launcher) != 1:
        raise ContractError('RuntimeBlocked', '', 'One exact pinned systemd launcher is required')
    verify_target_dependencies(launcher, deadline)
    with bounded_launcher(argv, deadline) as child:
        channel = FdChannel(child.stdout.fileno(), child.stdin.fileno(), deadline)
        stdout_fd, stderr_fd = child.stdout.fileno(), child.stderr.fileno()
        stderr_open = True

        def capture_stderr() -> None:
            nonlocal stderr_open
            raw = os.read(stderr_fd, 32768)
            if raw:
                logs.append('native', 'control/probe.stderr', raw)
            else:
                stderr_open = False

        def receive() -> Record:
            while True:
                deadline.remaining(time.monotonic())
                if b'\n' in channel.pending:
                    frame = channel.receive()
                    logs.append('manager', 'control/probe.transport', encoded(frame))
                    return frame
                reads = [stdout_fd] + ([stderr_fd] if stderr_open else [])
                ready = select.select(reads, [], [], deadline.remaining(time.monotonic()))[0]
                if not ready:
                    raise ContractError('BlockBudgetExceeded', '', 'Probe exceeded original maintenance end')
                if stderr_open and stderr_fd in ready:
                    capture_stderr()
                if stdout_fd in ready:
                    raw = os.read(stdout_fd, channel.max_bytes + 1 - len(channel.pending))
                    if not raw or len(channel.pending) + len(raw) > channel.max_bytes:
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private frame EOF/overflow')
                    channel.pending += raw

        def reject_extra_stdout(raw: bytes) -> None:
            logs.append('manager', 'control/probe.unexpected.stdout', raw)
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native bytes followed its probe report')

        def drain_tail() -> None:
            if channel.pending:
                reject_extra_stdout(channel.pending)
            stdout_open = True
            while stdout_open or stderr_open:
                reads = ([stdout_fd] if stdout_open else []) + ([stderr_fd] if stderr_open else [])
                ready = select.select(reads, [], [], deadline.remaining(time.monotonic()))[0]
                if not ready:
                    raise ContractError('BlockBudgetExceeded', '', 'Probe tail exceeded original maintenance end')
                if stderr_open and stderr_fd in ready:
                    capture_stderr()
                if stdout_open and stdout_fd in ready:
                    raw = os.read(stdout_fd, 32768)
                    if raw:
                        reject_extra_stdout(raw)
                    stdout_open = False

        try:
            hello = receive()
            query = lambda args: run_pinned_helper(request, args, logs, deadline)
            actual = unit_identity(layout, deadline, query=query)
            actual['storageRegistration'] = facts['storageRegistration']
            gate.accept_hello(hello, actual)
            native_owner = {'event': 'native_owner', **owner.frame(), **{k: actual[k] for k in
                ('uid', 'pid', 'startTicks', 'bootId', 'cgroupPath', 'cgroupInode', 'unitName', 'unitInvocationId', 'sessionId', 'pgid')},
                'storage': facts['storageRegistration'],
                'confinement': actual['unitReadback']}
            writer.write('control/maintenance-probe-owner.json', encoded(native_owner))
            ready = gate.ownership_ready(handover_root(layout, actual, deadline, query=query), time.monotonic())
            ready['logGrant'] = {'manager_bytes': logs.capacities['manager'], 'native_bytes': logs.capacities['native'],
                                 'log_bytes': logs.limit}
            logs.append('manager', 'control/probe.input', encoded(ready))
            channel.send(ready)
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
            try:
                child.wait(timeout=deadline.remaining(time.monotonic()))
            except subprocess.TimeoutExpired as exc:
                raise ContractError('BlockBudgetExceeded', '', 'Probe launcher exceeded original maintenance end') from exc
            if child.returncode != 0:
                raise ContractError('RuntimeBlocked', '', 'Native probe did not exit normally')
        finally:
            if child.poll() is None and actual is not None:
                stop_end = deadline.cancel(time.monotonic(), bounds['budget']['cancelGrace_s'])
                stop_original(layout, actual, stop_end,
                    query=lambda args: run_pinned_helper(request, args, logs, stop_end))
                try:
                    child.wait(timeout=stop_end.remaining(time.monotonic()))
                except subprocess.TimeoutExpired as exc:
                    raise ContractError('OwnershipOrRecoveryUnknown', '',
                                        'Probe launcher exceeded the original stop deadline') from exc
    cleanup = inspect_native_cleanup(request, {'nonce': request['nonce']}, native_owner,
        query=lambda args: run_pinned_helper(request, args, logs, deadline))
    if not cleanup['controlledEmpty']:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original probe unit/descendants have not exited')
    result = {'nativeOwner': native_owner, 'probe': report, 'cleanup': cleanup,
              'runtimeReady': False, 'solverLaunches': 0}
    writer.write('control/maintenance-probe.json', encoded(result))
    return result
