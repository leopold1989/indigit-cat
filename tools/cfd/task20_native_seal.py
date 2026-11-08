"""Native protected-reader seal operation; replies are evidence, never capability."""
from __future__ import annotations

import os
from pathlib import Path
import select
import time
import uuid
import threading
from typing import Callable

from tools.cfd.contracts import ContractError, Record, closed, digest, encoded, read_bytes, strict_json
from tools.cfd.task20_authority import protected_bytes, read_runtime_policy, require_reader_authority
from tools.cfd.task20_configuration import load_configuration, verify_dependencies, verify_loaded_closure
from tools.cfd.task20_protocol import (Deadline, DeadlineGuard, FdChannel, Owner, SEAL_BINDINGS,
                                       TighteningDeadline, check_inspector_identity, inspector_cgroup_path, seal_request)


class InspectorAckRouter:
    """Deliver one exact helper ACK from the inspector's sole control reader."""

    def __init__(self, owner: Owner, channel: FdChannel,
                 cancellation_guard: TighteningDeadline | None = None):
        self.owner, self.channel = owner, channel
        self._cancellation_guard = cancellation_guard
        self._lock = threading.Lock()
        self._ready = threading.Event()
        self._expected: Record | None = None
        self._ack: Record | None = None
        self._deadline: DeadlineGuard | None = None
        self._failure: ContractError | None = None
        self._invalid = False
        self._query_active = False
        self._cancel_deadline: Deadline | None = None

    def accept(self, frame: Record) -> None:
        cancellation = None
        try:
            self.owner.require(frame)
            match frame.get('action'):
                case 'cancel':
                    closed(frame, 'action jobId runId generation nonce')
                    raise ContractError('Cancelled', '', 'Cancellation observed during native inspection')
                case 'cancel_deadline':
                    closed(frame, 'action jobId runId generation nonce guestDeadline_s')
                    cancellation = Deadline(frame['guestDeadline_s'], 0)
                    raise ContractError('Cancelled', '', 'Cancellation observed during native inspection')
            with self._lock:
                expected = self._expected
                if (self._invalid or self._failure is not None or expected is None or self._ack is not None
                        or frame.keys() != expected.keys()
                        or any(type(frame[key]) is not type(expected[key]) or frame[key] != expected[key]
                               for key in expected)):
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unexpected or mismatched inspector helper ACK')
                self._deadline.remaining(time.monotonic())
                self._ack = dict(frame)
                self._deadline.remaining(time.monotonic())
                self._ready.set()
        except ContractError as error:
            with self._lock:
                if cancellation is not None:
                    self._cancel_deadline = Deadline(
                        min((self._cancel_deadline or cancellation).end, cancellation.end), 0)
                    if self._cancellation_guard is not None:
                        self._cancellation_guard.shorten(self._cancel_deadline)
                self._failure = error
                self._ready.set()
            raise

    def begin_query(self, deadline: DeadlineGuard) -> None:
        with self._lock:
            deadline.remaining(time.monotonic())
            if self._failure is not None:
                raise self._failure
            if self._invalid or self._query_active:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Inspector helper query is unavailable')
            self._query_active = True

    def end_query(self) -> None:
        with self._lock:
            self._query_active = False

    def fail_control(self, error: ContractError) -> bool:
        with self._lock:
            if self._failure is None:
                self._failure = error
            self._invalid = True
            self._ready.set()
            return self._query_active

    def failed_active_query(self) -> bool:
        with self._lock:
            return self._query_active and self._failure is not None

    def query_stop_deadline(self, original: DeadlineGuard) -> Deadline | None:
        with self._lock:
            if not self._query_active or self._failure is None:
                return None
            end = original.end
            if self._cancel_deadline is not None:
                end = min(end, self._cancel_deadline.end)
            return Deadline(end, 0)

    def exchange(self, frame: Record, expected: Record, deadline: DeadlineGuard) -> Record:
        try:
            with self._lock:
                if self._invalid or self._failure is not None or self._expected is not None or self._ack is not None:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Inspector helper ACK transaction is unavailable')
                self.owner.require(expected)
                deadline.remaining(time.monotonic())
                self._expected, self._deadline = dict(expected), deadline
                self._ready.clear()
            self.channel.send(frame, pulse=lambda: self.check(deadline))
            while True:
                remaining = deadline.remaining(time.monotonic())
                self._ready.wait(min(.05, remaining))
                with self._lock:
                    if self._failure is not None:
                        raise self._failure
                    if self._ack is not None:
                        deadline.remaining(time.monotonic())
                        acknowledgement = self._ack
                        self._expected = self._ack = self._deadline = None
                        self._ready.clear()
                        return acknowledgement
        except BaseException:
            with self._lock:
                self._invalid = True
                self._ready.set()
            raise

    def check(self, deadline: DeadlineGuard) -> None:
        deadline.remaining(time.monotonic())
        with self._lock:
            if self._failure is not None:
                raise self._failure
            if self._invalid:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Inspector helper ACK transaction is unavailable')
        deadline.remaining(time.monotonic())

    def require_idle(self) -> None:
        with self._lock:
            if (self._invalid or self._failure is not None or self._expected is not None
                    or self._ack is not None or self._query_active):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Inspector helper ACK transaction remains unresolved')


