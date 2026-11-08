"""Nonprivileged finite maintenance preparation; never an apply authorization."""
from __future__ import annotations

import argparse
import math
from pathlib import Path, PurePosixPath, PureWindowsPath
import sys
import uuid

from tools.cfd.contracts import ContractError, Record, closed, digest, encoded, strict_json
from tools.cfd.task20_helper_protocol import (EXTERNAL_SPOOL_NAMES, INSPECTOR_QUERY_LIMIT,
                                               spool_directory_bytes, spool_segment_count, spool_segment_name)


def preparation(value: Record, source: Path) -> Record:
    sources = [source / 'tools/cfd' / name for name in ('job.py', 'linux_job.py', 'contracts.py')]
    sources += sorted((source / 'tools/cfd').glob('task20_*.py'))
    return {'kind': 'task20-environment-action-preparation', 'applied': False, 'runtimeReady': False,
            'status': 'candidate_incomplete_do_not_apply', 'jobId': value['jobId'], 'runId': value['runId'],
            'candidate': 'fresh DynamicUser/private persistent finite ext4/root registry',
            'sourceClosure': [{'sourcePath': str(p.resolve()), 'sha256': digest(p.read_bytes())} for p in sources],
            'candidateManagerArgv': [], 'automaticApply': False, 'rootSolverAllowed': False,
            'notConfigured': ['registry-pinned runtime_configuration and dependency closure',
                              'actual image/N/block/directory/external bounds and all-writer capability receipts',
                              'fresh HELLO/kernel identity, original deadline and aggregate slice readbacks',
                              'Windows writer and full cleanup/publication capability receipts'],
            'bundleEntry': 'tools.cfd.task20_configuration.review_bundle',
            'rollback': 'Original owner identity and empty-group proof, retain raw/pending charges; no shared mutation'}


