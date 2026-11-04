"""Native protected-reader seal operation; replies are evidence, never capability."""
from __future__ import annotations

import os
from pathlib import Path
import time
import uuid
import threading

from tools.cfd.contracts import ContractError, Record, closed, digest, encoded, read_bytes, strict_json
from tools.cfd.task20_authority import protected_bytes, read_runtime_policy, require_reader_authority
from tools.cfd.task20_configuration import load_configuration, verify_dependencies, verify_loaded_closure
from tools.cfd.task20_protocol import Deadline, FdChannel, Owner, SEAL_BINDINGS, seal_request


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
                      original: Record, deadline: Deadline) -> Record:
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
    cleanup = inspect_native_cleanup(value, binding, original['nativeOwner'])
    if not cleanup['controlledEmpty']:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original native payload is not independently empty')
    # No authority-from-record call or imported reader origin exists on the host.
    authority = read_runtime_policy(value, binding, root)
    proof = require_reader_authority(authority)
    identity = reader_identity()
    if any(identity[k] != original[k] for k in ('bootId', 'timeNamespaceInode')):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Protected reader changed original clock identity')
    deadline.remaining(time.monotonic())
    return {'event': 'seal_authority_checked', **{k: request[k] for k in common.split()},
            'authority': proof, 'readerIdentity': identity}


def native_payload_originals(value: Record, binding: Record, root: Path, original: Record,
                             request: Record, deadline: Deadline) -> Record:
    """Read actual original kernel scopes. Missing coverage remains explicit.

    This is runtime evidence emitted on the same owned inspection transaction,
    never a capability constructed from a result file or case-provided flag.
    """
    from tools.cfd.linux_job import inspect_native_cleanup, process_identity
    deadline.remaining(time.monotonic())
    cleanup = inspect_native_cleanup(value, binding, original['nativeOwner'])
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
    return {'event': 'seal_native_originals', **{k: request[k] for k in
        ('jobId', 'runId', 'generation', 'nonce', 'operationId', 'sequence', 'challenge')},
        'nativeCleanup': cleanup, 'actorExits': exits, 'protectedPayload': payload,
        'protectedPayloadIdentity': payload_identity,
        'finalCounterTarget': {'group': str(group), 'inode': info.st_ino, **clock_identity()},
        'prefixCounters': before, 'nativeInspectorPending': reader_identity(),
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
    me = process_identity(os.getpid())
    nonce = uuid.UUID(value['runId']).hex
    expected_group = '/sys/fs/cgroup/cfdr2' + nonce + '.slice/cfdinspect' + nonce + '.service'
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
    channel.send({'event': 'deadline_sample', **owner.frame(), 'sampleNonce': first['sampleNonce'],
        **clock_identity(), 'guestMonotonic_s': time.monotonic()})
    grant = closed(channel.receive(), 'action jobId runId generation nonce sampleNonce guestDeadline_s')
    owner.require(grant)
    if grant['action'] != 'deadline_grant' or grant['sampleNonce'] != first['sampleNonce']:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private clock grant replay/mismatch')
    proposed = Deadline(grant['guestDeadline_s'], 0)
    # Clock transfer can shrink the already-established original DG, never widen it.
    channel.deadline = Deadline(min(original_end.end, proposed.end), 0)
    channel.deadline.remaining(time.monotonic())
    request = channel.receive()
    stopped = threading.Event()
    def watch() -> None:
        control = FdChannel(0, 1, channel.deadline)
        control.interrupted = stopped.is_set
        try:
            while not stopped.is_set():
                frame = control.receive()
                owner.require(frame)
                if frame.get('action') not in ('cancel', 'cancel_deadline'):
                    os._exit(8)
                # Only this directly owned read-only native inspector exits.
                # No PID/UID sweep, signal to another actor or new grace window.
                os._exit(4)
        except (ContractError, OSError):
            if not stopped.is_set():
                os._exit(8)
    watcher = threading.Thread(target=watch, name='task20-native-inspection-control', daemon=False)
    watcher.start()
    try:
        channel.max_bytes = 1048576
        originals = native_payload_originals(value, binding, root, original, request, channel.deadline)
        reply = native_seal_reply(value, binding, root, request, original, channel.deadline)
    finally:
        stopped.set()
        watcher.join(timeout=max(0, channel.deadline.end - time.monotonic()))
        if watcher.is_alive():
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native inspector control reader did not join')
    channel.send(originals)
    channel.send(reply)
    return 0