def clock_identity() -> Record:
    return {'bootId': Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
            'timeNamespaceInode': Path('/proc/self/ns/time').stat().st_ino}


def reader_identity() -> Record:
    from tools.cfd.linux_job import process_identity
    me = process_identity(os.getpid())
    return {'bootId': me.boot_id, 'pid': me.pid, 'startTicks': me.start_ticks,
            'uid': os.getuid(), 'gid': os.getgid(), 'sessionId': me.session_id,
            'pgid': me.pgid, 'cgroupPath': me.cgroup_path, 'cgroupInode': me.cgroup_inode,
            'timeNamespaceInode': clock_identity()['timeNamespaceInode']}


def source_manifest(value: Record, root: Path) -> str:
    configuration = load_configuration(value, root)
    verify_dependencies(configuration)
    return digest(encoded([{'path': p, 'sha256': h} for p, h in configuration.dependencies]))


def read_origin(value: Record, binding: Record, root: Path) -> Record:
    configuration = load_configuration(value, root)
    path = Path(configuration.parent) / 'seal-origin.json'
    original = closed(strict_json(protected_bytes(path)),
        'jobId runId generation nonce bootId timeNamespaceInode guestDeadline_s sourceManifestSha256 rootBindingSha256 nativeOwner fdAdmission')
    Owner(value['jobId'], value['runId'], value['generation'], binding['nonce']).require(original)
    clock = clock_identity()
    if any(original[k] != clock[k] for k in ('bootId', 'timeNamespaceInode')):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original native boot/namespace was replaced')
    Deadline(original['guestDeadline_s'], 0).remaining(time.monotonic())
    if original['sourceManifestSha256'] != source_manifest(value, root):
        raise ContractError('HashMismatch', '', 'Original admitted dependency/source manifest changed')
    return original


def native_seal_reply(value: Record, binding: Record, root: Path, request: Record,
                      original: Record, deadline: Deadline, *,
                      query: Callable[[list[str]], bytes] | None = None,
                      pulse: Callable[[], None] | None = None) -> Record:
    """Called only inside the established native private inspection session.

    ReaderAuthority is obtained and consumed here, on the protected reader. The
    host must still prove this exact invocation's endpoint/deployment provenance.
    """
    deadline.remaining(time.monotonic())
    owner = Owner(value['jobId'], value['runId'], value['generation'], binding['nonce'])
    common = 'jobId runId generation nonce operationId sequence challenge ' + SEAL_BINDINGS
    closed(request, 'action ' + common)
    owner.require(request)
    rebuilt = seal_request(owner, {k: request[k] for k in SEAL_BINDINGS.split()},
                           request['operationId'], request['sequence'], request['challenge'])
    if request != rebuilt:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unknown native seal request')
    policy = next(a for a in value['outputArtifacts'] if a['role'] == 'budget_policy')
    policy_data = strict_json(read_bytes(root, policy['path']))
    binding_art = next(a for a in value['inputArtifacts'] if a['role'] == 'service_runtime_binding')
    approval = next(a for a in value['inputArtifacts'] if a['id'] == binding['approvalRef'])
    expected = {'requestSha256': digest(Path(binding['linuxJobPath']).read_bytes()),
        'bindingSha256': binding_art['sha256'], 'approvalSha256': approval['sha256'],
        'policySnapshotHash': policy['sha256'], 'inputInventoryHash': policy_data['inputInventoryHash'],
        'sourceManifestSha256': original['sourceManifestSha256'], 'rootBindingSha256': original['rootBindingSha256']}
    if any(request[k] != expected[k] for k in expected):
        raise ContractError('IdentityMismatch', '', 'Seal admission differs from original request/input/policy/source/root')
    from tools.cfd.linux_job import inspect_native_cleanup
    cleanup = inspect_native_cleanup(value, binding, original['nativeOwner'],
                                     query=query, deadline=deadline, pulse=pulse)
    if not cleanup['controlledEmpty']:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original native payload is not independently empty')
    # No authority-from-record call or imported reader origin exists on the host.
    authority = read_runtime_policy(value, binding, root)
    proof = require_reader_authority(authority)
    identity = check_inspector_identity(value['runId'], reader_identity(), original)
    deadline.remaining(time.monotonic())
    return {'event': 'seal_authority_checked', **{k: request[k] for k in common.split()},
            'authority': proof, 'readerIdentity': identity}


