"""Prepared maintenance operations; Task25 owns authorization and live execution.

The callable operations require the original owned manager, writer and deadline.
The CLI attaches the existing journal once inside the original root manager.
"""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import re
import select
import signal
import stat
import sys
import time
from typing import Callable, Protocol
import uuid

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.cfd.contracts import ContractError, Record, digest, encoded, strict_json
from tools.cfd.task20_accounting import SharedLogs, Writer
from tools.cfd.task20_io import bounded_launcher
from tools.cfd.task20_protocol import Deadline, DeadlineGuard, FdChannel, TighteningDeadline
from tools.cfd.task20_manager import maintenance_probe as probe
from tools.cfd.task20_probe import run_probe
from tools.cfd.task20_wait4 import DirectChildWait4

MKFS_CONFIG = b'[defaults]\nbase_features = sparse_super,large_file,filetype,extents\ninode_size = 256\n[fs_types]\next4 = {\nfeatures = extents\n}\n'
FEATURES = 'none,extents,filetype,sparse_super,large_file,dir_index,ext_attr'


class HelperLogSink(Protocol):
    def append(self, stream: str, target: str, raw: bytes, *,
               deadline: DeadlineGuard | None = None) -> None: ...


def _check_control(deadline: DeadlineGuard, pulse: Callable[[], None] | None) -> float:
    deadline.remaining(time.monotonic())
    if pulse is not None:
        pulse()
    return deadline.remaining(time.monotonic())