def derive_request(value: Record) -> Record:
    """Derive requested envelopes from a finite file/API probe, not a case fixture."""
    closed(value, 'purpose jobId runId generation nonce maintainerRole sourceRoot windowsRoot dependencyInput workload')
    if value['purpose'] != 'runtime-proof-only' or type(value['generation']) is not int or value['generation'] != 0:
        raise ContractError('RuntimeBlocked', '', 'Only fresh maintenance capability probes are prepared')
    if any(not isinstance(value[k], str) or not value[k] for k in
           ('jobId', 'runId', 'nonce', 'maintainerRole', 'sourceRoot', 'windowsRoot')):
        raise ContractError('InvalidType', '', 'Explicit maintenance identity, role and path text required')
    for key in ('jobId', 'runId', 'nonce'):
        try:
            canonical = str(uuid.UUID(value[key]))
        except ValueError as exc:
            raise ContractError('IdentityMismatch', '', 'Malformed maintenance identity') from exc
        if canonical != value[key]:
            raise ContractError('IdentityMismatch', '', 'Fresh canonical maintenance identity required')
    if not value['maintainerRole'] or not PureWindowsPath(value['sourceRoot']).is_absolute() or not PureWindowsPath(value['windowsRoot']).is_absolute():
        raise ContractError('UnsafePath', '', 'Explicit maintainer role and absolute source/Windows roots required')
    work = closed(value['workload'], 'fileBytes fileCount directoryCount entriesPerDirectory blockBytes metadataBlocks inodeBytes inodeReserve')
    if any(type(work[k]) is not int or work[k] <= 0 for k in work):
        raise ContractError('InvalidType', '', 'Finite positive integer probe inventory required')
    b = work['blockBytes']
    if (b != 4096 or work['inodeBytes'] != 256 or work['fileCount'] > 32 or work['directoryCount'] > 16
            or work['entriesPerDirectory'] > 64 or work['fileBytes'] > 67108864
            or work['metadataBlocks'] > 65536 or work['inodeReserve'] > 1024):
        raise ContractError('RuntimeBlocked', '', 'Outside the finite ext4 capability-probe profile')
    align = lambda size: (size + b - 1) // b * b
    # Include two read-only inspector queries in the same finite manager grant.
    # The grant also charges framing/copies and may be exhausted before all calls.
    helper_streams, stream_bound, control_frames = 2 * (2 * 8 + 14 + INSPECTOR_QUERY_LIMIT), 32768, 64
    manager_log = helper_streams * stream_bound + control_frames * 4096
    native_log = 32 * 4096
    f = align(max(work['fileBytes'], 2 * b))
    spool_segments = spool_segment_count(f, manager_log)
    d = align(max(4 * b, work['entriesPerDirectory'] * 264,
                  spool_directory_bytes(f, manager_log, b)))
    n_request = math.ceil((work['inodeReserve'] + work['fileCount'] + work['directoryCount'] + 2) / (b // 256)) * (b // 256)
    image = align(work['metadataBlocks'] * b + work['fileCount'] * f + (work['directoryCount'] + 2) * d + n_request * 256)
    # This is a conservative requested inode ceiling, never f_files readback.
    n_ceiling = image // 256
    h = '/var/lib/vehicle-cfd-owned/' + value['runId']
    external = [{'path': h + suffix, 'kind': 'directory', 'maxBytes': d}
                for suffix in ('', '/payload.fs', '/controller-root')]
    external += [{'path': h + '/' + name, 'kind': 'regular', 'maxBytes': count}
                 for name, count in (('initialization.json', 8192), ('collection.json', 65536),
                                     ('rollback.json', 8192), ('diagnostic.raw', 8192),
                                     ('seal-origin.json', manager_log), ('native-payload-exit.json', manager_log))]
    external += [{'path': h + '/' + spool_segment_name(name, index), 'kind': 'regular',
                  'maxBytes': min(f, manager_log - index * f)}
                 for name in EXTERNAL_SPOOL_NAMES for index in range(spool_segments)]
    dependency_input = closed(value['dependencyInput'], 'path sha256')
    if any(not isinstance(dependency_input[k], str) for k in ('path', 'sha256')):
        raise ContractError('InvalidType', '', 'Dependency inventory path/hash text required')
    dep_path = host_path(dependency_input['path'])
    raw = dep_path.read_bytes()
    if digest(raw) != dependency_input['sha256']:
        raise ContractError('HashMismatch', '', 'Historical dependency input changed')
    dependencies = strict_json(raw, object_required=False)
    if not isinstance(dependencies, list) or not dependencies:
        raise ContractError('RuntimeBlocked', '', 'Pinned historical dependency input must be nonempty')
    directories, seen = set(), set()
    for dep in dependencies:
        if set(dep) == {'path', 'resolved', 'bytes', 'sha256', 'device', 'inode', 'uid', 'mode'}:
            closed(dep, 'path resolved bytes sha256 device inode uid mode')
            if (any(type(dep[k]) is not int or dep[k] < 0 for k in ('device', 'inode', 'uid'))
                    or not isinstance(dep['mode'], str) or not dep['mode'].startswith('0o')
                    or any(c not in '01234567' for c in dep['mode'][2:])):
                raise ContractError('InvalidType', '', 'Historical file identity metadata is malformed')
        else:
            closed(dep, 'path resolved bytes sha256')
        if (any(not isinstance(dep[k], str) for k in ('path', 'resolved', 'sha256'))
                or dep['path'] in seen or type(dep['bytes']) is not int or dep['bytes'] < 0):
            raise ContractError('InvalidType', '', 'Exact dependency resolved path and byte length required')
        seen.add(dep['path'])
        resolved = PurePosixPath(dep['resolved'])
        if not resolved.is_absolute() or '..' in resolved.parts:
            raise ContractError('UnsafePath', '', 'Exact resolved dependency path required')
        path = PurePosixPath(dep['path'])
        if (not path.is_absolute() or '..' in path.parts or len(dep['sha256']) != 64
                or any(c not in '0123456789abcdef' for c in dep['sha256'])):
            raise ContractError('UnsafePath', '', 'Exact dependency path/hash required')
        for entry_path in (path, resolved):
            for parent in entry_path.parents:
                text = parent.as_posix()
                if text != '/':
                    directories.add(h + '/controller-root' + text)
    source_linux = linux_path(value['sourceRoot'])
    for source in sorted((host_path(value['sourceRoot']) / 'tools/cfd').glob('*.py')):
        target = source_linux + '/tools/cfd/' + source.name
        for parent in PurePosixPath(target).parents:
            if str(parent) != '/':
                directories.add(h + '/controller-root' + parent.as_posix())
    dependency_linux = linux_path(dependency_input['path'])
    for parent in PurePosixPath(dependency_linux).parents:
        if str(parent) != '/':
            directories.add(h + '/controller-root' + parent.as_posix())
    directories.update(h + '/controller-root' + suffix for suffix in ('/job', '/tmp', '/var', '/var/tmp', '/dev', '/dev/shm', '/run', '/proc', '/sys', '/cfd-maintenance'))
    external += [{'path': path, 'kind': 'directory', 'maxBytes': d} for path in sorted(directories)]
    if len(external) > 4096:
        raise ContractError('RuntimeBlocked', '', 'Finite external inventory exceeds the JSON array bound')
    c_linux = sum(row['maxBytes'] for row in external)
    linux = image + n_ceiling * max(f, d) + c_linux
    copy_bytes = image + n_ceiling * f
    log_bytes = manager_log + native_log
    event_floor = len(encoded({'event': 'owner'}))
    journal_operations = (2 * math.ceil(copy_bytes / 32768) + control_frames + 128
                          + 2 * log_bytes + 2 * math.ceil(log_bytes / event_floor))
    journal_bound = journal_operations * 2 * 4096
    windows = 2 * copy_bytes + journal_bound + manager_log + native_log + 65536
    if linux + windows > 53687091200 or manager_log + native_log > 67108864:
        raise ContractError('RuntimeBlocked', '', 'Derived maintenance request exceeds frozen aggregate maxima')
    result = {'purpose': value['purpose'], 'P_request': image, 'N_request': n_request, 'N_ceiling': n_ceiling,
            'b_request': b, 'f': f, 'k': d // 1024, 'd': d, 'C_linux': c_linux, 'L': linux, 'W': windows,
            'externalInventory': external, 'copyBytesOneGeneration': copy_bytes, 'overlappingCopies': 2,
            'journalOperationsBound': journal_operations, 'journalRecordBytesBound': 4096, 'journalBytesBound': journal_bound,
            'diagnosticReserve_bytes': 65536, 'managerLog_bytes': manager_log, 'nativeLog_bytes': native_log,
            'budget': {'wall_s': 120, 'solverWall_s': 0, 'solverCalls': 0, 'modelCalls': 0, 'cpuWorkers': 1,
                       'memory_bytes': 268435456, 'output_bytes': linux + windows,
                       'log_bytes': manager_log + native_log, 'cancelGrace_s': 5, 'concurrency': 1, 'cases': 1},
            'postApply': {name: None for name in ('N_actual', 'b_actual', 'features', 'uuid', 'mountId', 'loopDevice',
                         'uid', 'gid', 'InvocationID', 'pidBirth', 'registrySha256', 'clockError_s', 'managerStopBound_s',
                         'fullFlushChain', 'windowsWriterScope')},
            'dependencyInputSha256': digest(raw), 'dependencyInputStatus': 'historical pins; current target recheck mandatory'}
    strict_json(encoded(result))
    return result


def linux_path(text: str) -> str:
    path = PureWindowsPath(text)
    drive = path.drive
    if drive.startswith(chr(92) * 2 + '?' + chr(92)):
        drive = drive[4:]
    if len(drive) != 2 or drive[1] != ':' or not drive[0].isalpha():
        raise ContractError('UnsafePath', '', 'A concrete local Windows drive mapping is required')
    return '/mnt/' + drive[0].lower() + '/' + '/'.join(path.parts[1:])


def host_path(text: str) -> Path:
    if sys.platform == 'linux' and PureWindowsPath(text).is_absolute():
        return Path(linux_path(text))
    return Path(text)


def prepare_bundle(request_path: Path, output: Path) -> Record:
    """Only read source/input bytes and create a review directory; no subprocesses."""
    request_raw = request_path.read_bytes()
    value = strict_json(request_raw)
    derived = derive_request(value)
    source = Path(value['sourceRoot'])
    sources = sorted((source / 'tools/cfd').glob('*.py'))
    manifest = [{'path': str(p.resolve()), 'bytes': p.stat().st_size, 'sha256': digest(p.read_bytes())} for p in sources]
    if not manifest:
        raise ContractError('RuntimeBlocked', '', 'Concrete source closure is missing')
    dependencies = strict_json(Path(value['dependencyInput']['path']).read_bytes(), object_required=False)
    nonce = uuid.UUID(value['runId']).hex
    h = '/var/lib/vehicle-cfd-owned/' + value['runId']
    helper = linux_path(str(source / 'tools/cfd/task20_initialization.py'))
    request_linux = linux_path(str(request_path))
    phase_argv = {phase: ['/usr/bin/python3.12', '-I', '-S', '-B', helper, phase, '--request', request_linux]
                  for phase in ('initialize', 'probe', 'collect', 'rollback')}
    owned = {'parent': h, 'image': h + '/payload.img', 'mount': h + '/payload.fs',
             'controllerRoot': h + '/controller-root', 'managerUnit': 'cfdmgr' + nonce + '.service',
             'nativeUnit': 'cfdjob' + nonce + '.service', 'slice': 'cfdr2' + nonce + '.slice',
             'registry': '/etc/vehicle-cfd/runtime-policy.json', 'registryConfigId': 'maintenance-' + value['runId'],
             'windowsRoot': value['windowsRoot'], 'windowsRunRoot': str(Path(value['windowsRoot']) / value['runId'])}
    from tools.cfd.task20_initialization import initialization_argv, MKFS_CONFIG
    document = {'kind': 'runtime-proof-only-preparation', 'applied': False, 'runtimeReady': False,
                'applyReady': False, 'requestSha256': digest(request_raw), 'maintainerRole': value['maintainerRole'],
                'maintainerAssigned': False, 'owned': owned, 'phaseArgv': phase_argv,
                'initializationArgv': initialization_argv(value, derived), 'resourceDerivation': derived,
                'logRoutes': {'allRootHelpersAndTransport': 'manager grant / original LogicalWriter journal',
                              'allNativeProbes': 'native grant / same journal', 'journaldRawTee': False},
                'rollback': ['verify original run/nonce, boot, PID birth, both InvocationIDs/cgroup inodes and all FD/thread exits',
                             'preserve image, raw, partial, journal and pending reservations; no refunds',
                             'ordinary unmount exact recorded mountId; detach only same backing dev/inode and loop references',
                             'release nativeUnit and managerUnit only with separate empty/identity receipts, then owned slice',
                             'revoke only exact registry entry with prior bytes/hash retained; preserve unrelated entries'],
                'collectionFinalization': ['freeze every phase argv/exit/stdout/stderr and actual identity before and after',
                    'validate actual geometry and external inventory; recompute P+N_actual*max(f,d)+C_linux<=L; mismatch stops',
                    'collect all-writer/namespace/FD/filter/FSIZE/growth/CPU/memory/oom and Windows exit/publication originals',
                    'unsupported clock/stop/flush guarantees remain unavailable; samples are not hard bounds',
                    'only actual receipts may populate live Configuration, binding Artifacts and registry evidence hashes',
                    'retain public start guard; runtime/science/full seal never follow from this preparation']}
    output.mkdir(exist_ok=False, parents=True)
    (output / 'owned-apply-rollback.json').write_bytes(encoded(document))
    (output / 'mke2fs.conf').write_bytes(MKFS_CONFIG)
    manifest_raw = encoded({'source': manifest, 'targetDependencies': dependencies,
        'request': {'path': str(request_path), 'bytes': len(request_raw), 'sha256': digest(request_raw)},
        'resources': [{'path': str(output / 'mke2fs.conf'), 'bytes': len(MKFS_CONFIG), 'sha256': digest(MKFS_CONFIG)},
                      {'path': value['dependencyInput']['path'], 'bytes': Path(value['dependencyInput']['path']).stat().st_size, 'sha256': value['dependencyInput']['sha256']}],
        'dependencyProvenance': value['dependencyInput'], 'currentTargetVerified': False,
        'requiredTargetResources': ['Python 3.12 encodings/import and imported stdlib source/extensions',
                                    'ELF loader and transitive shared libraries', 'systemd NSS/DynamicUser dependencies',
                                    'fixed source files, request, dependency inventory and mke2fs.conf'],
        'unreadTargetInputs': ['current target runtime resource closure and effective mkfs feature readback']})
    (output / 'source-dependency-manifest.json').write_bytes(manifest_raw)
    session_flags = ['--journal-root', linux_path(str(Path(value['windowsRoot']) / value['runId'])),
                     '--manifest', linux_path(str(output / 'source-dependency-manifest.json')),
                     '--manifest-sha256', digest(manifest_raw)]
    document['managerSessionArgvPrefix'] = phase_argv['initialize'] + session_flags + ['--deadline-s']
    document['deadlineArgument'] = 'append the original already-sampled guest absolute monotonic end; never now+wall at a later phase'
    document['phaseControlFrames'] = [{'action': phase, **{k: value[k] for k in ('jobId', 'runId', 'generation', 'nonce')},
                                       'requestSha256': digest(request_raw)} for phase in ('probe', 'collect', 'rollback')]
    document['phaseSessionRule'] = 'One live original root manager parses private inherited stdio; standalone phase JSON cannot attach or restart it'
    document['journalPrerequisite'] = 'original LogicalWriter already bootstrapped with W/reserve/run/generation/nonce; no phase creates it'
    (output / 'owned-apply-rollback.json').write_bytes(encoded(document))
    (output / 'authority-entry-template.json').write_bytes(encoded({'configId': owned['registryConfigId'],
        **{k: value[k] for k in ('jobId', 'runId', 'generation')}, 'bindingSha256': None, 'approvalSha256': None,
        'evidence': None, 'installable': False, 'reason': 'Finalize exact Artifact hashes only from authorized Task25 originals'}))
    (output / 'resource-derivation.json').write_bytes(encoded(derived))
    (output / 'README.md').write_text(
        'Runtime-proof-only review package. PREPARED ONLY; no environment authorization or runtime readiness.\n'
        'The named Task25 maintainer role still needs a registered person/session and scoped user authorization.\n'
        'All numeric envelopes are derived requests; post-apply facts are null. Target dependency pins are historical inputs.\n'
        'The helper operations require an already owned aggregate manager, original journal/deadline and real owner receipts.\n'
        'managerSessionArgvPrefix attaches the existing journal once, with the original absolute end appended.\n'
        'Send phaseControlFrames on its private inherited stdin. No phase resets the journal, grant or deadline; no solver route exists.\n'
        'Full source/target closure, clock/stop support, native limits, Windows scope and full flush-chain remain unproven.\n', encoding='utf-8')
    return {'status': 'prepared_only', 'runtimeReady': False, 'solverLaunches': 0, 'rootApply': False,
            'requestSha256': digest(request_raw), 'output': str(output), 'requestedOutput_bytes': derived['L'] + derived['W']}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare',))
    parser.add_argument('--request', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        if not args.request.is_absolute() or not args.output.is_absolute():
            raise ContractError('UnsafePath', '', 'Explicit absolute preparation paths required')
        print(encoded(prepare_bundle(args.request, args.output)).decode('utf-8'), end='')
        return 0
    except (ContractError, OSError, ValueError) as exc:
        print(encoded({'status': 'blocked', 'runtimeReady': False, 'solverLaunches': 0, 'reason': str(exc)}).decode('utf-8'), end='')
        return 3


if __name__ == '__main__':
    raise SystemExit(main())