def native_payload_originals(value: Record, binding: Record, root: Path, original: Record,
                             request: Record, deadline: Deadline, *,
                             query: Callable[[list[str]], bytes] | None = None,
                             pulse: Callable[[], None] | None = None) -> Record:
    """Read actual original kernel scopes. Missing coverage remains explicit.

    This is runtime evidence emitted on the same owned inspection transaction,
    never a capability constructed from a result file or case-provided flag.
    """
    from tools.cfd.linux_job import inspect_native_cleanup, process_identity
    deadline.remaining(time.monotonic())
    cleanup = inspect_native_cleanup(value, binding, original['nativeOwner'],
                                     query=query, deadline=deadline, pulse=pulse)
    group = Path('/sys/fs/cgroup') / ('cfdr2' + uuid.UUID(value['runId']).hex + '.slice')
    # The inspector itself is still in N. The final empty/full accounting read
    # belongs to the existing host caller after this owned unit has really exited.
    info = group.stat()
    before = {'cpu.stat': (group/'cpu.stat').read_text(), 'memory.peak': (group/'memory.peak').read_text(),
              'memory.events': (group/'memory.events').read_text(), 'cgroup.events': (group/'cgroup.events').read_text()}
    subjects = [original['nativeOwner']]
    journal_path = Path(load_configuration(value, root).parent) / 'native-payload-exit.json'
    missing = []
    if journal_path.exists():
        raw = protected_bytes(journal_path)
        payload = strict_json(raw)
        payload_identity = {'bytes': len(raw), 'sha256': digest(raw)}
        subjects += payload['nativeActors']
        subjects.append(payload['manager'])
    else:
        payload, payload_identity = None, None
        missing.append('root manager protected final actor inventory')
    exits = []
    for subject in subjects:
        deadline.remaining(time.monotonic())
        alive = False
        try:
            observed = process_identity(subject['pid'])
            alive = (observed.boot_id, observed.start_ticks) == (subject['bootId'], subject['startTicks'])
        except (FileNotFoundError, ProcessLookupError):
            observed = None
        exits.append({'original': subject, 'originalBirthAlive': alive})
        if alive:
            missing.append('original native actor still alive: ' + str(subject['pid']))
    if not cleanup['controlledEmpty']:
        missing.append('original recursive payload group/namespace closure')
    fd_proof = fd_namespace_closure(original, exits, deadline)
    if not fd_proof['allOriginalWritersAndNamespacesClosed']:
        missing.extend(fd_proof['missing'])
    identity = check_inspector_identity(value['runId'], reader_identity(), original)
    target_clock = clock_identity()
    if any(type(target_clock[k]) is not type(identity[k]) or target_clock[k] != identity[k]
           for k in ('bootId', 'timeNamespaceInode')):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native counter target changed original clock identity')
    return {'event': 'seal_native_originals', **{k: request[k] for k in
        ('jobId', 'runId', 'generation', 'nonce', 'operationId', 'sequence', 'challenge')},
        'nativeCleanup': cleanup, 'actorExits': exits, 'protectedPayload': payload,
        'protectedPayloadIdentity': payload_identity,
        'finalCounterTarget': {'group': str(group), 'inode': info.st_ino, **target_clock},
        'prefixCounters': before, 'nativeInspectorPending': identity,
        'fdNamespaceClosure': fd_proof, 'missing': missing, 'runFinal': False}