def initialization_argv(request: Record, bounds: Record) -> Record:
    h = '/var/lib/vehicle-cfd-owned/' + request['runId']
    return {'format': ['/usr/sbin/mke2fs', '-q', '-t', 'ext4', '-F', '-b', str(bounds['b_request']),
                       '-I', '256', '-N', str(bounds['N_request']), '-m', '0', '-O', FEATURES,
                       '-E', 'lazy_itable_init=0,lazy_journal_init=0', h + '/payload.img',
                       str(bounds['P_request'] // bounds['b_request'])],
            'attach': ['/usr/sbin/losetup', '--find', '--show', '--nooverlap', '--sizelimit', str(bounds['P_request']), h + '/payload.img'],
            'identify': ['/usr/sbin/blkid', '-p', '-o', 'export', h + '/payload.img'],
            'mountOptions': 'nodev,nosuid,noexec,max_dir_size_kb=' + str(bounds['k']),
            'lateBoundArguments': {'mountDevice': 'Only the checked /dev/loopN returned by attach; kernel receipt required'},
            'solverArgv': []}


def run_helper(argv: list[str], logs: HelperLogSink, deadline: DeadlineGuard, *, program: Record,
               environment: dict[str, str] | None = None, pulse: Callable[[], None] | None = None,
               stop_deadline: Callable[[], Deadline | None] | None = None,
               cancel_cleanup: Callable[[], None] | None = None,
               stop_direct_on_cancel: bool = False) -> bytes:
    """Capture both helper pipes against one grant, joining within the same end."""
    if type(stop_direct_on_cancel) is not bool or (stop_direct_on_cancel and
            (stop_deadline is None or cancel_cleanup is not None)):
        raise ContractError('InvalidType', '', 'A single original helper cancellation strategy is required')
    uncertain_append = False

    def check() -> None:
        _check_control(deadline, pulse)

    def append(target: str, raw: bytes) -> None:
        nonlocal uncertain_append
        check()
        uncertain_append = True
        logs.append('manager', target, raw, deadline=deadline)
        uncertain_append = False

    check()
    verify_target_dependencies([program], deadline)
    check()
    captured = bytearray()
    with bounded_launcher(argv, deadline, environment=environment, stop_deadline=stop_deadline) as child, \
            DirectChildWait4(child, program['sha256'], deadline) as observation:
        birth = observation.identity()
        streams = {child.stdout.fileno(): 'stdout', child.stderr.fileno(): 'stderr'}
        counts = {'stdout': 0, 'stderr': 0}
        pending: tuple[int, bytes, bool] | None = None
        birth_recorded = False
        exit_recorded = False

        def exit_event() -> bytes:
            return encoded({'event': 'exited', 'argv': argv,
                'pid': birth['pid'], 'startTicks': birth['startTicks'], 'bootId': birth['bootId'],
                'exit': child.returncode, 'wait4': observation.receipt()})

        def recover_cancel() -> None:
            nonlocal pending, exit_recorded
            if (cancel_cleanup is None or stop_deadline is None or not birth_recorded
                    or uncertain_append):
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                    'Interrupted helper transaction cannot be safely resumed')
            stop = stop_deadline()
            if stop is None:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original helper cancellation deadline is unavailable')
            cutoff = TighteningDeadline(Deadline(min(deadline.end, stop.end), 0))

            def refresh() -> None:
                current = stop_deadline()
                if current is None:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original helper cancellation deadline was lost')
                cutoff.shorten(Deadline(min(deadline.end, current.end), 0))
                cutoff.remaining(time.monotonic())

            def cleanup_check() -> None:
                refresh()
                if pulse is not None:
                    pulse()
                refresh()

            refresh()
            cancel_cleanup()
            cleanup_check()
            if exit_recorded:
                return
            if not child.stdin.closed:
                child.stdin.close()
                cleanup_check()
            observation.signal_owned(signal.SIGTERM, cutoff)
            now = time.monotonic()
            force_at = min(cutoff.end, now + min(.1, cutoff.remaining(now) / 2))
            killed = False

            def capture(fd: int, raw: bytes, *, counted: bool = False) -> None:
                name = streams[fd]
                if not counted:
                    counts[name] += len(raw)
                if counts[name] > 32768:
                    raise ContractError('LogBudgetExceeded', '', 'Finite helper stream inventory exhausted')
                cleanup_check()
                logs.append('manager', 'control/initialization.' + name, raw, deadline=cutoff)
                if name == 'stdout':
                    captured.extend(raw)
                cleanup_check()

            if pending is not None:
                fd, raw, counted = pending
                capture(fd, raw, counted=counted)
                pending = None
            while True:
                cleanup_check()
                code = observation.poll()
                cleanup_check()
                if code is not None and not streams:
                    break
                now = time.monotonic()
                if code is None and not killed and now >= force_at:
                    observation.signal_owned(signal.SIGKILL, cutoff)
                    killed = True
                    cleanup_check()
                remaining = cutoff.remaining(time.monotonic())
                interval = min(.05, remaining)
                if code is None and not killed:
                    interval = min(interval, max(0, force_at - time.monotonic()))
                if not streams:
                    time.sleep(interval)
                    continue
                ready = select.select(list(streams), [], [], interval)[0]
                cleanup_check()
                for fd in ready:
                    cleanup_check()
                    raw = os.read(fd, 32768)
                    cleanup_check()
                    if raw:
                        capture(fd, raw)
                    else:
                        del streams[fd]
            cleanup_check()
            logs.append('manager', 'control/helper-events.jsonl', exit_event(), deadline=cutoff)
            exit_recorded = True
            cleanup_check()

        try:
            check()
            append('control/helper-events.jsonl', encoded({'event': 'created', 'argv': argv,
                'pid': birth['pid'], 'startTicks': birth['startTicks'], 'bootId': birth['bootId'],
                'cgroupPath': birth['cgroupPath'], 'cgroupInode': birth['cgroupInode'],
                'programSha256': birth['executableSha256']}))
            birth_recorded = True
            check()
            child.stdin.close()
            check()
            while streams:
                check()
                remaining = deadline.remaining(time.monotonic())
                ready = select.select(list(streams), [], [], min(.05, remaining) if pulse is not None else remaining)[0]
                check()
                if not ready:
                    if pulse is None:
                        raise ContractError('BlockBudgetExceeded', '', 'Initializer helper exhausted original action end')
                    continue
                for fd in ready:
                    check()
                    raw = os.read(fd, 32768)
                    if raw:
                        pending = (fd, raw, False)
                    check()
                    if not raw:
                        del streams[fd]
                        continue
                    name = streams[fd]
                    counts[name] += len(raw)
                    pending = (fd, raw, True)
                    if counts[name] > 32768:
                        raise ContractError('LogBudgetExceeded', '', 'Finite helper stream inventory exhausted')
                    append('control/initialization.' + name, raw)
                    pending = None
                    if name == 'stdout':
                        captured.extend(raw)
                    check()
            if pulse is None:
                observation.wait(timeout=deadline.remaining(time.monotonic()))
            else:
                while True:
                    check()
                    if observation.poll() is not None:
                        break
                    time.sleep(min(.05, deadline.remaining(time.monotonic())))
            check()
            append('control/helper-events.jsonl', exit_event())
            exit_recorded = True
            check()
            if child.returncode != 0:
                raise ContractError('RuntimeBlocked', '', 'Initializer helper failed; preserve all owned bytes and charges')
        except ContractError as error:
            if error.code == 'Cancelled' and cancel_cleanup is not None:
                try:
                    recover_cancel()
                except (ContractError, OSError) as exc:
                    raise ContractError('OwnershipOrRecoveryUnknown', '',
                        'Original helper cancellation accounting or pipe drain was not confirmed') from exc
            elif stop_direct_on_cancel:
                try:
                    requested_stop = stop_deadline()
                except (ContractError, OSError) as exc:
                    raise ContractError('OwnershipOrRecoveryUnknown', '',
                        'Original helper stop deadline is unconfirmed') from exc
                if requested_stop is None and error.code != 'Cancelled':
                    raise
                try:
                    def current_cutoff() -> Deadline:
                        stop = stop_deadline()
                        if stop is None:
                            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original helper cancellation deadline is unavailable')
                        cutoff = Deadline(min(deadline.end, stop.end), 0)
                        cutoff.remaining(time.monotonic())
                        return cutoff

                    observation.signal_owned(signal.SIGKILL, current_cutoff())
                    while True:
                        cutoff = current_cutoff()
                        code = observation.poll()
                        cutoff = current_cutoff()
                        if code is not None:
                            break
                        time.sleep(min(.05, cutoff.remaining(time.monotonic())))
                except (ContractError, OSError) as exc:
                    raise ContractError('OwnershipOrRecoveryUnknown', '',
                        'Original direct helper stop or wait4 is unconfirmed; accounting remains unconfirmed') from exc
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                    'Direct helper stopped, but its accounting and aggregate cleanup remain unconfirmed') from error
            raise
    return bytes(captured)


