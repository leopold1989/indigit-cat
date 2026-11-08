"""Closed candidate configuration and inert, exact apply/rollback inventories."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
import math
import re
from typing import Final, Protocol
import uuid

from tools.cfd.contracts import ContractError, Record, closed, digest, encoded, read_bytes, strict_json

DENIED: Final = ('symlink', 'symlinkat', 'link', 'linkat', 'unlink', 'unlinkat', 'rename', 'renameat',
                 'renameat2', 'mknod', 'mknodat', 'fallocate', 'copy_file_range', 'sendfile', 'splice',
                 'tee', 'vmsplice', 'io_setup', 'io_submit', 'io_uring_setup', 'mount', 'umount2',
                 'pivot_root', 'open_by_handle_at', 'ptrace', 'process_vm_writev', 'socket', 'socketpair', 'ioctl')


@dataclass(frozen=True, slots=True)
class ManagerHelper:
    path: str
    resolved: str
    size: int
    sha256: str


@dataclass(frozen=True, slots=True)
class Configuration:
    run_id: str
    image_bytes: int
    inodes: int
    block_bytes: int
    file_bytes: int
    directory_bytes: int
    external_bytes: int
    linux_bytes: int
    windows_bytes: int
    manager_log_bytes: int
    clock_error_s: float
    stop_bound_s: float
    dependencies: tuple[tuple[str, str], ...]
    manager_helper: ManagerHelper | None = None

    @property
    def parent(self) -> str:
        return '/var/lib/vehicle-cfd-owned/' + self.run_id

    @property
    def logical_bound(self) -> int:
        return self.image_bytes + self.inodes * max(self.file_bytes, self.directory_bytes) + self.external_bytes


def parse_configuration(raw: bytes, budget: Record) -> Configuration:
    """No guessed capacity, clock tolerance, dependency or external-writer values."""
    document = strict_json(raw)
    keys = 'runId imageBytes inodes blockBytes fileLimit_bytes directoryLimit_bytes externalBound_bytes linuxPartition_bytes windowsPartition_bytes managerLog_bytes clockError_s managerStopBound_s dependencies'
    if isinstance(document, dict) and 'managerHelper' in document:
        keys += ' managerHelper'
    value = closed(document, keys)
    if str(uuid.UUID(value['runId'])) != value['runId']:
        raise ContractError('IdentityMismatch', '/configuration/runId', 'Canonical run required')
    names = ('imageBytes', 'inodes', 'blockBytes', 'fileLimit_bytes', 'directoryLimit_bytes',
             'externalBound_bytes', 'linuxPartition_bytes', 'windowsPartition_bytes', 'managerLog_bytes')
    if any(type(value[k]) is not int or value[k] <= 0 for k in names):
        raise ContractError('InvalidType', '/configuration', 'Explicit positive measured/requested storage values required')
    if (value['blockBytes'] not in (1024, 2048, 4096) or value['directoryLimit_bytes'] % value['blockBytes']
            or value['directoryLimit_bytes'] % 1024 or value['imageBytes'] % value['blockBytes']):
        raise ContractError('RuntimeBlocked', '/configuration', 'Image and directory must align to actual block size')
    for name in ('clockError_s', 'managerStopBound_s'):
        if type(value[name]) not in (int, float) or not math.isfinite(value[name]) or value[name] < 0:
            raise ContractError('InvalidType', '/configuration/' + name, 'Measured finite time bound required')
    if not 0 < value['managerStopBound_s'] <= budget['cancelGrace_s']:
        raise ContractError('RuntimeBlocked', '/configuration', 'Stop plus proof must fit original cancellation grace')
    if value['managerLog_bytes'] >= budget['log_bytes']:
        raise ContractError('RuntimeBlocked', '/configuration', 'One manager/native log partition must fit original aggregate cap')
    dependencies = []
    if not isinstance(value['dependencies'], list) or not value['dependencies']:
        raise ContractError('RuntimeBlocked', '/configuration', 'Frozen read-only dependency closure required')
    for dependency in value['dependencies']:
        closed(dependency, 'path sha256')
        path = PurePosixPath(dependency['path'])
        if (not path.is_absolute() or '..' in path.parts or ':' in str(path) or any(c.isspace() for c in str(path))
                or str(path) == '/' or len(dependency['sha256']) != 64
                or any(c not in '0123456789abcdef' for c in dependency['sha256'])):
            raise ContractError('UnsafePath', '/configuration/dependencies', 'Exact absolute dependency and SHA256 required')
        dependencies.append((str(path), dependency['sha256']))
    if len({p for p, _ in dependencies}) != len(dependencies):
        raise ContractError('IdentityMismatch', '/configuration/dependencies', 'Duplicate dependency path')
    manager_helper = None
    if 'managerHelper' in value:
        helper = closed(value['managerHelper'], 'path resolved bytes sha256', '/configuration/managerHelper')
        resolved = helper['resolved']
        if (helper['path'] != '/usr/bin/systemctl' or not isinstance(resolved, str)
                or not resolved.startswith('/') or resolved == '/' or resolved.startswith('//')
                or str(PurePosixPath(resolved)) != resolved
                or '..' in PurePosixPath(resolved).parts or ':' in resolved or '\\' in resolved
                or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in resolved)
                or type(helper['bytes']) is not int or helper['bytes'] <= 0
                or not isinstance(helper['sha256'], str) or re.fullmatch('[0-9a-f]{64}', helper['sha256']) is None):
            raise ContractError('InvalidType', '/configuration/managerHelper',
                                'Exact reviewed systemctl path, resolved path, size and SHA256 required')
        manager_helper = ManagerHelper(helper['path'], resolved, helper['bytes'], helper['sha256'])
    result = Configuration(value['runId'], *(value[k] for k in names), value['clockError_s'],
                           value['managerStopBound_s'], tuple(dependencies), manager_helper)
    if result.logical_bound > result.linux_bytes or result.linux_bytes + result.windows_bytes > budget['output_bytes']:
        raise ContractError('RuntimeBlocked', '/configuration', 'Image, all inode types, external files and copies exceed original partition')
    return result


def require_accounted_unit_clients(config: Configuration) -> None:
    """Keep configured execution closed until reviewed helpers are fully accounted."""
    if config.manager_helper is None:
        raise ContractError('RuntimeBlocked', '/configuration/managerHelper',
                            'Admitted systemctl identity is missing; configured execution is unavailable')
    raise ContractError('RuntimeBlocked', '/configuration/managerHelper',
                        'Declared systemctl identity does not yet provide durable output, CPU and cancellation accounting')


def load_configuration(value: Record, root: Path) -> Configuration:
    artifacts = [a for a in value['inputArtifacts'] if a['role'] == 'runtime_configuration']
    if len(artifacts) != 1:
        raise ContractError('RuntimeBlocked', '/configuration', 'One registry-pinned runtime configuration required')
    art = artifacts[0]
    raw = read_bytes(root, art['path'])
    if len(raw) != art['bytes'] or digest(raw) != art['sha256']:
        raise ContractError('HashMismatch', '/configuration', 'Configuration changed')
    result = parse_configuration(raw, value['budget'])
    if result.run_id != value['runId']:
        raise ContractError('IdentityMismatch', '/configuration/runId', 'Configuration is for another run')
    return result


def registered_adapter(value: Record, binding: Record, root: Path) -> Record:
    """Native rechecks frozen source bytes; package query belongs to root manager."""
    from tools.cfd.linux_job import FixedProgram, select_mesh_parser
    art=next(a for a in value['inputArtifacts'] if a['id']==binding['adapterEvidenceRef'])
    raw=read_bytes(root,art['path'])
    if art['role']!='installed_adapter_evidence' or len(raw)!=art['bytes'] or digest(raw)!=art['sha256']:
        raise ContractError('HashMismatch','','Registered adapter changed')
    spec=closed(strict_json(raw),'distribution version packageVersion sources requiredOutputs rawForcesAuthority wallShearStressUnitPolicy')
    select_mesh_parser(spec)
    for source in spec['sources']:FixedProgram(Path(source['path']),source['sha256']).verify()
    return spec


def verify_dependencies(config: Configuration) -> None:
    """Recheck the bytes that will actually enter the launched namespace."""
    from tools.cfd.linux_job import FixedProgram
    for path, expected_hash in config.dependencies:
        try:
            FixedProgram(Path(path), expected_hash).verify()
        except OSError as exc:
            raise ContractError('RuntimeBlocked', '/configuration/dependencies', 'Pinned dependency unavailable: ' + path) from exc


def verify_loaded_closure(config: Configuration) -> Record:
    """Actual native loaded files must belong to the admitted read-only closure.

    This checks present modules/maps, not undiscovered future imports, NSS, or
    build-source authority. Those still require the admitted production G2 proof.
    """
    import os
    import sys
    if sys.platform != 'linux':
        raise ContractError('RuntimeBlocked', '', 'Native loaded closure requires actual Linux readbacks')
    declared = dict(config.dependencies)
    actual = {str(Path(sys.executable).resolve())}
    for module in tuple(sys.modules.values()):
        source = getattr(module, '__file__', None)
        if source is not None:
            actual.add(str(Path(source).resolve()))
        cached = getattr(module, '__cached__', None)
        if cached is not None and Path(cached).is_file():
            actual.add(str(Path(cached).resolve()))
    for line in Path('/proc/self/maps').read_text().splitlines():
        fields = line.split(maxsplit=5)
        if len(fields) == 6 and fields[5].startswith('/'):
            if fields[5].endswith(' (deleted)'):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Loaded native file was deleted/replaced')
            actual.add(str(Path(fields[5]).resolve()))
    if not actual <= set(declared):
        raise ContractError('RuntimeBlocked', '', 'Actual loaded module/map/cache missing from admitted closure: ' + ','.join(sorted(actual - set(declared)))[:2048])
    from tools.cfd.linux_job import FixedProgram
    for name in sorted(actual):
        if not os.statvfs(name).f_flag & os.ST_RDONLY:
            raise ContractError('RuntimeBlocked', '', 'Loaded native code is not in a read-only mapping: ' + name)
        FixedProgram(Path(name), declared[name]).verify()
    return {'loadedFiles': sorted(actual), 'sourceManifestSha256':
        digest(encoded([{'path': p, 'sha256': h} for p, h in config.dependencies]))}


class StorageLayout(Protocol):
    run_id: str
    image_bytes: int
    inodes: int
    block_bytes: int
    file_bytes: int
    directory_bytes: int
    parent: str
    dependencies: tuple[tuple[str, str], ...]


def sandbox_argv(config: StorageLayout, budget: Record, remaining_s: float,
                 stop_s: float, command: list[str]) -> list[str]:
    """Shared frozen namespace/limits; stop_s is requested, never a proof."""
    if not math.isfinite(remaining_s) or not 0 < stop_s < remaining_s:
        raise ContractError('BlockBudgetExceeded', '', 'No bounded maintenance runtime remains')
    nonce = uuid.UUID(config.run_id).hex
    properties = ['Type=exec', 'DynamicUser=yes', 'CapabilityBoundingSet=', 'AmbientCapabilities=',
                  'NoNewPrivileges=yes', 'ProtectSystem=strict', 'PrivateMounts=yes', 'PrivateDevices=yes',
                  'PrivateNetwork=yes', 'RestrictNamespaces=yes', 'SystemCallArchitectures=native',
                  'ProtectControlGroups=yes',
                  'SystemCallFilter=~' + ' '.join(DENIED), 'SystemCallErrorNumber=EPERM',
                  f'LimitFSIZE={config.file_bytes}:{config.file_bytes}', 'LimitCORE=0',
                  # Single-rank leaf pipeline: controller + lease reader + one
                  # stage. This prevents unregistered stage forks/threads.
                  'LimitNPROC=3:3',
                  'KillMode=control-group', f'TimeoutStopSec={stop_s}s',
                  f'RuntimeMaxSec={remaining_s - stop_s}s',
                  'RootDirectory=' + config.parent + '/controller-root', 'WorkingDirectory=/',
                  'MountAPIVFS=yes', 'Environment=PATH=/usr/bin:/bin LC_ALL=C OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1',
                  'UnsetEnvironment=LD_PRELOAD PYTHONPATH PYTHONHOME',
                  'BindPaths=' + config.parent + '/payload.fs:/job:norbind', 'ReadWritePaths=+/job',
                  'ReadOnlyPaths=+/tmp +/var/tmp +/dev/shm +/run', 'Delegate=cpu memory',
                  'DelegateSubgroup=supervisor', 'MemorySwapMax=0', 'MemoryOOMGroup=yes']
    properties += ['CPUQuota=' + str(budget['cpuWorkers'] * 100) + '%', 'CPUQuotaPeriodSec=100ms',
                   'MemoryMax=' + str(budget['memory_bytes'])]
    properties += ['BindReadOnlyPaths=' + p + ':' + p + ':norbind' for p, _ in config.dependencies]
    argv = ['/usr/bin/systemd-run', '--system', '--no-ask-password', '--quiet', '--pipe', '--wait',
            '--expand-environment=no', '--unit=cfdjob' + nonce + '.service', '--slice=cfdr2' + nonce + '.slice']
    argv += ['--property=' + p for p in properties]
    return argv + ['--', *command]


def unit_argv(config: Configuration, binding: Record, remaining_s: float) -> list[str]:
    """Each property is one argv element; execution remains separately guarded."""
    return sandbox_argv(config, binding['_budget'], remaining_s, config.stop_bound_s,
        ['/usr/bin/python3.12', '-I', '-S', '-B', binding['linuxSourceRoot'] + '/tools/cfd/linux_job.py',
         'execute', '--job', binding['linuxJobPath']])


def review_bundle(config: Configuration, binding: Record, source: Path) -> Record:
    """Produce concrete owned paths and rollback checks, never execute an apply."""
    nonce = uuid.UUID(config.run_id).hex
    sources = [source / 'tools/cfd' / name for name in ('job.py', 'linux_job.py')]
    sources += sorted((source / 'tools/cfd').glob('task20_*.py'))
    return {'kind': 'task20-reviewable-configuration', 'applied': False, 'runtimeReady': False,
            'runId': config.run_id, 'registry': '/etc/vehicle-cfd/runtime-policy.json',
            'owned': {'parent': config.parent, 'image': config.parent + '/payload.img',
                      'mount': config.parent + '/payload.fs', 'controllerRoot': config.parent + '/controller-root',
                      'unit': 'cfdjob' + nonce + '.service', 'managerUnit': 'cfdmgr' + nonce + '.service',
                      'slice': 'cfdr2' + nonce + '.slice'},
            'rollbackUnits': ['cfdjob' + nonce + '.service', 'cfdmgr' + nonce + '.service'],
            'sourceClosure': [{'path': str(p.resolve()), 'sha256': digest(p.read_bytes())} for p in sources],
            'dependencyClosure': [{'path': p, 'sha256': h} for p, h in config.dependencies],
            'managerHelper': ({'path': config.manager_helper.path, 'resolved': config.manager_helper.resolved,
                               'bytes': config.manager_helper.size, 'sha256': config.manager_helper.sha256}
                              if config.manager_helper is not None else None),
            'storage': {'P': config.image_bytes, 'N': config.inodes, 'f': config.file_bytes, 'd': config.directory_bytes,
                        'C_linux': config.external_bytes, 'L': config.linux_bytes, 'W': config.windows_bytes,
                        'logicalBound': config.logical_bound, 'blockBytes': config.block_bytes},
            'allowedNativeArgv': {name: [binding['programs'][name]['path'], '-case', '/job/case']
                                  for name in ('blockMesh', 'checkMesh', 'simpleFoam')},
            'unitArgvAtMaximumRemaining': unit_argv(config, binding, binding['_budget']['wall_s']),
            'applyOrder': ['verify source/dependency/package identities and protected registration',
                           'verify fresh root-owned0700 parent,0600 image, actual ext4 N/P/block/features/max_dir_size_kb',
                           'verify aggregate owned slice cpu.max/memory.max/swap/oom and unchanged shared controllers',
                           'predebit all helper/native logs in the existing journal before any helper',
                           'sample original deadline, invoke fixed manager, HELLO/kernel/pidfd check, single fresh-root FD handover',
                           'ownership_ready, inherited FSIZE/filter/FD/namespace verification before first payload write'],
            'rollbackOrder': ['recheck exact boot/InvocationID/cgroup inode and original PID birth',
                              'stop only original owned members; confirm recursive group and all helper/FD/thread exits',
                              'retain unique raw, image, partials, pending charges and complete frozen inventory',
                              'ordinary unmount exact mountID only after preservation and FD-exit proof',
                              'detach only exact backing loop after identity/references readback',
                              'release cfdjob' + nonce + '.service and cfdmgr' + nonce + '.service only after their own identity/empty proofs; then owned slice',
                              'registry revoke only this entry with previous bytes retained'],
            'rollbackForbidden': ['force/lazy unmount', 'detach-all', 'UID/PID/name sweep', 'recursive chown',
                                  'delete unique raw or pending charges', 'shared controller mutation', 'WSL shutdown'],
            'requiredLiveReceipts': ['actual N not mkfs request', 'all initial directories block-aligned and bounded',
                                     'all growth/type/FD escape denial and DynamicUser reuse isolation', 'all writer/phase accounting',
                                     'measured clock/stop bounds', 'full flush-chain and crash/no-replace publication proof']}