def fd_namespace_closure(original: Record, exits: list[Record], deadline: Deadline) -> Record:
    """Actual bounded /proc closure scan; denied/racing/unsupported reads fail closed."""
    admission = original['fdAdmission']
    namespace, device = admission['mountNamespaceInode'], admission['payloadDevice']
    missing, scanned, descriptors = [], 0, 0
    if any(item['originalBirthAlive'] for item in exits):
        missing.append('original registered native birth still alive')
    for process in Path('/proc').iterdir():
        if not process.name.isdigit():
            continue
        deadline.remaining(time.monotonic())
        scanned += 1
        if scanned > 8192:
            missing.append('native proc inventory exceeds admitted finite scan')
            break
        try:
            if (process/'ns/mnt').stat().st_ino == namespace:
                missing.append('original mount namespace still has a process: ' + process.name)
            for fd in (process/'fd').iterdir():
                deadline.remaining(time.monotonic())
                descriptors += 1
                if descriptors > 65536:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native descriptor inventory exceeds finite scan')
                try:
                    target = os.readlink(fd)
                    if target == 'mnt:[' + str(namespace) + ']':
                        missing.append('external original namespace descriptor: ' + str(fd))
                    if fd.stat().st_dev == device:
                        missing.append('external original payload descriptor: ' + str(fd))
                except FileNotFoundError:
                    continue
        except (FileNotFoundError, ProcessLookupError):
            continue
        except PermissionError:
            missing.append('unreadable native descriptor/namespace inventory: ' + process.name)
    return {'allOriginalWritersAndNamespacesClosed': not missing,
        'originalNamespaceInode': namespace, 'originalPayloadDevice': device,
        'processesScanned': scanned, 'descriptorsScanned': descriptors,
        'actualReadAt_s': time.monotonic(), 'missing': missing}