def run_pinned_helper(request: Record, argv: list[str], logs: SharedLogs, deadline: Deadline,
                      *, environment: dict[str, str] | None = None, pulse: Callable[[], None] | None = None,
                      stop_deadline: Callable[[], Deadline | None] | None = None) -> bytes:
    """Resolve an exact reviewed helper and recheck its bytes at each launch."""
    from tools.cfd.task20_preparation import host_path
    raw = host_path(request['dependencyInput']['path']).read_bytes()
    if digest(raw) != request['dependencyInput']['sha256']:
        raise ContractError('HashMismatch', '', 'Original dependency inventory changed')
    matches = [item for item in strict_json(raw, object_required=False) if argv[0] in (item['path'], item['resolved'])]
    if len(matches) != 1:
        raise ContractError('RuntimeBlocked', '', 'Helper lacks a unique exact reviewed program: ' + argv[0])
    return run_helper(argv, logs, deadline, program=matches[0], environment=environment,
                      pulse=pulse, stop_deadline=stop_deadline)


def _manager_scope(request: Record, bounds: Record) -> Record:
    if sys.platform != 'linux' or os.getuid() != 0:
        raise ContractError('RuntimeBlocked', '', 'Maintenance requires the authorized original root manager')
    from tools.cfd.task20_execution import aggregate_scope
    return aggregate_scope({'runId': request['runId'], 'budget': bounds['budget']})


def check_geometry(bounds: Record, measured: Record) -> int:
    """Actual geometry may round N, but must fit the original reserved ceiling."""
    if (any(type(measured.get(k)) is not int or measured[k] <= 0 for k in ('imageBytes', 'inodes', 'blockBytes'))
            or measured['imageBytes'] != bounds['P_request'] or measured['blockBytes'] != bounds['b_request']
            or measured['inodes'] > bounds['N_ceiling']):
        raise ContractError('RuntimeBlocked', '', 'Actual image geometry mismatches the finite request')
    logical = measured['imageBytes'] + measured['inodes'] * max(bounds['f'], bounds['d']) + bounds['C_linux']
    if logical > bounds['L']:
        raise ContractError('RuntimeBlocked', '', 'Actual inode capacity exceeds the original Linux reservation')
    return logical


def target_file(path: str, deadline: DeadlineGuard | None = None) -> tuple[str, int, str]:
    """Same-handle target bytes with unchanged identity; no historical trust."""
    from tools.cfd.contracts import locked_open
    node = Path(path)
    resolved = str(node.resolve(strict=True))
    with locked_open(Path(resolved)) as stream:
        before = os.fstat(stream.fileno())
        count, hasher = 0, hashlib.sha256()
        while chunk := stream.read(32768):
            if deadline is not None:deadline.remaining(time.monotonic())
            count += len(chunk)
            hasher.update(chunk)
        after = os.fstat(stream.fileno())
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise ContractError('IdentityMismatch', '', 'Target dependency changed during same-handle read')
    return resolved, count, hasher.hexdigest()


def verify_target_dependencies(dependencies: list[Record], deadline: DeadlineGuard | None = None) -> None:
    for dependency in dependencies:
        resolved, count, sha = target_file(dependency['path'], deadline)
        if (resolved != dependency['resolved'] or count != dependency['bytes'] or sha != dependency['sha256']):
            raise ContractError('HashMismatch', '', 'Current target dependency differs from reviewed bytes: ' + dependency['path'])


def initialize(request: Record, writer: Writer, deadline: Deadline, *,
               pulse: Callable[[], None] | None = None,
               stop_deadline: Callable[[], Deadline | None] | None = None) -> Record:
    """Exclusive finite creation; no solver, registry or shared-controller writes."""
    from tools.cfd.task20_preparation import derive_request, host_path
    bounds = derive_request(request)
    _manager_scope(request, bounds)
    _check_control(deadline, pulse)
    dependencies = strict_json(host_path(request['dependencyInput']['path']).read_bytes(), object_required=False)
    verify_target_dependencies(dependencies, deadline)
    _check_control(deadline, pulse)
    logs = SharedLogs(writer, bounds['budget']['log_bytes'], deadline=deadline)
    capacities, _ = logs.snapshot(deadline=deadline)
    if not capacities:
        logs.allocate(bounds['managerLog_bytes'], deadline=deadline)
        capacities, _ = logs.snapshot(deadline=deadline)
    if capacities != {'manager': bounds['managerLog_bytes'], 'native': bounds['nativeLog_bytes']}:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Initialization must reuse the original log partition')
    # Reservation is durable in the existing writer journal before any external
    # initializer object, image or helper stdout can exist. It is never refunded.
    _check_control(deadline, pulse)
    writer.write('control/initialization-reservation.json', encoded({'runId': request['runId'], 'nonce': request['nonce'],
                 'L': bounds['L'], 'W': bounds['W'], 'P': bounds['P_request'], 'external': bounds['externalInventory']}),
                 deadline=deadline)
    _check_control(deadline, pulse)
    facts = _initialize_storage(request, bounds, writer, logs, deadline,
                                pulse=pulse, stop_deadline=stop_deadline)
    _check_control(deadline, pulse)
    writer.write('control/initialization-observations.json', encoded(facts), deadline=deadline)
    _check_control(deadline, pulse)
    return facts