def serve_private_inspection(value: Record, binding: Record, root: Path) -> int:
    """Existing inspect action, under its exact admitted finite owned native unit."""
    from tools.cfd.linux_job import process_identity
    from tools.cfd.task20_helper_protocol import (HelperSpoolClient, INSPECTOR_QUERY_LIMIT,
                                                   validate_inspector_helper_argv)
    from tools.cfd.task20_initialization import run_helper
    from tools.cfd.task20_manager import append_inspector_helper
    me = process_identity(os.getpid())
    expected_group = inspector_cgroup_path(value['runId'])
    if me.uid != 0 or me.cgroup_path != expected_group or not os.environ.get('INVOCATION_ID'):
        raise ContractError('RuntimeBlocked', '', 'Private inspector is not the admitted bounded original aggregate unit')
    original = read_origin(value, binding, root)
    configuration = load_configuration(value, root)
    verify_loaded_closure(configuration)
    parent = Path(expected_group).parent
    limits = {'cpu.max': f"{value['budget']['cpuWorkers'] * 100000} 100000",
              'memory.max': str(value['budget']['memory_bytes']), 'memory.swap.max': '0', 'memory.oom.group': '1'}
    if {k: (parent / k).read_text().strip() for k in limits} != limits:
        raise ContractError('RuntimeBlocked', '', 'Private inspector lost original all-phase aggregate limits')
    original_end = Deadline(original['guestDeadline_s'], 0)
    channel = FdChannel(0, 1, original_end)
    first = closed(channel.receive(), 'action jobId runId generation nonce sampleNonce')
    owner = Owner(value['jobId'], value['runId'], value['generation'], binding['nonce'])
    owner.require(first)
    if first['action'] != 'deadline_sample_request':
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private inspection requires original deadline envelope')
    identity = check_inspector_identity(value['runId'], reader_identity(), original)
    channel.send({'event': 'deadline_sample', **owner.frame(), 'sampleNonce': first['sampleNonce'],
        **clock_identity(), 'guestMonotonic_s': time.monotonic(), 'readerIdentity': identity})
    grant = closed(channel.receive(), 'action jobId runId generation nonce sampleNonce guestDeadline_s')
    owner.require(grant)
    if grant['action'] != 'deadline_grant' or grant['sampleNonce'] != first['sampleNonce']:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private clock grant replay/mismatch')
    proposed = Deadline(grant['guestDeadline_s'], 0)
    # Clock transfer can shrink the already-established original DG, never widen it.
    channel.deadline = Deadline(min(original_end.end, proposed.end), 0)
    channel.deadline.remaining(time.monotonic())
    request = channel.receive()
    control = FdChannel(channel.read_fd, channel.write_fd, channel.deadline)
    control.deadline = TighteningDeadline(channel.deadline)
    channel.deadline = control.deadline
    control.pending, channel.pending = channel.pending, b''
    router = InspectorAckRouter(owner, channel, control.deadline)

    def reject_queued_control() -> None:
        if control.pending or select.select([control.read_fd], [], [], 0)[0]:
            router.accept(control.receive())

    reject_queued_control()
    stopped = threading.Event()
    control.interrupted = stopped.is_set

    def watch() -> None:
        unwinding = False

        def wait_for_unwind() -> None:
            try:
                while not stopped.is_set():
                    remaining = control.deadline.remaining(time.monotonic())
                    stopped.wait(min(.05, remaining))
            except ContractError:
                if not stopped.is_set():
                    os._exit(8)

        while not stopped.is_set():
            try:
                frame = control.receive()
            except (ContractError, OSError) as error:
                if stopped.is_set():
                    if isinstance(error, ContractError) and error.code == 'Cancelled':
                        return
                    os._exit(8)
                failure = error if isinstance(error, ContractError) else ContractError(
                    'OwnershipOrRecoveryUnknown', '', 'Native inspector control read failed')
                if router.fail_control(failure):
                    wait_for_unwind()
                    return
                os._exit(4 if failure.code == 'Cancelled' else 8)
            try:
                router.accept(frame)
            except ContractError as error:
                if stopped.is_set():
                    if error.code == 'Cancelled' and unwinding:
                        return
                    os._exit(4 if error.code == 'Cancelled' else 8)
                if not router.failed_active_query():
                    os._exit(4 if error.code == 'Cancelled' else 8)
                unwinding = True
    watcher = threading.Thread(target=watch, name='task20-native-inspection-control', daemon=False)
    watcher.start()
    try:
        client = HelperSpoolClient(owner, router.exchange,
            lambda stream, raw, end, previous: append_inspector_helper(
                configuration, stream, raw, end, previous=previous), configuration.file_bytes)
        query_count = 0

        def pulse() -> None:
            router.check(channel.deadline)

        def query(argv: list[str]) -> bytes:
            nonlocal query_count
            pulse()
            validate_inspector_helper_argv(owner, argv)
            helper = configuration.manager_helper
            if helper is None:
                raise ContractError('RuntimeBlocked', '', 'Original inspector helper pin is missing')
            if query_count >= INSPECTOR_QUERY_LIMIT:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Inspector helper query inventory is exhausted')
            program = {'path': helper.path, 'resolved': helper.resolved,
                       'bytes': helper.size, 'sha256': helper.sha256}
            router.begin_query(channel.deadline)
            try:
                query_count += 1
                result = run_helper(argv, client, channel.deadline, program=program, pulse=pulse,
                                    stop_deadline=lambda: router.query_stop_deadline(channel.deadline),
                                    stop_direct_on_cancel=True)
                pulse()
                return result
            finally:
                router.end_query()

        channel.max_bytes = 1048576
        originals = native_payload_originals(value, binding, root, original, request, channel.deadline,
                                              query=query, pulse=pulse)
        reply = native_seal_reply(value, binding, root, request, original, channel.deadline,
                                 query=query, pulse=pulse)
    finally:
        stopped.set()
        watcher.join(timeout=max(0, channel.deadline.end - time.monotonic()))
        if watcher.is_alive():
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native inspector control reader did not join')
    control.interrupted = lambda: False
    reject_queued_control()
    router.require_idle()
    channel.send(originals)
    channel.send(reply)
    return 0