def _initialize_storage(request: Record, bounds: Record, writer: Writer, logs: SharedLogs, deadline: Deadline, *,
                        pulse: Callable[[], None] | None = None,
                        stop_deadline: Callable[[], Deadline | None] | None = None) -> Record:
    """Privileged filesystem/loop syscalls; software QA replaces this kernel seam."""
    h = Path('/var/lib/vehicle-cfd-owned') / request['runId']
    for ancestor in h.parent.parents:
        info = ancestor.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ContractError('UnsafePath', '', 'Maintenance ancestor is replaceable or aliased')
    parent = h.parent.lstat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != 0 or parent.st_mode & 0o022:
        raise ContractError('UnsafePath', '', 'Authorized maintenance parent is unsafe')
    _check_control(deadline, pulse)
    h.mkdir(mode=0o700, exist_ok=False)
    def register(kind: str, path: Path, extra: Record | None = None) -> None:
        _check_control(deadline, pulse)
        node = path.lstat()
        writer.write('control/initialization-owned-objects.jsonl', encoded({'kind': kind, 'path': str(path),
            'device': node.st_dev, 'inode': node.st_ino, 'mode': node.st_mode, 'bytes': node.st_size,
            'runId': request['runId'], 'nonce': request['nonce'], 'extra': extra}),
            append='control/initialization-owned-objects.jsonl' in writer.paths, deadline=deadline)
    register('parent-created', h)
    _check_control(deadline, pulse)
    import resource
    resource.setrlimit(resource.RLIMIT_FSIZE, (bounds['P_request'], bounds['P_request']))
    image = h / 'payload.img'
    with image.open('xb') as stream:
        os.fchmod(stream.fileno(), 0o600)
        stream.truncate(bounds['P_request'])
        stream.flush()
        os.fsync(stream.fileno())
    register('image-created', image)
    _check_control(deadline, pulse)
    (h / 'payload.fs').mkdir(mode=0o700)
    (h / 'controller-root').mkdir(mode=0o755)
    register('mountpoint-created', h / 'payload.fs')
    register('controller-root-created', h / 'controller-root')
    for row in bounds['externalInventory']:
        _check_control(deadline, pulse)
        if row['kind'] == 'directory' and '/controller-root/' in row['path']:
            Path(row['path']).mkdir(mode=0o755, parents=True, exist_ok=True)
    config = writer.root / 'control/mke2fs.conf'
    writer.write('control/mke2fs.conf', MKFS_CONFIG, deadline=deadline)
    _check_control(deadline, pulse)
    commands = initialization_argv(request, bounds)
    env = {'PATH': '/usr/bin:/usr/sbin:/bin', 'LC_ALL': 'C', 'MKE2FS_CONFIG': str(config)}
    run_pinned_helper(request, commands['format'], logs, deadline, environment=env,
                      pulse=pulse, stop_deadline=stop_deadline)
    device = run_pinned_helper(request, commands['attach'], logs, deadline, environment=env,
                               pulse=pulse, stop_deadline=stop_deadline).decode('ascii').strip()
    if re.fullmatch(r'/dev/loop[0-9]+', device) is None:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'No exact loop device returned; do not guess or detach-all')
    loop = Path('/sys/class/block') / Path(device).name / 'loop'
    if ((loop / 'backing_file').read_text().strip() != str(image)
            or int((loop / 'sizelimit').read_text()) != bounds['P_request'] or int((loop / 'offset').read_text()) != 0):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'New loop identity differs before mounting')
    register('loop-attached', image, {'loopDevice': device, 'offset': 0, 'sizelimit': bounds['P_request']})
    _check_control(deadline, pulse)
    run_pinned_helper(request, ['/usr/bin/mount', '-t', 'ext4', '-o', commands['mountOptions'], device, str(h / 'payload.fs')],
                      logs, deadline, environment=env, pulse=pulse, stop_deadline=stop_deadline)
    current_mounts = [line for line in Path('/proc/self/mountinfo').read_text().splitlines() if line.split()[4] == str(h / 'payload.fs')]
    if len(current_mounts) != 1:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original initialized mount cannot be identified')
    register('mounted', h / 'payload.fs', {'mountInfo': current_mounts})
    _check_control(deadline, pulse)
    usage = os.statvfs(h / 'payload.fs')
    measured = {'imageBytes': image.stat().st_size, 'inodes': usage.f_files, 'blockBytes': usage.f_frsize}
    logical = check_geometry(bounds, measured)
    for path in (h / 'payload.fs', *(h / 'payload.fs').rglob('*')):
        _check_control(deadline, pulse)
        node = path.lstat()
        if not stat.S_ISDIR(node.st_mode) or node.st_size > bounds['d'] or node.st_size % bounds['b_request']:
            raise ContractError('RuntimeBlocked', '', 'Initial root/lost+found directory violates the requested bound')
    actual_external = sum(Path(row['path']).lstat().st_size for row in bounds['externalInventory'] if Path(row['path']).exists())
    if actual_external > bounds['C_linux']:
        raise ContractError('RuntimeBlocked', '', 'External initialization inventory exceeds reservation')
    identity_raw = run_pinned_helper(request, commands['identify'], logs, deadline, environment=env,
                                     pulse=pulse, stop_deadline=stop_deadline)
    mounts = [line for line in Path('/proc/self/mountinfo').read_text().splitlines() if line.split()[4] == str(h / 'payload.fs')]
    if len(mounts) != 1:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Exact fresh mount identity missing')
    mount = mounts[0].split(' - ', 1)[0].split()
    registration = {'root': str(h / 'payload.fs'), 'backingFile': str(image), 'rootInode': (h / 'payload.fs').stat().st_ino,
                    'backingInode': image.stat().st_ino, 'mountId': int(mount[0]), 'device': device}
    facts = {'storageRegistration': registration, 'runId': request['runId'], 'nonce': request['nonce'], 'geometry': measured, 'logicalBound_bytes': logical,
             'loopDevice': device, 'backingDevice': image.stat().st_dev, 'backingInode': image.stat().st_ino,
             'mountInfo': [line for line in Path('/proc/self/mountinfo').read_text().splitlines() if line.split()[4] == str(h / 'payload.fs')],
             'blkid': identity_raw.decode('ascii'), 'runtimeReady': False, 'solverLaunches': 0}
    return facts



def rollback(request: Record, facts: Record, session: Record, *,
             pulse: Callable[[], None] | None = None,
             stop_deadline: Callable[[], Deadline | None] | None = None) -> Record:
    """Do not accept a cleanup Boolean: read original kernel owner and loop now."""
    from tools.cfd.task20_preparation import derive_request
    from tools.cfd.linux_job import inspect_native_cleanup
    bounds = derive_request(request)
    _manager_scope(request, bounds)
    writer, deadline = session['writer'], session['deadline']
    _check_control(deadline, pulse)
    if any(facts.get(k) != request[k] for k in ('runId', 'nonce')):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Rollback cannot adopt another initialization')
    logs = SharedLogs(writer, bounds['budget']['log_bytes'], deadline=deadline)
    cleanup = inspect_native_cleanup(session['job'], session['binding'], session['nativeOwner'],
        query=lambda args: run_pinned_helper(request, args, logs, deadline,
                                             pulse=pulse, stop_deadline=stop_deadline),
        deadline=deadline, pulse=pulse)
    _check_control(deadline, pulse)
    if not cleanup['controlledEmpty']:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original native writers are not empty')
    image = Path('/var/lib/vehicle-cfd-owned') / request['runId'] / 'payload.img'
    if (image.lstat().st_dev, image.lstat().st_ino) != (facts['backingDevice'], facts['backingInode']):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Backing image changed; retain ownership')
    current = [line for line in Path('/proc/self/mountinfo').read_text().splitlines() if line.split()[4] == str(image.parent / 'payload.fs')]
    if current != facts['mountInfo'] or len(current) != 1:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original mount identity changed')
    loop = Path('/sys/class/block') / Path(facts['loopDevice']).name / 'loop'
    if (loop / 'backing_file').read_text().strip() != str(image):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original loop backing changed')
    logs = SharedLogs(writer, bounds['budget']['log_bytes'], deadline=deadline)
    run_pinned_helper(request, ['/usr/bin/umount', str(image.parent / 'payload.fs')], logs, deadline,
                      pulse=pulse, stop_deadline=stop_deadline)
    run_pinned_helper(request, ['/usr/sbin/losetup', '--detach', facts['loopDevice']], logs, deadline,
                      pulse=pulse, stop_deadline=stop_deadline)
    _check_control(deadline, pulse)
    if (any(line.split()[4] == str(image.parent / 'payload.fs') for line in Path('/proc/self/mountinfo').read_text().splitlines())
            or (loop / 'backing_file').exists() and (loop / 'backing_file').read_text().strip()
            or (image.lstat().st_dev, image.lstat().st_ino) != (facts['backingDevice'], facts['backingInode'])):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Owned unmount/detach readback failed; retain image and charges')
    result = {'runId': request['runId'], 'imageRetained': True, 'chargesRetained': True,
              'remaining': ['parent owns final manager-unit exit/FD proof, both unit releases and owned slice release',
                            'authorized maintainer entry-only registry revoke with prior bytes; no whole-file restore'],
              'runtimeReady': False}
    writer.write('control/initialization-rollback.json', encoded(result), deadline=deadline)
    _check_control(deadline, pulse)
    return result


def collect(request: Record, writer: Writer, deadline: Deadline, *, facts: Record | None = None,
            native: Record | None = None, pulse: Callable[[], None] | None = None,
            stop_deadline: Callable[[], Deadline | None] | None = None) -> Record:
    """Freeze same-journal file originals; this is not a full execution seal."""
    from tools.cfd.task20_preparation import derive_request
    bounds = derive_request(request)
    _manager_scope(request, bounds)
    _check_control(deadline, pulse)
    inventory = []
    copies = []
    if native is not None and native.get('probe') is not None:
        if facts is None:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original initialization facts are missing')
        from tools.cfd.task20_collection import collect_native
        copies = collect_native(request, facts, native, bounds, writer, deadline,
                                pulse=pulse, stop_deadline=stop_deadline)
    if writer.poisoned or len(writer.paths) > bounds['journalOperationsBound']:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unresolved or unbounded collection cannot finalize')
    for relative, expected in writer.paths.items():
        _check_control(deadline, pulse)
        original = writer.inspect_original(relative, check=lambda: _check_control(deadline, pulse), deadline=deadline)
        actual = (original.bytes, original.sha256)
        if actual != expected:
            raise ContractError('HashMismatch', '', 'Collection original differs from its existing journal')
        inventory.append({'path': relative, 'bytes': actual[0], 'sha256': actual[1]})
    report = {'runId': request['runId'], 'nonce': request['nonce'], 'artifacts': inventory, 'nativeCopies': copies,
              'runtimeReady': False, 'fullReceipt': False, 'unsupportedProofsRemainUnavailable': True}
    writer.write('control/maintenance-collection.json', encoded(report), deadline=deadline)
    _check_control(deadline, pulse)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('initialize', 'probe', 'collect', 'rollback'))
    parser.add_argument('--request', type=Path, required=True)
    parser.add_argument('--journal-root', type=Path)
    parser.add_argument('--manifest', type=Path)
    parser.add_argument('--manifest-sha256')
    parser.add_argument('--deadline-s', type=float)
    parser.add_argument('--native', action='store_true')
    args = parser.parse_args(argv)
    session = None
    try:
        from tools.cfd.task20_preparation import derive_request, host_path
        from tools.cfd.task20_maintenance import Manifest, open_session
        from tools.cfd.job import LogicalWriter, ServiceFailure, claim, native_owner
        if not args.request.is_absolute():
            raise ContractError('UnsafePath', '', 'Absolute original request required')
        request = strict_json(args.request.read_bytes())
        bounds = derive_request(request)
        if args.deadline_s is None:
            raise ContractError('RuntimeBlocked', '', 'Original absolute maintenance end is required')
        deadline = Deadline(args.deadline_s, 0)
        deadline.remaining(time.monotonic())
        if args.native:
            if args.phase != 'probe' or any((args.journal_root, args.manifest, args.manifest_sha256)):
                raise ContractError('RuntimeBlocked', '', 'Native maintenance has only the fixed probe phase')
            probe(request, deadline)
            return 0
        _manager_scope(request, bounds)
        if args.journal_root is None or args.manifest is None or args.manifest_sha256 is None:
            raise ContractError('RuntimeBlocked', '', 'Original manager/journal/review manifest session is required')
        manifest = Manifest(args.manifest, args.manifest_sha256)
        manifest.verify(args.request)
        expected = host_path(request['windowsRoot']) / request['runId']
        if args.journal_root.resolve() != expected.resolve():
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original journal path differs from the reviewed request')
        def attach(stream):
            return LogicalWriter(args.journal_root, bounds['W'], bounds['diagnosticReserve_bytes'],
                                 request['runId'], request['generation'], request['nonce'], create=False,
                                 service_handles={'service-control/active.claim': stream}, deadline=deadline)
        with claim(expected.parent, dict(native_owner(), nonce=request['nonce']), writer_factory=attach,
                   retain_charged=True, release_check=lambda: deadline.remaining(time.monotonic()),
                   deadline=deadline) as writer:
            channel = FdChannel(0, 1, deadline)
            session = open_session(args.request, manifest, writer, deadline, control=channel)
            return session.serve(channel, args.phase)
    except (ContractError, OSError, ValueError, ServiceFailure) as exc:
        reply = {'status': 'blocked', 'solverLaunches': 0, 'runtimeReady': False, 'reason': str(exc)}
        if session is not None:
            try:
                cutoff = session.cutoff
                SharedLogs(session.writer, session.bounds['budget']['log_bytes'], deadline=cutoff).append(
                    'manager', 'control/maintenance.errors', encoded(reply), deadline=cutoff)
            except (ContractError, OSError, ServiceFailure):
                return 3
        print(encoded(reply).decode(), end='')
        return 3


if __name__ == '__main__':
    raise SystemExit(main())
