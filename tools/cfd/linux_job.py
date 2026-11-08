"""Read-only Linux ownership/capability inspection and inert action preparation.

Probe/action preparation performs no cgroup, unit, mount, controller, ownership
or environment mutation. Explicit owned configuration/execution APIs below are
prepared code for a later authorized caller; the current CLI only probes.
The exact installed source contract is selected below; native execution and the
hard-output backend still require separate validation.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath
import sys
import uuid

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.cfd.contracts import ContractError, Record, digest, encoded, strict_json
from tools.cfd.task20_native_spool import NativeLogSegment, NativeSpool, read_native_spool
from tools.cfd.task20_protocol import DeadlineGuard


@dataclass(frozen=True, slots=True)
class LinuxIdentity:
    boot_id: str
    pid: int
    start_ticks: int
    pgid: int
    session_id: int
    uid: int
    cgroup_path: str
    cgroup_inode: int


def process_identity(pid: int) -> LinuxIdentity:
    """Capture PID birth and kernel object identity; PID number alone is unsafe."""
    proc = Path('/proc') / str(pid)
    before = (proc / 'stat').read_text()
    # comm may contain spaces and ')' characters; fields follow the final ')'.
    fields = before[before.rindex(')') + 2:].split()
    cgroup = (proc / 'cgroup').read_text().splitlines()
    unified = [row[3:] for row in cgroup if row.startswith('0::')]
    if len(unified) != 1:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'No single unified cgroup')
    root = Path('/sys/fs/cgroup') / unified[0].lstrip('/')
    identity = LinuxIdentity(Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                             pid, int(fields[19]), int(fields[2]), int(fields[3]),
                             proc.stat().st_uid, str(root), root.stat().st_ino)
    if (proc / 'stat').read_text().split(') ')[-1].split()[19] != str(identity.start_ticks):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'PID changed during inspection')
    return identity


def readonly_probe() -> Record:
    if sys.platform != 'linux':
        return {'status': 'blocked', 'reason': 'Linux probe requires explicit Ubuntu-24.04 bridge',
                'linuxIdentity': None, 'hardOutputVerified': False}
    me = process_identity(os.getpid())
    root = Path(me.cgroup_path)
    names = ('cpu.max', 'cpu.stat', 'memory.max', 'memory.swap.max', 'memory.oom.group',
             'memory.current', 'memory.peak', 'memory.events', 'cgroup.procs', 'cgroup.events',
             'cgroup.controllers', 'cgroup.subtree_control')
    controls: Record = {}
    for name in names:
        path = root / name
        controls[name] = {'raw': path.read_text() if path.exists() else None,
                          'writableAccessOnly': os.access(path, os.W_OK)}
    return {'status': 'blocked', 'reason': 'Read-only facts are not enforcement proof; native output backend missing',
            'uid': me.uid, 'bootId': me.boot_id, 'pid': me.pid, 'startTicks': me.start_ticks,
            'pgid': me.pgid, 'sessionId': me.session_id, 'cgroupPath': me.cgroup_path,
            'cgroupInode': me.cgroup_inode, 'controls': controls,
            'hardOutputVerified': False, 'python': sys.version, 'moduleFile': str(Path(__file__).resolve())}


def verify_identity(expected: LinuxIdentity) -> None:
    try:
        observed = process_identity(expected.pid)
    except (FileNotFoundError, ProcessLookupError) as exc:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Owned PID no longer observable') from exc
    if observed != expected:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Boot/PID birth/group/cgroup identity changed')


def stage_verdict(name: str, native_exit: int | None, stdout: bytes,
                  *, selected_mesh_adapter_verified: bool = False,
                  adapter_spec: Record | None = None, stderr: bytes = b'') -> tuple[int, str]:
    """Native failure wins; the legacy Boolean cannot select a mesh parser."""
    if native_exit is None:
        return 8, 'unknown: missing native Linux exit receipt'
    if native_exit != 0:
        return 6, 'failed: native exit ' + str(native_exit)
    if name == 'checkMesh':
        if adapter_spec is None:
            return 3, 'blocked: installed-version adapter evidence required'
        if not select_mesh_parser(adapter_spec)(stdout, stderr):
            return 6, 'failed: selected installed checkMesh result not acceptable'
        return 0, 'selected installed checkMesh checks passed; scientific quality independent'
    return 0, 'native stage exited zero; no execution/quality/seal claim'


def prepare_actions(job: Record, source_root: Path) -> Record:
    """Produce an inert, nonce-scoped manager probe with fixed argv and hashes.

    This is concrete CPU/memory candidate preparation, not complete setup: the
    storage backend and writer exclusion proof are deliberately unresolved.
    """
    from tools.cfd.task20_preparation import preparation
    return preparation(job, source_root)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('probe',))
    parser.parse_args()
    try:
        print(json.dumps(readonly_probe(), ensure_ascii=True, allow_nan=False))
        return 3
    except (OSError, ContractError) as exc:
        print(json.dumps({'status': 'blocked', 'reason': str(exc)}))
        return 3


# Prepared-run execution core. Serialization/configuration of these capabilities
# is intentionally a separate, parent-registered interface (see task7 handoff).
# None of these functions is called by a read-only probe or action preparation.
from contextlib import ExitStack
import selectors
import signal
import subprocess
import time
from typing import BinaryIO, Callable, Final, Protocol


@dataclass(frozen=True, slots=True)
class FixedProgram:
    path: Path
    sha256: str

    def verify(self) -> None:
        from tools.cfd.contracts import locked_open
        with locked_open(self.path) as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != self.sha256:
                raise ContractError('IdentityMismatch', '', 'Fixed native program hash changed')


class NativeStorageGuard(Protocol):
    """A selected backend MUST query actual kernel enforcement, not trust JSON.

    Implementations bind root/mount/file identity, external writers and a logical
    upper bound. No monitor/du/statvfs-only implementation satisfies this port.
    Until the parent selects/registers the backend, serialized requests cannot
    manufacture this capability. This port does not authorize any configuration.
    """
    per_file_limit_bytes: int

    def verify(self) -> Record: ...


@dataclass(frozen=True, slots=True)
class CgroupBinding:
    path: Path
    inode: int
    boot_id: str
    uid: int
    unit_name: str
    unit_invocation_id: str
    workers: int
    memory_bytes: int

    def verify_scope(self) -> None:
        identity = process_identity(os.getpid())
        if (identity.uid == 0 or identity.uid != self.uid or identity.boot_id != self.boot_id
                or self.path.stat().st_ino != self.inode
                or Path(identity.cgroup_path) != self.path):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Supervisor is not in its preconfigured non-root owned cgroup')
        if self.path in (Path('/sys/fs/cgroup'), Path('/sys/fs/cgroup/non-systemd'), Path('/sys/fs/cgroup/system.slice')):
            raise ContractError('UnsafePath', '', 'Shared cgroup cannot be used as job scope')
        if not self.unit_name.startswith('cfdjob') or not self.unit_name.endswith('.service'):
            raise ContractError('UnsafePath', '', 'Unregistered manager unit identity')
        unit_raw = subprocess.run(['/usr/bin/systemctl','show',self.unit_name,
                                   '--property=ControlGroup','--property=InvocationID'],
                                  capture_output=True, timeout=3, check=True).stdout.decode('utf-8')
        unit_values = dict(line.split('=',1) for line in unit_raw.splitlines() if '=' in line)
        if (unit_values.get('InvocationID') != self.unit_invocation_id
                or '/sys/fs/cgroup' + unit_values.get('ControlGroup','') != str(self.path.parent)):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Manager unit invocation/cgroup identity changed')
        import re
        match = re.fullmatch(r'cfdjob([0-9a-f]{32})\.service',self.unit_name)
        if match is None or self.path != Path('/sys/fs/cgroup')/('cfdr2'+match[1]+'.slice')/self.unit_name/'supervisor':
            raise ContractError('UnsafePath', '', 'Scope is not the exact fresh nonce slice/service/supervisor path')

    def configure_owned_limits(self) -> Record:
        """Future explicit authorized call only; never creates or modifies a shared group.

        The manager must already have created/delegated the exact nonce scope.
        No root fallback, controller enable, chown, parent write or group creation.
        """
        self.verify_scope()
        if not 1 <= self.workers <= 6 or not 0 < self.memory_bytes <= 34359738368:
            raise ContractError('InvalidType', '', 'Owned resource request outside policy')
        values={'cpu.max':f'{self.workers*100000} 100000','memory.max':str(self.memory_bytes),
                'memory.swap.max':'0','memory.oom.group':'1'}
        for name,value in values.items():
            self.verify_scope()
            with (self.path/name).open('w') as stream:
                stream.write(value+'\n');stream.flush()
            if (self.path/name).read_text().strip()!=value:
                raise ContractError('IdentityMismatch', '', 'Owned limit write/readback mismatch')
        return self.verify()

    def verify(self) -> Record:
        self.verify_scope()
        expected = {'cpu.max': f'{self.workers * 100000} 100000', 'memory.max': str(self.memory_bytes),
                    'memory.swap.max': '0', 'memory.oom.group': '1'}
        observed = {name: (self.path / name).read_text().strip() for name in expected}
        if observed != expected:
            raise ContractError('IdentityMismatch', '', 'Actual cgroup readback differs from frozen request')
        return {**observed, **{name: (self.path / name).read_text() for name in (
            'cpu.stat', 'memory.current', 'memory.peak', 'memory.events', 'cgroup.events', 'cgroup.procs')}}


@dataclass(frozen=True, slots=True)
class StageRun:
    name: str
    argv: tuple[str, ...]
    native_exit: int | None
    contract_exit: int
    wall_s: float
    stdout_path: str
    stderr_path: str
    owner: LinuxIdentity | None
    cleanup_confirmed: bool
    reason: str
    stdout_segments: tuple[NativeLogSegment, ...]
    stderr_segments: tuple[NativeLogSegment, ...]


class OwnedSupervisor:
    """Execute fixed native stages under already configured owned capabilities.

    The creator must supply a registered native storage backend and immutable
    case generator/mesh adapter. This class enforces cgroup readbacks before
    *every* launch, counts a failed solver launch, bounds all stdout/stderr and
    deadlines, and only signals rechecked cgroup members via pidfds. It never
    calls systemd, sudo, mount, bash or a second postProcess solver.
    """

    def __init__(self, *, cgroup: CgroupBinding, storage: NativeStorageGuard,
                 programs: dict[str, FixedProgram], case_root: Path, output_root: Path,
                 block_wall_s: int, solver_wall_s: int, log_bytes: int,
                 stop_seal_reserve_s: int, cancel_grace_s: int,
                 journal: Callable[[Record], None], cancelled: Callable[[], bool],
                 lease_valid: Callable[[], bool], mesh_verdict: Callable[[StageRun], bool],
                  verify_generated_case: Callable[[], Record], trusted_environment: dict[str, str],
                  block_deadline_s: float | None = None):
        if (not 0 < solver_wall_s <= 1800 or not 0 < block_wall_s <= 7200
                or not 0 < log_bytes <= 67108864 or not 0 < cancel_grace_s <= 5
                or not cancel_grace_s <= stop_seal_reserve_s < block_wall_s):
            raise ContractError('InvalidType', '', 'Explicit finite phase/cleanup/seal budgets required')
        self.cgroup, self.storage, self.programs = cgroup, storage, programs
        self.case_root, self.output_root = case_root, output_root
        now = time.monotonic()
        if block_deadline_s is None:
            block_deadline_s = now + block_wall_s
        if (type(block_deadline_s) not in (int, float) or not math.isfinite(block_deadline_s)
                or block_deadline_s < 0 or block_deadline_s > now + block_wall_s):
            raise ContractError('InvalidType', '', 'Original finite guest deadline cannot be extended')
        self.deadline = block_deadline_s
        self.solver_wall_s, self.max_logs = solver_wall_s, log_bytes
        self.stop_seal_reserve_s, self.cancel_grace_s = stop_seal_reserve_s, cancel_grace_s
        self.journal, self.cancelled, self.lease_valid, self.mesh_verdict = journal, cancelled, lease_valid, mesh_verdict
        self.verify_generated_case = verify_generated_case
        allowed_env = {'PATH','LC_ALL','OMP_NUM_THREADS','TMPDIR','WM_PROJECT_DIR','FOAM_ETC','LD_LIBRARY_PATH'}
        if set(trusted_environment) - allowed_env:
            raise ContractError('UnsafePath', '', 'Unregistered native environment key')
        self.trusted_environment = dict(trusted_environment)
        self.solver_calls = 0
        self.log_bytes = 0
        self.stage_runs: list[StageRun] = []
        self.log_inodes: set[tuple[int, int]] = set()
        self.solver_authorize: Callable[[Record], float] | None = None
        self.log_precharge: Callable[[str, bytes], None] | None = None
        self.stop_grace_bound_s = cancel_grace_s
        self.original_cancel_deadline: Callable[[], float | None] = lambda: None

    def _require_owner(self) -> None:
        if self.cancelled():
            raise ContractError('Cancelled', '', 'Explicit original-run cancel request')
        if not self.lease_valid():
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Owner lease lost; no new stage')

    def _require_stage_start(self, end: float) -> None:
        self._require_owner()
        if time.monotonic() >= end:
            raise ContractError('BlockBudgetExceeded', '', 'Stage authorization exhausted its original deadline')

    def _guard(self) -> Record:
        if time.monotonic() >= self.deadline - self.stop_seal_reserve_s:
            raise ContractError('BlockBudgetExceeded', '', 'No remaining stage budget after stop/seal reserve')
        self._require_owner()
        self.verify_generated_case()
        controls = self.cgroup.verify()
        storage = self.storage.verify()
        if storage.get('hardLimitVerified') is not True or storage.get('logicalBoundVerified') is not True:
            raise ContractError('RuntimeBlocked', '', 'Native kernel storage guard has not verified hard/logical bounds')
        return {'limits': controls, 'storage': storage}

    def _stop_owned(self, grace: float) -> bool:
        """Signal only pidfd-pinned, birth-rechecked members of this owned scope."""
        own = os.getpid()
        cancel_end = self.original_cancel_deadline()
        end = min(self.deadline, time.monotonic() + min(grace, self.stop_grace_bound_s),
                  cancel_end if cancel_end is not None else self.deadline)
        while True:
            self.cgroup.verify()
            members = [int(s) for s in (self.cgroup.path / 'cgroup.procs').read_text().split() if int(s) != own]
            if not members:
                return True
            terminating = signal.SIGTERM if time.monotonic() < end else signal.SIGKILL
            for pid in members:
                try:
                    birth = process_identity(pid)
                    if Path(birth.cgroup_path) != self.cgroup.path or birth.uid != self.cgroup.uid:
                        return False
                    fd = os.pidfd_open(pid)
                    try:
                        verify_identity(birth)
                        signal.pidfd_send_signal(fd, terminating)
                    finally:
                        os.close(fd)
                except (ProcessLookupError, FileNotFoundError):
                    # An exited process is not a target; re-read scope membership.
                    continue
            if time.monotonic() >= end:
                return False
            # Bounded event polling; no deadline extension or host-wide signalling.
            time.sleep(min(0.02, max(0, end - time.monotonic())))

    def run_stage(self, name: str) -> StageRun:
        if name not in ('blockMesh', 'checkMesh', 'simpleFoam'):
            raise ContractError('InvalidType', '', 'Only the registered single-rank steady pipeline is implemented')
        self._guard()
        required = ('blockMesh', 'checkMesh', 'simpleFoam')
        if len(self.stage_runs) >= 3 or name != required[len(self.stage_runs)]:
            raise ContractError('IdentityMismatch', '', 'checkMesh must precede exactly one steady solver run')
        if name == 'simpleFoam' and not self.mesh_verdict(self.stage_runs[-1]):
            raise ContractError('StageFailure', '', 'Installed-version mesh result not acceptable')
        program = self.programs[name]
        program.verify()
        self._require_stage_start(self.deadline - self.stop_seal_reserve_s)
        argv = (str(program.path), '-case', str(self.case_root))
        if name == 'simpleFoam':
            if self.solver_calls >= 1:
                raise ContractError('SolverBudgetExceeded', '', 'Solver slot already consumed')
            # Persist before exec. A failed launch consumes this slot.
            if self.solver_authorize is None:
                self.journal({'event': 'solver_slot_reserved', 'solverCalls': 1, 'argv': list(argv)})
            self.solver_calls = 1
        start = time.monotonic()
        end = min(self.deadline - self.stop_seal_reserve_s,
                  start + self.solver_wall_s if name == 'simpleFoam' else self.deadline)
        if name == 'simpleFoam' and self.solver_authorize is not None:
            end = min(end, self.solver_authorize({'guestStart_s': start, 'guestDeadline_s': end}))
        self._require_stage_start(end)
        stdout_path, stderr_path = self.output_root / (name + '.stdout'), self.output_root / (name + '.stderr')
        file_bytes = self.storage.per_file_limit_bytes
        identity = None
        native_exit = None
        code, reason = 0, 'native stage returned zero; quality independent'
        process = None
        cleanup = False
        stdout_segments: tuple[NativeLogSegment, ...] = ()
        stderr_segments: tuple[NativeLogSegment, ...] = ()

        def finish_checkpoint() -> None:
            cancel_end = self.original_cancel_deadline()
            if time.monotonic() >= min(self.deadline, cancel_end if cancel_end is not None else self.deadline):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log finalization exceeded the original deadline')

        with ExitStack() as stack:
            open_check = lambda: self._require_stage_start(end)
            stdout_file = stack.enter_context(NativeSpool(stdout_path, file_bytes, self.log_inodes, open_check))
            self._require_stage_start(end)
            stderr_file = stack.enter_context(NativeSpool(stderr_path, file_bytes, self.log_inodes, open_check))
            self._require_stage_start(end)
            try:
                # Only fixed trusted libraries/environment may be added by a
                # registered version adapter. No inherited LD_PRELOAD/bashrc.
                env = dict(self.trusted_environment, PATH='/usr/bin:/bin', LC_ALL='C',
                           OMP_NUM_THREADS='1', TMPDIR=str(self.output_root))
                process = subprocess.Popen(argv, cwd=self.case_root, env=env, stdin=subprocess.DEVNULL,
                                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
                identity = process_identity(process.pid)
                if Path(identity.cgroup_path) != self.cgroup.path:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Launched process escaped owned scope')
                self.journal({'event': 'stage_started', 'name': name, 'pid': identity.pid,
                              'startTicks': identity.start_ticks, 'pgid': identity.pgid, 'argv': list(argv)})
                selector = stack.enter_context(selectors.DefaultSelector())
                selector.register(process.stdout, selectors.EVENT_READ, stdout_file)
                selector.register(process.stderr, selectors.EVENT_READ, stderr_file)
                while selector.get_map():
                    if not self.lease_valid():
                        code, reason = 8, 'Windows owner/bridge lease lost'; break
                    if self.cancelled():
                        code, reason = 4, 'Explicit cancel of original run'; break
                    if time.monotonic() >= end:
                        code, reason = 124, 'Block/solver wall budget reached'; break
                    self.cgroup.verify(); self.storage.verify()
                    for key, _ in selector.select(timeout=min(0.1, max(0, end - time.monotonic()))):
                        raw = os.read(key.fileobj.fileno(), min(65536, self.max_logs - self.log_bytes + 1))
                        if not raw:
                            selector.unregister(key.fileobj)
                            key.fileobj.close()
                            continue
                        if self.log_bytes + len(raw) > self.max_logs:
                            allowed = self.max_logs - self.log_bytes
                            if allowed:
                                if self.log_precharge is not None:self.log_precharge(key.data.base.name, raw[:allowed])
                                self.log_bytes += allowed
                                key.data.write(raw[:allowed], lambda: self._require_stage_start(end))
                            code, reason = 124, 'Aggregate native stdout/stderr log budget reached'
                            break
                        if self.log_precharge is not None:self.log_precharge(key.data.base.name, raw)
                        self.log_bytes += len(raw)
                        key.data.write(raw, lambda: self._require_stage_start(end))
                    if code:
                        break
                if code:
                    cleanup = self._stop_owned(min(self.cancel_grace_s, max(0, self.deadline - time.monotonic())))
                native_exit = process.wait(timeout=max(0.001, self.deadline - time.monotonic()))
                if not code and native_exit != 0:
                    code, reason = 6, 'Native exit/signal failure; stdout cannot override it'
                if not cleanup:
                    cleanup = self._stop_owned(0)
                stdout_segments = stdout_file.finish(finish_checkpoint)
                stderr_segments = stderr_file.finish(finish_checkpoint)
            except OSError as exc:
                code, reason = (6 if process is None else 5), str(exc)
                cleanup = self._stop_owned(0)
            except (ContractError, subprocess.TimeoutExpired) as exc:
                code, reason = 8, str(exc)
                cleanup = self._stop_owned(0)
            finally:
                if process is not None:
                    for stream in (process.stdout, process.stderr):
                        if stream is not None and not stream.closed:
                            stream.close()
        if not cleanup:
            code, reason = 8, reason + '; owned cleanup not confirmed'
        result = StageRun(name, argv, native_exit, code, time.monotonic() - start,
                          str(stdout_path), str(stderr_path), identity, cleanup, reason,
                          stdout_segments, stderr_segments)
        self.stage_runs.append(result)
        self.journal({'event': 'stage_finished', 'name': name, 'nativeExit': native_exit,
                      'contractExit': code, 'wall_s': result.wall_s, 'cleanupConfirmed': cleanup,
                      'reason': reason, 'solverCalls': self.solver_calls, 'log_bytes': self.log_bytes})
        return result

    def run_case(self) -> tuple[StageRun, ...]:
        """No loop/retry/second solver; stop at first failed native stage."""
        for name in ('blockMesh', 'checkMesh', 'simpleFoam'):
            result = self.run_stage(name)
            if result.contract_exit != 0:
                break
        return tuple(self.stage_runs)
@dataclass(frozen=True, slots=True)
class BoundedFilesystemGuard:
    """Read-only guard for an explicitly preconfigured persistent loop/ext4 root.

    Backend selection/configuration is a maintainer action, never performed here.
    Finite filesystem blocks are an allocation bound, not a logical-byte quota.
    A kernel RLIMIT_FSIZE inherited by every writer and finite inode capacity
    additionally bound regular-file logical length. Exact max_dir_size_kb mount
    readback bounds directories. Kernel/format applicability and real overrun
    tests still require independent review. Backing-image bytes count separately.
    """
    root: Path
    mount_id: int
    root_inode: int
    device: str
    backing_file: Path
    backing_inode: int
    allocated_limit_bytes: int
    per_file_limit_bytes: int
    inode_limit: int
    partition_bytes: int
    directory_limit_bytes: int

    def verify(self, *, require_process_limit: bool = True) -> Record:
        import resource
        from tools.cfd.contracts import locked_open
        if os.getuid() == 0 or not self.root.is_absolute():
            raise ContractError('RuntimeBlocked','','Native writer must be a non-root configured owner')
        for path in (self.root,*self.root.parents,self.backing_file,*self.backing_file.parents):
            if path.is_symlink():
                raise ContractError('UnsafePath','','Storage path contains symlink')
        info=self.root.stat(); backing=self.backing_file.stat()
        if info.st_uid!=1000 or (info.st_mode & 0o777)!=0o700:
            raise ContractError('RuntimeBlocked','','Native filesystem root must be private UID1000 mode0700')
        if info.st_ino!=self.root_inode or backing.st_ino!=self.backing_inode or backing.st_nlink!=1:
            raise ContractError('IdentityMismatch','','Persistent storage root/backing identity changed')
        if backing.st_uid!=0 or backing.st_mode & 0o022:
            raise ContractError('RuntimeBlocked','','Backing image must be root-owned and not group/other writable')
        matches=[]
        for line in Path('/proc/self/mountinfo').read_text().splitlines():
            left,right=line.split(' - ',1); fields=left.split(); fs=right.split()
            if int(fields[0])==self.mount_id:
                matches.append((fields,fs))
        if len(matches)!=1:
            raise ContractError('IdentityMismatch','','Dedicated persistent mount identity missing')
        fields,fs=matches[0]
        if (fields[4]!=str(self.root) or fs[0]!='ext4' or fs[1]!=self.device or fields[3]!='/'
                or __import__('re').fullmatch(r'/dev/loop[0-9]+',self.device) is None):
            raise ContractError('RuntimeBlocked','','Only the explicitly bound whole loop/ext4 filesystem is supported')
        device=Path('/sys/dev/block')/fields[2]
        observed_backing=(device/'loop/backing_file').read_text().strip()
        if observed_backing!=str(self.backing_file):
            raise ContractError('IdentityMismatch','','Loop backing path changed')
        capacity=int((device/'size').read_text())*512
        usage=os.statvfs(self.root)
        fs_capacity=usage.f_blocks*usage.f_frsize
        if (usage.f_files<=0 or usage.f_files>self.inode_limit or capacity>self.allocated_limit_bytes
                or fs_capacity>self.allocated_limit_bytes or backing.st_size!=capacity):
            raise ContractError('RuntimeBlocked','','Actual device/filesystem capacity exceeds registered allocation/inode bounds')
        if not 0<self.per_file_limit_bytes<=self.partition_bytes:
            raise ContractError('InvalidType','','Explicit finite regular-file logical limit required')
        options=dict(item.split('=',1) if '=' in item else (item,'') for item in fs[2].split(','))
        # ext4 max_dir_size_kb is a kernel mount option: directory growth over
        # this bound returns ENOSPC. No sparse-directory assumption or opaque
        # proof Boolean is used. Each inode is then bounded by max(F,D).
        if (self.directory_limit_bytes<=0 or self.directory_limit_bytes%1024
                or options.get('max_dir_size_kb')!=str(self.directory_limit_bytes//1024)
                or 'nodev' not in fields[5].split(',') or 'nosuid' not in fields[5].split(',')):
            raise ContractError('RuntimeBlocked','','Actual owned mount lacks exact directory-size/nodev/nosuid enforcement')
        logical_bound=backing.st_size+usage.f_files*max(self.per_file_limit_bytes,self.directory_limit_bytes)
        if logical_bound>self.partition_bytes:
            raise ContractError('RuntimeBlocked','','Image plus conservative logical contents bound exceeds partition')
        soft,hard=resource.getrlimit(resource.RLIMIT_FSIZE)
        if require_process_limit and (soft!=self.per_file_limit_bytes or hard!=self.per_file_limit_bytes):
            raise ContractError('RuntimeBlocked','','Actual inherited per-file kernel bound not established')
        return {'backend':'preconfigured_persistent_loop_ext4','method':'verified_native_hard_limit',
                'limitMetric':'allocated_bytes','root':str(self.root),'rootFileId':f'{info.st_dev}:{info.st_ino}',
                'mountId':self.mount_id,'device':self.device,'backingFile':str(self.backing_file),
                'allocatedLimit_bytes':self.allocated_limit_bytes,'allocatedCapacity_bytes':capacity,
                'inodeCapacity':usage.f_files,'perFileLogicalLimit_bytes':self.per_file_limit_bytes,
                'directoryLogicalLimit_bytes':self.directory_limit_bytes,
                'logicalBound_bytes':logical_bound,'limit_bytes':self.partition_bytes,
                'hardLimitVerified':True,'logicalBoundVerified':require_process_limit,
                'processFileLimitVerified':(soft,hard)==(self.per_file_limit_bytes,self.per_file_limit_bytes),
                'reason':'Dedicated persistent finite filesystem + inode capacity + inherited RLIMIT_FSIZE + kernel max_dir_size_kb; includes backing image; not du/launcher memory'}


def establish_process_file_limit(limit: int) -> None:
    """Explicit future supervisor action, process-local; never a filesystem setup."""
    import resource
    if os.getuid()==0 or type(limit) is not int or limit<=0:
        raise ContractError('InvalidType','','Non-root supervisor and explicit file bound required')
    resource.setrlimit(resource.RLIMIT_FSIZE,(limit,limit))
    if resource.getrlimit(resource.RLIMIT_FSIZE)!=(limit,limit):
        raise ContractError('RuntimeBlocked','','Kernel per-file limit readback failed')


def landlock_abi() -> int:
    """Read-only ABI query on the registered x86-64 Linux kernel."""
    import ctypes
    import platform
    if sys.platform!='linux' or platform.machine()!='x86_64':
        raise ContractError('RuntimeBlocked','','Landlock ABI requires the registered x86-64 Linux host')
    libc=ctypes.CDLL(None,use_errno=True)
    libc.syscall.restype=ctypes.c_long
    result=libc.syscall(444,0,0,1)  # landlock_create_ruleset VERSION query only
    if result<0:
        raise OSError(ctypes.get_errno(),'Landlock ABI query unavailable')
    return result


def _require_landlock_entry() -> None:
    """Reject threads and writable handles that would predate confinement."""
    import fcntl
    import stat
    try:
        with os.scandir('/proc/self/task') as tasks:
            if len([entry.name for entry in tasks]) != 1:
                raise ContractError('RuntimeBlocked', '', 'Landlock requires a single existing native thread')
        with os.scandir('/proc/self/fd') as handles:
            for entry in handles:
                fd = int(entry.name)
                flags = fcntl.fcntl(fd, fcntl.F_GETFL)
                if flags & os.O_ACCMODE:
                    mode = os.fstat(fd).st_mode
                    if fd > 2 or not (stat.S_ISFIFO(mode) or stat.S_ISSOCK(mode)):
                        raise ContractError('RuntimeBlocked', '', 'Unconfined writable descriptor before Landlock: ' + str(fd))
    except OSError as exc:
        raise ContractError('RuntimeBlocked', '', 'Cannot verify native threads and descriptors before Landlock') from exc


def confine_native_writes(root: Path) -> Record:
    """Irreversibly confine this supervisor and its subsequent threads/children.

    Uses kernel Landlock ABI3+ filesystem rules and no_new_privs; inherited by
    descendants, not pre-existing threads or writable handles. Read/execute
    access remains possible. Other filesystem writers are not proven absent.
    """
    import ctypes
    abi=landlock_abi()
    if abi<3:
        raise ContractError('RuntimeBlocked','','Landlock ABI3+ required; no unconfined fallback')
    _require_landlock_entry()
    class Ruleset(ctypes.Structure):
        _fields_=[('handled_access_fs',ctypes.c_uint64)]
    class PathRule(ctypes.Structure):
        _pack_=1
        _fields_=[('allowed_access',ctypes.c_uint64),('parent_fd',ctypes.c_int32)]
    # Handle writes/removals/creates/REFER/TRUNCATE. Do not handle READ/EXECUTE.
    writes=sum(1<<bit for bit in (1,4,5,6,7,8,9,10,11,12,13,14))
    libc=ctypes.CDLL(None,use_errno=True);libc.syscall.restype=ctypes.c_long
    rules=Ruleset(writes)
    rules_fd=libc.syscall(444,ctypes.byref(rules),ctypes.sizeof(rules),0)
    if rules_fd<0:raise OSError(ctypes.get_errno(),'Landlock ruleset creation failed')
    try:
        root_fd=os.open(root,os.O_PATH|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            # Only extend/write ordinary files and create regular files/dirs.
            # These rights constrain the admitted process tree, not other writers.
            rule=PathRule((1<<1)|(1<<7)|(1<<8),root_fd)
            if libc.syscall(445,rules_fd,1,ctypes.byref(rule),0)<0:
                raise OSError(ctypes.get_errno(),'Landlock owned-root rule rejected')
        finally:os.close(root_fd)
        if libc.prctl(38,1,0,0,0)!=0:  # PR_SET_NO_NEW_PRIVS
            raise OSError(ctypes.get_errno(),'no_new_privs rejected')
        if libc.syscall(446,rules_fd,0)<0:
            raise OSError(ctypes.get_errno(),'Landlock restriction failed')
    finally:os.close(rules_fd)
    return {'abi':abi,'writeRoot':str(root),'writesConfined':True,'noNewPrivileges':True,
            'landlockNoTruncateRemoveRefer':True,'monotoneGrowthEnforced':False}
# Implementation-only runtime payload carried by an existing job Artifact.
# It adds no cfd-job-2, physical result/map, scientific gate or schema fields.
def runtime_binding(value: Record, package_root: Path) -> Record | None:
    from tools.cfd.contracts import closed,read_bytes
    candidates=[a for a in value['inputArtifacts'] if a['role']=='service_runtime_binding']
    if not candidates:return None
    if len(candidates)!=1:raise ContractError('IdentityMismatch','/inputArtifacts','One runtime binding allowed')
    binding=closed(strict_json(read_bytes(package_root,candidates[0]['path'])),
                   'mode jobId runId generation nonce approvalRef bridgeSha256 helperSha256 linuxSourceRoot linuxJobPath managerSha256 pythonSha256 windowsRoot windowsPartition_bytes diagnosticReserve_bytes stopSealReserve_s lease_s storage programs libraries environment adapterEvidenceRef')
    import re
    for key in ('mode','nonce','approvalRef','bridgeSha256','helperSha256','linuxSourceRoot','linuxJobPath','managerSha256','pythonSha256','windowsRoot','adapterEvidenceRef'):
        if not isinstance(binding[key],str) or not binding[key]:raise ContractError('InvalidType','/runtime/'+key,'Nonempty string required')
    for key in ('bridgeSha256','helperSha256','managerSha256','pythonSha256'):
        if not re.fullmatch('[0-9a-f]{64}',binding[key]):raise ContractError('InvalidType','/runtime/'+key,'Lowercase SHA256 required')
    for key in ('generation','windowsPartition_bytes','diagnosticReserve_bytes','stopSealReserve_s','lease_s'):
        if type(binding[key]) is not int or binding[key]<0:raise ContractError('InvalidType','/runtime/'+key,'Nonnegative integer required')
    if not 0<=binding['diagnosticReserve_bytes']<binding['windowsPartition_bytes']:
        raise ContractError('InvalidType','/runtime/diagnosticReserve_bytes','Reserve must fit finite Windows partition')
    if binding['mode']!='explicit_configured_manager':
        raise ContractError('InvalidType','/runtime/mode','No automatic manager/root/backend route')
    for key in ('jobId','runId','generation'):
        if binding[key]!=value[key]:raise ContractError('IdentityMismatch','/runtime/'+key,'Stale runtime binding')
    ids={a['id'] for a in value['inputArtifacts']+value['outputArtifacts']}
    if binding['approvalRef'] not in ids or binding['adapterEvidenceRef'] not in ids:
        raise ContractError('IdentityMismatch','/runtime','Actual setup authorization and installed-version adapter evidence required')
    expected_root='/mnt/c/'+str(Path(__file__).resolve().parents[2]).replace('\\','/').split('/mnt/c/',1)[-1] if sys.platform=='linux' else '/mnt/c/'+str(Path(__file__).resolve().parents[2]).replace('\\','/').split(':/',1)[1]
    if binding['linuxSourceRoot']!=expected_root:
        raise ContractError('UnsafePath','/runtime/linuxSourceRoot','Helper source must remain in the owned B checkout')
    if binding['helperSha256']!=digest(Path(__file__).read_bytes()):
        raise ContractError('HashMismatch','/runtime/helperSha256','Helper changed after configuration preparation')
    expected_storage='/var/lib/vehicle-cfd-owned/'+value['runId']
    current_paths=(expected_storage+'/payload.fs',expected_storage+'/payload.img')
    if (binding['storage'].get('root'),binding['storage'].get('backingFile')) !=current_paths:
        raise ContractError('UnsafePath','/runtime/storage','Only the exact new run-nonce image/mount paths are admissible')
    if type(binding['lease_s']) is not int or not 0<binding['lease_s']<=value['budget']['cancelGrace_s']:
        raise ContractError('InvalidType','/runtime/lease_s','Explicit lease must fit cancellation grace')
    if not value['budget']['cancelGrace_s']<=binding['stopSealReserve_s']<value['budget']['wall_s']:
        raise ContractError('InvalidType','/runtime/stopSealReserve_s','Finite stop/seal reserve required inside block')
    closed(binding['storage'],'backend root mountId rootInode device backingFile backingInode allocatedLimit_bytes perFileLimit_bytes inodeLimit partition_bytes directoryLimit_bytes')
    if binding['storage']['backend']!='persistent_loop_ext4_inode_fsize_dirlimit_v1':
        raise ContractError('RuntimeBlocked','/runtime/storage/backend','No automatically chosen persistent backend')
    for key in ('root','device','backingFile'):
        if not isinstance(binding['storage'][key],str) or not binding['storage'][key].startswith('/'):
            raise ContractError('UnsafePath','/runtime/storage/'+key,'Absolute Linux path required')
    for key in ('mountId','rootInode','backingInode','allocatedLimit_bytes','perFileLimit_bytes','inodeLimit','partition_bytes','directoryLimit_bytes'):
        if type(binding['storage'][key]) is not int or binding['storage'][key]<=0:
            raise ContractError('InvalidType','/runtime/storage/'+key,'Explicit positive kernel storage bound/identity required')
    closed(binding['programs'],'blockMesh checkMesh simpleFoam')
    for name,program in binding['programs'].items():
        closed(program,'path sha256')
        if not isinstance(program['path'],str) or not isinstance(program['sha256'],str) or not re.fullmatch('[0-9a-f]{64}',program['sha256']):raise ContractError('InvalidType','/runtime/programs/'+name,'Fixed path and SHA256 required')
        path=PurePosixPath(program['path'])
        if (not str(path).startswith('/usr/lib/openfoam/openfoam2606/') or path.name!=name
                or '..' in path.parts):
            raise ContractError('UnsafePath','/runtime/programs/'+name,'Unregistered native program path')
    if not isinstance(binding['libraries'],list) or not binding['libraries']:
        raise ContractError('MissingField','/runtime/libraries','Explicit trusted native libraries required')
    for library in binding['libraries']:
        closed(library,'path sha256')
        if not isinstance(library['path'],str) or not isinstance(library['sha256'],str) or not re.fullmatch('[0-9a-f]{64}',library['sha256']):raise ContractError('InvalidType','/runtime/libraries','Fixed path and SHA256 required')
        if not library['path'].startswith('/usr/lib/openfoam/openfoam2606/'):
            raise ContractError('UnsafePath','/runtime/libraries','Only fixed installed OpenCFD libraries allowed')
    closed(binding['environment'],'WM_PROJECT_DIR FOAM_ETC LD_LIBRARY_PATH')
    for key,text in binding['environment'].items():
        if not isinstance(text,str) or not text or any(not p.startswith('/usr/lib/openfoam/openfoam2606/') and p!='/usr/lib/openfoam/openfoam2606' for p in text.split(':')):
            raise ContractError('UnsafePath','/runtime/environment/'+key,'Only explicit installed OpenCFD paths allowed')
    if type(binding['windowsPartition_bytes']) is not int or binding['windowsPartition_bytes']<=0:
        raise ContractError('InvalidType','/runtime/windowsPartition_bytes','Finite Windows partition required')
    if binding['storage']['partition_bytes']+binding['windowsPartition_bytes']>value['budget']['output_bytes']:
        raise ContractError('InvalidType','/runtime/storage','Root partitions exceed job logical output budget')
    return binding


def storage_from_binding(binding: Record) -> BoundedFilesystemGuard:
    s=binding['storage']
    return BoundedFilesystemGuard(Path(s['root']),s['mountId'],s['rootInode'],s['device'],Path(s['backingFile']),
                                  s['backingInode'],s['allocatedLimit_bytes'],s['perFileLimit_bytes'],
                                  s['inodeLimit'],s['partition_bytes'],s['directoryLimit_bytes'])



_OPENCFD2606_RC2_SOURCES: Final[tuple[tuple[str,str],...]] = (
    ('/usr/lib/openfoam/openfoam2606/applications/utilities/mesh/manipulation/checkMesh/checkMesh.C',
     '0af1bfe434db0460eb14a7e9ba2d44a59f1c81d34082a90e010abf31f9813644'),
    ('/usr/lib/openfoam/openfoam2606/src/functionObjects/forces/forces/forces.C',
     '4e6e563622b3f88b0cba5b3ddb477823ac3e1ed47c2910d9453a986206de9a00'),
    ('/usr/lib/openfoam/openfoam2606/src/functionObjects/field/wallShearStress/wallShearStress.C',
     '6825dc3e5976d84100129aafd3ed5abd736000c8c698292bfa0407bb5d372a4a'),
)


def _opencfd2606_rc2_mesh_result(stdout: bytes, stderr: bytes) -> bool:
    """checkMesh.C emits a verdict then End, and can return zero after failures."""
    import re
    lines = [line.strip() for line in stdout.splitlines() if line.strip()]
    return (bool(lines) and lines[-1] == b'End' and lines.count(b'Mesh OK.') == 1
            and stdout.count(b'Mesh OK.') == 1 and b'Mesh OK.' not in stderr
            and not re.search(rb'Failed\s+\d+\s+mesh checks|FOAM FATAL', stdout + b'\n' + stderr))


def select_mesh_parser(spec: Record) -> Callable[[bytes, bytes], bool]:
    """One immutable installed package/source contract; unknown tuples block."""
    from tools.cfd.contracts import closed
    if (spec['distribution'], spec['version'], spec['packageVersion']) != ('OpenCFD', 'v2606', '2606.0~rc2-1'):
        raise ContractError('RuntimeBlocked', '', 'Unregistered installed OpenCFD version; no fallback')
    if not isinstance(spec['sources'], list):
        raise ContractError('RuntimeBlocked', '', 'Exact installed source identities required')
    sources: list[tuple[str,str]] = []
    for row in spec['sources']:
        closed(row, 'path sha256')
        if not isinstance(row['path'],str) or not isinstance(row['sha256'],str):
            raise ContractError('RuntimeBlocked','','Installed source path/hash must be strings')
        sources.append((row['path'], row['sha256']))
    if (len(sources)!=len(_OPENCFD2606_RC2_SOURCES)
            or any(row not in _OPENCFD2606_RC2_SOURCES for row in sources)
            or len(set(sources))!=len(sources)):
        raise ContractError('RuntimeBlocked', '', 'No parser registered for these installed source hashes')
    return _opencfd2606_rc2_mesh_result


def installed_adapter(value:Record,binding:Record,package_root:Path)->Record:
    from tools.cfd.contracts import closed,read_bytes,safe_relative
    art=next(a for a in value['inputArtifacts'] if a['id']==binding['adapterEvidenceRef'])
    if art['role']!='installed_adapter_evidence':raise ContractError('RuntimeBlocked','','Installed-version evidence role missing')
    raw=read_bytes(package_root,art['path'])
    if len(raw)!=art['bytes'] or digest(raw)!=art['sha256']:
        raise ContractError('HashMismatch','','Installed adapter evidence changed')
    spec=closed(strict_json(raw),
                'distribution version packageVersion sources requiredOutputs rawForcesAuthority wallShearStressUnitPolicy')
    select_mesh_parser(spec)
    try:
        for row in spec['sources']:
            FixedProgram(Path(row['path']),row['sha256']).verify()
        packages=subprocess.run(['/usr/bin/dpkg-query','-W','-f=${Package} ${Version} ${Status}\n',
                                 'openfoam2606','openfoam2606-source'],capture_output=True,timeout=3,check=False)
    except (OSError,subprocess.SubprocessError) as exc:
        raise ContractError('RuntimeBlocked','','Installed source/package evidence is unavailable') from exc
    expected={b'openfoam2606 2606.0~rc2-1 install ok installed',
              b'openfoam2606-source 2606.0~rc2-1 install ok installed'}
    if packages.returncode!=0 or set(packages.stdout.splitlines())!=expected:
        raise ContractError('RuntimeBlocked','','Installed package identity does not match the selected adapter')
    if not isinstance(spec['requiredOutputs'],list) or not spec['requiredOutputs']:
        raise ContractError('MissingField','','Explicit installed-format raw output paths required')
    for relative in spec['requiredOutputs']:
        if not isinstance(relative,str):raise ContractError('InvalidType','','Required output path must be text')
        safe_relative(relative)
    if spec['rawForcesAuthority']!='forces' or spec['wallShearStressUnitPolicy']!='record_actual_dimensions':
        raise ContractError('InvalidType','','Raw forces and actual dimensional shear output must be retained')
    return spec

def inspect_configured(value: Record, binding: Record, *, session=None) -> Record:
    """Read-only prerequisite query; does not create scopes or lower any limit."""
    import resource
    if session is None or os.getuid() in (0,1000):
        raise ContractError('RuntimeBlocked','','Registered fresh DynamicUser ownership-ready mapping required')
    if landlock_abi()<3:raise ContractError('RuntimeBlocked','','Landlock ABI3+ unavailable')
    FixedProgram(Path('/usr/bin/python3.12'),binding['pythonSha256']).verify()
    FixedProgram(Path('/usr/bin/systemd-run'),binding['managerSha256']).verify()
    for program in [*binding['programs'].values(),*binding['libraries']]:
        FixedProgram(Path(program['path']),program['sha256']).verify()
    from tools.cfd.task20_configuration import registered_adapter
    registered_adapter(value,binding,Path(binding['linuxJobPath']).parent)
    from tools.cfd.task20_storage import MappedStorage
    storage=MappedStorage(session)
    facts=storage.verify(require_process_limit=False)
    if any(path.name!='lost+found' for path in storage.root.iterdir()):
        raise ContractError('RuntimeBlocked','','Preconfigured native filesystem is not a fresh owned execution root; no reuse/reformat')
    lost=storage.root/'lost+found'
    if session is None and lost.exists() and any(lost.iterdir()):
        raise ContractError('OwnershipOrRecoveryUnknown','','Persistent recovered bytes exist; preserve and reconcile, never discard')
    return {'status':'prepared_for_explicit_manager','nativeStagesStarted':0,'uid':os.getuid(),
            'storage':facts,'landlockAbi':landlock_abi(),'processLimitsConfigured':False,
            'reason':'Read-only prerequisite facts; future helper must configure and reverify its owned cgroup/file limit before any stage'}


class _Lease:
    """Mutable heartbeat/cancel state, scoped to the original job tuple."""
    def __init__(self,value:Record,binding:Record):
        import threading
        self.value,self.binding=value,binding
        self.last=time.monotonic();self.cancel=False;self.closed=False
        self.thread=threading.Thread(target=self._read,daemon=True)
        self.thread.start()
    def _read(self)->None:
        while True:
            raw=sys.stdin.buffer.readline(4097)
            if not raw or len(raw)>4096:self.closed=True;return
            try:
                message=strict_json(raw)
                closed_message=__import__('tools.cfd.contracts',fromlist=['closed']).closed(message,'action jobId runId generation nonce')
                if any(message[k]!=(self.binding['nonce'] if k=='nonce' else self.value[k]) for k in ('jobId','runId','generation','nonce')):
                    self.closed=True;return
                if message['action']=='cancel':self.cancel=True
                elif message['action']!='lease':self.closed=True;return
                self.last=time.monotonic()
            except ContractError:self.closed=True;return
    def valid(self)->bool:return not self.closed and time.monotonic()-self.last<=self.binding['lease_s']


def _emit(message:Record)->None:
    raw=encoded(message)
    if len(raw)>1048576:raise ContractError('InvalidType','','Native event exceeds bounded frame')
    sys.stdout.buffer.write(raw);sys.stdout.buffer.flush()


def _require_outputs_absent(work: Path, required: tuple[str, ...]) -> None:
    """Freshness is create-after-launch, never a timestamp or deletion policy."""
    import stat
    from tools.cfd.contracts import safe_relative
    if len({relative.casefold() for relative in required}) != len(required):
        raise ContractError('UnsafePath', '', 'Required output paths must be unique')
    for relative in required:
        target = work.joinpath(*safe_relative(relative))
        for path in (target, *target.parents):
            if path == work.parent:
                break
            try:
                info = path.lstat()
            except FileNotFoundError:
                continue
            if path == target:
                raise ContractError('IdentityMismatch', '', 'Required output already exists before native launch: ' + relative)
            if not stat.S_ISDIR(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
                raise ContractError('UnsafePath', '', 'Required output ancestor is not an unaliased directory')


def _check_native_journal_deadline(deadline_s: float, session, lease) -> None:
    now = time.monotonic()
    if now >= deadline_s:
        raise ContractError('BlockBudgetExceeded', '', 'Native journal exceeded the original guest deadline')
    if session is not None:
        cancellation = session.gate.cancel_deadline
        if cancellation is None:
            if lease.cancel:
                raise ContractError('Cancelled', '', 'Native cancellation boundary is not yet available')
        else:
            cancellation.remaining(time.monotonic())


def _append_native_journal(spool: NativeSpool, raw: bytes, check: Callable[[], None],
                           precharge: Callable[[bytes], None]) -> None:
    for offset in range(0, len(raw), 65536):
        check()
        chunk = raw[offset:offset + 65536]
        precharge(chunk)
        check()
        spool.write(chunk, check)
    spool.sync(check)


def execute_configured(value:Record,binding:Record,package_root:Path,*,session=None)->int:
    """Private ready sessions always join their lease reader on every exit path."""
    if session is None:
        with ExitStack() as resources:
            return _execute_configured(value,binding,package_root,resources=resources)
    from tools.cfd.task20_lease import NativeLease
    lease=NativeLease(value,binding,session)
    try:
        with ExitStack() as resources:
            return _execute_configured(value,binding,package_root,session=session,lease=lease,resources=resources)
    finally:
        lease.close()


def _execute_configured(value:Record,binding:Record,package_root:Path,*,resources:ExitStack,session=None,lease=None)->int:
    """Actual configured single-rank path. Only an authorized manager invokes it.

    Native stages require the fresh DynamicUser session; root never enters solver.
    Preconfigured persistent storage is required; no loop/format/mount here.
    """
    from tools.cfd.contracts import locked_open,read_bytes,safe_relative
    import base64
    import shutil
    import stat
    started=time.monotonic();budget=value['budget']
    if type(budget.get('solverCalls')) is not int or budget['solverCalls'] != 1:
        raise ContractError('RuntimeBlocked', '/budget/solverCalls', 'Native execution requires one explicitly permitted solver slot')
    deadline_s = session.deadline.end if session is not None else started + budget['wall_s']
    def check_deadline() -> None:
        if time.monotonic() >= deadline_s:
            raise ContractError('BlockBudgetExceeded', '', 'Preparation/export exhausted the original guest deadline')
    if session is not None:lease.poll_before_start()
    check_deadline()
    if budget['cpuWorkers']<1:raise ContractError('InvalidType','','Worker request missing')
    if session is None:inspect_configured(value,binding)
    else:inspect_configured(value,binding,session=session)
    if session is None:adapter=installed_adapter(value,binding,package_root)
    else:
        from tools.cfd.task20_configuration import registered_adapter
        adapter=registered_adapter(value,binding,package_root)
    # Validate the exact dispatch before even the snapshot helper can launch.
    select_mesh_parser(adapter)
    required=tuple(adapter['requiredOutputs'])
    from tools.cfd.task20_storage import MappedStorage
    storage=MappedStorage(session) if session is not None else storage_from_binding(binding)
    root=storage.root
    work=root/'case';outputs=root/'native-logs'
    _require_outputs_absent(work,required)
    if any(art['role']=='case_input' and art['path'] in {'case/'+p for p in required}
           for art in value['inputArtifacts']):
        raise ContractError('IdentityMismatch','','A required fresh output is already a frozen case input')
    policy_art=next(a for a in value['outputArtifacts'] if a['role']=='budget_policy')
    policy=strict_json(read_bytes(package_root,policy_art['path']))
    if policy['parallel']['nRanks']!=1:raise ContractError('RuntimeBlocked','','MPI native adapter not configured; no serial fallback')
    identity=process_identity(os.getpid())
    nonce=uuid.UUID(value['runId']).hex
    group_type=CgroupBinding
    if session is not None:
        from tools.cfd.task20_cgroup import NativeGroup
        group_type=NativeGroup
        session.deadline.remaining(time.monotonic()+session.deadline.reserve)
    invocation=session.invocation_id if session is not None else subprocess.run(['/usr/bin/systemctl','show','cfdjob'+nonce+'.service','--property=InvocationID','--value'],capture_output=True,timeout=3,check=True).stdout.decode().strip()
    cgroup=group_type(Path(identity.cgroup_path),identity.cgroup_inode,identity.boot_id,identity.uid,
                         'cfdjob'+nonce+'.service',invocation,budget['cpuWorkers'],budget['memory_bytes'])
    # This explicit entry is invoked only after parent-coordinated authorization.
    # It writes the exact delegated nonce subgroup, never a shared group.
    if session is not None:lease.poll_before_start()
    cgroup.configure_owned_limits()
    establish_process_file_limit(storage.per_file_limit_bytes)
    storage.verify()
    if session is not None:lease.poll_before_start()
    outputs.mkdir(exist_ok=False)
    confinement=confine_native_writes(root)
    if session is None:lease=_Lease(value,binding)
    else:
        lease.poll_before_start()
        lease.start()
    def check_lease() -> None:
        if lease.cancel:
            raise ContractError('Cancelled', '', 'Cancellation observed during native preparation')
        if not lease.valid():
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native lease unavailable during preparation')
    check_lease()
    _emit({'event':'owner','jobId':value['jobId'],'runId':value['runId'],'generation':value['generation'],
           'nonce':binding['nonce'],'uid':identity.uid,'sessionId':identity.session_id,'pid':identity.pid,'startTicks':identity.start_ticks,'pgid':identity.pgid,
           'bootId':identity.boot_id,'cgroupPath':identity.cgroup_path,'cgroupInode':identity.cgroup_inode,
           'unitName':cgroup.unit_name,'unitInvocationId':cgroup.unit_invocation_id,'storage':storage.verify(),'confinement':confinement})
    snapshot_argv=['/usr/bin/python3.12','-I','-S','-B',str(Path(__file__).resolve()),'snapshot','--job',binding['linuxJobPath']]
    if session is not None:
        snapshot_inputs(value,binding,package_root,storage_guard=storage,quiet=True,deadline_s=deadline_s,
                        control_check=check_lease)
        snapshot=subprocess.CompletedProcess(snapshot_argv,0,b'',b'')
    else:
        snapshot=subprocess.run(snapshot_argv,stdin=subprocess.DEVNULL,capture_output=True,
                             timeout=max(.001,deadline_s-binding['stopSealReserve_s']-time.monotonic()),
                            env={'PATH':'/usr/bin:/bin','LC_ALL':'C','PYTHONDONTWRITEBYTECODE':'1'})
    for name,raw in (('snapshot.stdout',snapshot.stdout),('snapshot.stderr',snapshot.stderr)):
        if len(raw)>budget['log_bytes']:raise ContractError('LogBudgetExceeded','','Snapshot output limit exceeded')
        with (outputs/name).open('xb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
    _emit({'event':'snapshot_finished','argv':snapshot_argv,'nativeExit':snapshot.returncode,
           'stdoutPath':'native-logs/snapshot.stdout','stderrPath':'native-logs/snapshot.stderr'})
    if snapshot.returncode!=0:raise ContractError('StageFailure','','Frozen input snapshot utility failed; no solver launched')
    libraries={item['path']:item['sha256'] for item in binding['libraries']}
    def verify_case()->Record:
        import re
        # Recheck after snapshot and before each native stage, including solver.
        _require_outputs_absent(work,required)
        for path,sha in libraries.items():FixedProgram(Path(path),sha).verify()
        control=(work/'system/controlDict').read_text('ascii')
        # Installed-version adapter evidence must establish these exact functions
        # and raw outputs. Arbitrary function code/commands/includes remain rejected.
        if not re.search(r'\bapplication\s+simpleFoam\s*;',control):
            raise ContractError('InvalidType','','Explicit steady simpleFoam case required')
        declared=[]
        for match in re.finditer(r'\blibs\s*\((.*?)\)\s*;',control,re.S):
            names=re.findall(r'"([^"]+)"',match[1]);declared.extend(names)
        if not declared or not set(declared)<=set(libraries):
            raise ContractError('UnsafePath','','Case library list differs from fixed hash allowlist')
        clean=re.sub(r'\blibs\s*\(.*?\)\s*;','',control,flags=re.S)
        if any(re.search(pattern,clean,re.I) for pattern in (r'\bcodeStream\b',r'\bcoded\w*',r'#',r'\$[({]',r'`',r'\b(?:execute|command|system)\s')):
            raise ContractError('UnsafePath','','Executable dictionary directive rejected')
        types=re.findall(r'\btype\s+(\w+)\s*;',control)
        if sorted(types)!=['forces','wallShearStress']:
            raise ContractError('InvalidType','','Exactly one raw forces and wallShearStress function in the single solver run required')
        if not re.search(r'\bwriteFields\s+true\s*;',control):
            raise ContractError('InvalidType','','Required wallShearStress field output must be explicitly enabled in this run')
        if not re.search(r'\bsimulationType\s+RAS\s*;',(work/'constant/turbulenceProperties').read_text('ascii')):
            raise ContractError('InvalidType','','Explicit RANS case required; no laminar/URANS fallback')
        if not re.search(r'\bSIMPLE\s*\{',(work/'system/fvSolution').read_text('ascii')):
            raise ContractError('InvalidType','','Explicit SIMPLE configuration required')
        for path in work.rglob('*'):
            if path.is_symlink() or (path.is_file() and path.stat().st_nlink!=1):
                raise ContractError('UnsafePath','','Native case alias rejected')
        return {'caseVerified':True}
    def mesh_verdict(stage:StageRun)->bool:
        if stage.name!='checkMesh' or stage.contract_exit!=0 or not stage.cleanup_confirmed:
            return False
        def check_mesh() -> None:
            supervisor._require_stage_start(supervisor.deadline - supervisor.stop_seal_reserve_s)
        check_mesh()
        stdout = read_native_spool(stage.stdout_segments, storage.per_file_limit_bytes, check_mesh)
        check_mesh()
        stderr = read_native_spool(stage.stderr_segments, storage.per_file_limit_bytes, check_mesh)
        check_mesh()
        verdict = stage_verdict(stage.name,stage.native_exit,stdout,
                                adapter_spec=adapter,stderr=stderr)[0]==0
        check_mesh()
        return verdict
    verify_case()
    input_file_ids: set[tuple[int,int]]=set()
    for path in work.rglob('*'):
        if path.is_file():
            with locked_open(path) as stream:
                info=os.fstat(stream.fileno());input_file_ids.add((info.st_dev,info.st_ino))
    native_seq=0;native_previous='0'*64
    journal_error: ContractError | OSError | None = None
    def check_journal() -> None:
        _check_native_journal_deadline(deadline_s, session, lease)

    def native_record(event:Record)->None:
        nonlocal native_seq,native_previous,journal_error
        if journal_error is not None:
            raise journal_error
        try:
            check_journal()
            native_seq+=1
            record={'seq':native_seq,'previousRecordHash':native_previous,'runId':value['runId'],
                    'generation':value['generation'],'nonce':binding['nonce'],'event':event}
            raw=encoded(record)
            if supervisor.log_bytes + len(raw) > supervisor.max_logs:
                raise ContractError('LogBudgetExceeded', '', 'Native journal exceeds the original native grant')
            def precharge(chunk: bytes) -> None:
                if session is not None:
                    lease.precharge_log('native.events.jsonl', chunk)
                supervisor.log_bytes += len(chunk)
            _append_native_journal(journal_spool, raw, check_journal, precharge)
            native_previous=digest(raw)
            check_journal()
            _emit(event)
            check_journal()
        except (ContractError, OSError) as error:
            journal_error=error
            raise
    supervisor=OwnedSupervisor(cgroup=cgroup,storage=storage,programs={k:FixedProgram(Path(v['path']),v['sha256']) for k,v in binding['programs'].items()},
            case_root=work,output_root=outputs,block_wall_s=budget['wall_s'],block_deadline_s=deadline_s,
            solver_wall_s=budget['solverWall_s'],log_bytes=budget['log_bytes'],
            stop_seal_reserve_s=binding['stopSealReserve_s'],cancel_grace_s=budget['cancelGrace_s'],
            journal=native_record,cancelled=lambda:lease.cancel,lease_valid=lease.valid,mesh_verdict=mesh_verdict,
            verify_generated_case=verify_case,trusted_environment=binding['environment'])
    journal_spool = resources.enter_context(NativeSpool(root/'native.events.jsonl',
        storage.per_file_limit_bytes, supervisor.log_inodes, check_journal))
    if session is not None:
        supervisor.max_logs=session.log_grant['native_bytes']
        supervisor.stop_grace_bound_s = session.configuration.stop_bound_s
        supervisor.original_cancel_deadline = lambda: (session.gate.cancel_deadline.end if session.gate.cancel_deadline else None)
        lease.record=native_record
        lease.send_precharge=_emit
        supervisor.solver_authorize=lease.authorize_solver
        supervisor.log_precharge=lease.precharge_log
        if len(snapshot.stdout)+len(snapshot.stderr)>supervisor.max_logs:
            raise ContractError('LogBudgetExceeded','','Snapshot consumes more than the original native grant')
        if snapshot.stdout or snapshot.stderr:
            raise ContractError('OwnershipOrRecoveryUnknown','','Ready-session snapshot unexpectedly produced raw output')
    supervisor.log_bytes=len(snapshot.stdout)+len(snapshot.stderr)
    stages=supervisor.run_case();code=stages[-1].contract_exit if stages else 8
    producer=None
    if code==0:
        solver=stages[-1];owner=solver.owner
        if (tuple(s.name for s in stages)!=('blockMesh','checkMesh','simpleFoam')
                or any(s.native_exit!=0 or s.contract_exit!=0 or not s.cleanup_confirmed for s in stages)
                or supervisor.solver_calls!=1 or owner is None
                or solver.argv!=(binding['programs']['simpleFoam']['path'],'-case',str(work))
                or (owner.cgroup_path,owner.cgroup_inode,owner.boot_id,owner.uid)
                   !=(str(cgroup.path),cgroup.inode,cgroup.boot_id,cgroup.uid)):
            raise ContractError('OwnershipOrRecoveryUnknown','','Required outputs lack this single solver native receipt')
        producer={'jobId':value['jobId'],'runId':value['runId'],'generation':value['generation'],
                  'nonce':binding['nonce'],'name':solver.name,'argv':list(solver.argv),
                  'nativeExit':solver.native_exit,'contractExit':solver.contract_exit,
                  'pid':owner.pid,'startTicks':owner.start_ticks,'bootId':owner.boot_id,
                  'cgroupPath':owner.cgroup_path,'cgroupInode':owner.cgroup_inode,
                  'uid':owner.uid,'cleanupConfirmed':solver.cleanup_confirmed,
                  'solverCalls':supervisor.solver_calls,'nativeJournalRecordHash':native_previous}
    captured=0
    stage_segments = {segment.path: segment for stage in stages
                      for segment in (*stage.stdout_segments, *stage.stderr_segments)}
    snapshot_log_paths = {outputs / 'snapshot.stdout', outputs / 'snapshot.stderr'}
    native_log_paths = set(stage_segments) | snapshot_log_paths
    exported_segments: set[Path] = set()
    def verify_native_log_inventory() -> None:
        check_journal()
        for stage in stages:
            if not stage.stdout_segments or not stage.stderr_segments:
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                                    'Native log unsealed after ' + stage.name + ': ' + stage.reason)
        try:
            if not stat.S_ISDIR(outputs.lstat().st_mode):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log directory changed')
            actual = set()
            with os.scandir(outputs) as entries:
                for entry in entries:
                    check_journal()
                    path = outputs / entry.name
                    info = path.lstat()
                    check_journal()
                    if (path not in native_log_paths or not stat.S_ISREG(info.st_mode)
                            or info.st_nlink != 1):
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unregistered native log path')
                    if session is not None and path in snapshot_log_paths and info.st_size != 0:
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Snapshot log has unprecharged bytes')
                    actual.add(path)
            check_journal()
        except FileNotFoundError as exc:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log inventory is missing') from exc
        if actual != native_log_paths:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log inventory changed')

    # Keep each required file open from validation through its actual export.
    # Hash the emitted bytes from that same handle, never a later pathname read.
    with ExitStack() as capture_handles:
        required_streams: dict[Path,BinaryIO]={}
        required_file_ids: set[tuple[int,int]]=set()
        missing=[]
        if code==0:
            for relative in required:
                path=work.joinpath(*safe_relative(relative))
                try:
                    if not stat.S_ISREG(path.lstat().st_mode):
                        raise ContractError('UnsafePath','','Required output must be a regular file')
                    stream=capture_handles.enter_context(locked_open(path))
                except FileNotFoundError:
                    missing.append(relative);continue
                info=os.fstat(stream.fileno())
                if (info.st_dev,info.st_ino) in input_file_ids:
                    raise ContractError('UnsafePath','','Required output aliases an original input inode')
                if (info.st_dev,info.st_ino) in required_file_ids:
                    raise ContractError('UnsafePath','','Required outputs alias the same file identity')
                required_file_ids.add((info.st_dev,info.st_ino))
                if info.st_size==0:missing.append(relative)
                required_streams[path]=stream
            if missing:
                code=7;_emit({'event':'missing_required_raw_outputs','paths':missing,'reason':'Native zero retained; recording/resources incomplete'})
        native_record({'event':'resources_pre_export','limits':cgroup.verify(),'storage':storage.verify(),'solverCalls':supervisor.solver_calls})
        # Export failure preserves the persistent native filesystem.
        exported_file_ids: set[tuple[int,int]]=set()
        def export_paths():
            verify_native_log_inventory()
            for path in sorted(root.rglob('*')):
                check_journal()
                parts = path.relative_to(root).parts
                if parts[0] == 'native-logs':
                    if path == outputs:
                        if not stat.S_ISDIR(path.lstat().st_mode):
                            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log directory changed')
                    elif path not in native_log_paths:
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unregistered native log path')
                if parts[0] == 'native.events.jsonl' or parts[0].startswith('native.events.jsonl.'):
                    if len(parts) != 1:
                        raise ContractError('UnsafePath', '', 'Native journal segment cannot contain nested paths')
                    continue
                yield path
            journal_segments = journal_spool.finish(check_journal)
            verify_native_log_inventory()
            expected = {segment.path for segment in journal_segments}
            actual = set()
            for path in root.iterdir():
                check_journal()
                if path.name == 'native.events.jsonl' or path.name.startswith('native.events.jsonl.'):
                    actual.add(path)
            if actual != expected:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native journal segment inventory changed')
            stage_segments.update({segment.path: segment for segment in journal_segments})
            yield from (segment.path for segment in journal_segments)

        for path in export_paths():
            check_deadline()
            info=path.lstat()
            if stat.S_ISDIR(info.st_mode):continue
            if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1:
                raise ContractError('UnsafePath','','Native output alias/special file')
            rel=path.relative_to(root).as_posix()
            with ExitStack() as export_handle:
                stream=required_streams.get(path)
                if stream is None:stream=export_handle.enter_context(locked_open(path))
                opened=os.fstat(stream.fileno());hasher=hashlib.sha256();offset=0
                if (info.st_dev,info.st_ino)!=(opened.st_dev,opened.st_ino):
                    raise ContractError('IdentityMismatch','','Native output path changed before capture')
                segment=stage_segments.get(path)
                if segment is not None and (opened.st_dev,opened.st_ino,opened.st_size)!=(
                        segment.device,segment.inode,segment.size):
                    raise ContractError('IdentityMismatch','','Native log segment changed before export')
                if (opened.st_dev,opened.st_ino) in exported_file_ids:
                    raise ContractError('UnsafePath','','Native export paths alias the same file identity')
                exported_file_ids.add((opened.st_dev,opened.st_ino))
                while chunk:=stream.read(32768):
                    check_deadline()
                    hasher.update(chunk)
                    text=base64.b64encode(chunk).decode('ascii')
                    _emit({'event':'artifact_chunk','path':rel,'offset':offset,'base64':[text[i:i+4096] for i in range(0,len(text),4096)]})
                    offset+=len(chunk)
                after=os.fstat(stream.fileno());named=path.lstat()
                if ((opened.st_dev,opened.st_ino,opened.st_size,opened.st_mtime_ns,1)
                        !=(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_nlink)
                        or offset!=opened.st_size or (named.st_dev,named.st_ino)!=(opened.st_dev,opened.st_ino)):
                    raise ContractError('IdentityMismatch','','Native output changed during capture')
            sha=hasher.hexdigest()
            if segment is not None:
                if sha!=segment.sha256:
                    raise ContractError('IdentityMismatch','','Native log segment bytes changed before export')
                exported_segments.add(path)
            _emit({'event':'artifact_end','path':rel,'bytes':offset,'sha256':sha})
            if code==0 and path in required_streams:
                captured+=1
                native_record({'event':'required_output_captured','path':rel,'bytes':offset,'sha256':sha,
                               'fileId':f'{opened.st_dev}:{opened.st_ino}','producer':producer})
        if code==0 and captured!=len(required):
            raise ContractError('IdentityMismatch','','Required output path set changed during capture')
        if exported_segments!=set(stage_segments):
            raise ContractError('IdentityMismatch','','Original native log segment inventory changed during export')
        verify_native_log_inventory()
    final_bytes = 0
    for path in (root, *root.rglob('*')):
        check_deadline()
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) and not stat.S_ISDIR(info.st_mode):
            raise ContractError('UnsafePath', '', 'Final native inventory contains an unsupported inode')
        final_bytes += info.st_size
    facts=cgroup.verify()
    _emit({'event':'finished','contractExit':code,'solverCalls':supervisor.solver_calls,'log_bytes':supervisor.log_bytes,
           'wall_s':time.monotonic()-started,'limits':facts,'storage':storage.verify(),
           'cleanupConfirmed':all(stage.cleanup_confirmed for stage in stages),'nativeStageCount':len(stages),
           'finalLogical_bytes':final_bytes,
           'positiveLogical_bytes':None,'positiveHistoryMethod':None,
           'requiredOutputsBound':code==0 and captured==len(required)})
    return code


def runtime_main()->int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('probe','inspect','execute','manager','cleanup','snapshot','limits-probe'))
    parser.add_argument('--job',type=Path)
    parser.add_argument('--private-seal', action='store_true')
    args=parser.parse_args()
    try:
        if args.action=='probe':print(json.dumps(readonly_probe(),ensure_ascii=True));return 3
        if args.action=='limits-probe':
            raise ContractError('RuntimeBlocked', '/action',
                                'Missing protected runtime authority; public limits-probe is disabled')
        if args.action=='cleanup':
            raise ContractError('RuntimeBlocked', '/action',
                                'Public cleanup requires the original accounted private inspection')
        if args.job is None or not args.job.is_absolute():raise ContractError('UnsafePath','/job','Absolute frozen job required')
        from tools.cfd.contracts import parse_document
        value=parse_document(args.job.read_bytes(),args.job.parent)
        binding=runtime_binding(value,args.job.parent)
        if binding is None:raise ContractError('RuntimeBlocked','','Runtime binding missing')
        from tools.cfd.task20_authority import read_runtime_policy, require_reader_authority
        from tools.cfd.task20_configuration import load_configuration, verify_dependencies
        authority=read_runtime_policy(value,binding,args.job.parent)
        configuration=load_configuration(value,args.job.parent)
        verify_dependencies(configuration)
        if args.private_seal:
            if args.action != 'inspect':
                raise ContractError('RuntimeBlocked', '', 'Private seal inspection is not an execution action')
            from tools.cfd.task20_native_seal import serve_private_inspection
            return serve_private_inspection(value, binding, args.job.parent)
        if args.action=='manager':
            from tools.cfd.task20_execution import enter_configured_manager
            return enter_configured_manager(value,binding,args.job.parent)
        if args.action=='snapshot':raise ContractError('RuntimeBlocked','','Snapshot writes require the private ready native phase')
        if args.action=='inspect':
            print(json.dumps({'status':'authority_only','authority':require_reader_authority(authority),'runtimeReady':False,
                              'configuredLogicalBound_bytes':configuration.logical_bound,'nativeStagesStarted':0},ensure_ascii=True));return 0
        from tools.cfd.task20_manager import native_ready
        session=native_ready(value,binding,configuration)
        return execute_configured(value,binding,args.job.parent,session=session)
    except ContractError as exc:
        _emit({'event':'error',**exc.diagnostic()});return {'RuntimeBlocked':3,'OwnershipOrRecoveryUnknown':8,'Cancelled':4,'BlockBudgetExceeded':124,'LogBudgetExceeded':124,'SolverBudgetExceeded':124,'StageFailure':6,'StorageFailure':5}.get(exc.code,2)
    except (OSError,subprocess.SubprocessError) as exc:
        _emit({'event':'error','code':'NativeOrStorageFailure','reason':str(exc)});return 5




def file_sha256(path:Path)->str:
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

def snapshot_inputs(value:Record,binding:Record,package_root:Path,*,storage_guard=None,quiet:bool=False,
                    deadline_s:float|None=None,control_check:Callable[[],None]|None=None)->None:
    from tools.cfd.contracts import locked_open,safe_relative
    def check_deadline() -> None:
        if deadline_s is not None and time.monotonic() >= deadline_s:
            raise ContractError('BlockBudgetExceeded', '', 'Snapshot exhausted original guest deadline')
        if control_check is not None:control_check()
    check_deadline()
    storage=storage_guard if storage_guard is not None else storage_from_binding(binding);storage.verify()
    work=storage.root/'case';work.mkdir(exist_ok=False)
    copied=0
    for art in value['inputArtifacts']:
        check_deadline()
        if art['role']!='case_input':continue
        if not art['path'].startswith('case/'):
            raise ContractError('UnsafePath','','Native case input must be under case/')
        relative=safe_relative(art['path']);target=storage.root.joinpath(*relative)
        target.parent.mkdir(parents=True,exist_ok=True)
        hasher=hashlib.sha256();count=0
        with locked_open(package_root.joinpath(*relative)) as source,target.open('xb') as output:
            while chunk:=source.read(32768):
                check_deadline()
                if output.write(chunk)!=len(chunk):raise OSError('Snapshot short write')
                hasher.update(chunk);count+=len(chunk)
            output.flush();os.fsync(output.fileno())
        if count!=art['bytes'] or hasher.hexdigest()!=art['sha256']:
            raise ContractError('HashMismatch','','Source input changed during native snapshot')
        target.chmod(0o444);copied+=1
    if copied==0:raise ContractError('MissingField','','No frozen case inputs')
    if not quiet:print(json.dumps({'copiedFiles':copied,'sourceInventoryVerified':True}))

def inspect_native_cleanup(value: Record, binding: Record, owner: Record, *,
                           query: Callable[[list[str]], bytes] | None = None,
                           deadline: DeadlineGuard | None = None,
                           pulse: Callable[[], None] | None = None) -> Record:
    """Observe the original unit/group under an accounted query and original cutoff."""
    import stat
    from tools.cfd.contracts import closed
    from tools.cfd.task20_helper_protocol import CLEANUP_IDENTITY_FIELDS, parse_unit_properties
    from tools.cfd.task20_native_view import _counters

    if query is None or deadline is None:
        raise ContractError('RuntimeBlocked', '', 'Cleanup inspection requires the original accounted query and deadline')

    def check() -> None:
        if pulse is not None:
            pulse()
        deadline.remaining(time.monotonic())

    def directory_identity(path: Path) -> tuple[int, int]:
        try:
            info = path.lstat()
        except (FileNotFoundError, NotADirectoryError, PermissionError) as exc:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original cleanup cgroup disappeared or is unreadable') from exc
        if not stat.S_ISDIR(info.st_mode):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original cleanup cgroup is not a directory')
        return info.st_dev, info.st_ino

    def population(path: Path) -> int:
        check()
        try:
            raw = (path / 'cgroup.events').read_text(encoding='ascii')
            events = _counters(raw, 'cgroup.events', ('populated',))
        except (UnicodeDecodeError, ContractError) as exc:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original cleanup population is malformed') from exc
        check()
        populated = int(events['populated'])
        if populated not in (0, 1):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original cleanup population is invalid')
        return populated

    check()
    closed(owner,'event jobId runId generation nonce uid sessionId pid startTicks pgid bootId cgroupPath cgroupInode unitName unitInvocationId storage confinement')
    for key in ('jobId','runId','generation'):
        if type(owner[key]) is not type(value[key]) or owner[key]!=value[key]:
            raise ContractError('OwnershipOrRecoveryUnknown','','Cleanup request is stale/cross-run')
    if (type(owner['nonce']) is not str or owner['nonce'] != binding['nonce']
            or type(owner['uid']) is not int or not 0 < owner['uid'] < 0xffffffff or owner['uid'] == 1000
            or type(owner['pid']) is not int or not 0 < owner['pid'] <= 0x7fffffff
            or type(owner['startTicks']) is not int or not 0 < owner['startTicks'] <= 0xffffffffffffffff
            or type(owner['cgroupInode']) is not int or not 0 < owner['cgroupInode'] <= 0xffffffffffffffff
            or any(type(owner[key]) is not str or not owner[key]
                   for key in ('bootId', 'cgroupPath', 'unitName', 'unitInvocationId'))):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Cleanup owner identity or nonce is invalid')
    if Path('/proc/sys/kernel/random/boot_id').read_text().strip()!=owner['bootId']:
        raise ContractError('OwnershipOrRecoveryUnknown','','Boot changed; explicit historical reconciliation required')
    check()
    expected='cfdjob'+uuid.UUID(value['runId']).hex+'.service'
    if owner['unitName']!=expected:raise ContractError('OwnershipOrRecoveryUnknown','','Original manager unit mismatch')
    names = CLEANUP_IDENTITY_FIELDS
    argv = ['/usr/bin/systemctl', 'show', expected, *('--property=' + name for name in names)]
    raw = query(argv)
    check()
    fields = parse_unit_properties(raw, names)
    expected_unit_group = '/cfdr2' + uuid.UUID(value['runId']).hex + '.slice/' + expected
    if fields['ControlGroup'] not in ('', expected_unit_group):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Manager cleanup control group changed')
    invocation = fields['InvocationID']
    if invocation and invocation != owner['unitInvocationId']:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Manager invocation replaced')
    check()
    old_alive=False
    try:
        old=process_identity(owner['pid']);old_alive=old.start_ticks==owner['startTicks'] and old.boot_id==owner['bootId']
    except (FileNotFoundError,ProcessLookupError):old=None
    check()
    group=Path(owner['cgroupPath'])
    expected_group=Path('/sys/fs/cgroup')/('cfdr2'+uuid.UUID(value['runId']).hex+'.slice')/expected/'supervisor'
    if group!=expected_group:raise ContractError('OwnershipOrRecoveryUnknown','','Cleanup group path mismatch')
    try:
        group_exists = group.lstat() is not None
    except FileNotFoundError:
        group_exists = False
    except (NotADirectoryError, PermissionError) as exc:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original cleanup cgroup is unreadable') from exc
    check()
    if group_exists:
        group_before = directory_identity(group)
        original_unit = group.parent
        parent_before = directory_identity(original_unit)
        if group_before[1]!=owner['cgroupInode']:
            raise ContractError('OwnershipOrRecoveryUnknown','','Original cgroup inode replaced')
        try:
            group_populated = population(group)
            groups = [original_unit]
            for path in original_unit.rglob('*'):
                check()
                node = path.lstat()
                if stat.S_ISLNK(node.st_mode):
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Cleanup cgroup tree contains a symlink')
                if stat.S_ISDIR(node.st_mode):
                    groups.append(path)
            processes_empty = True
            for path in groups:
                check()
                if (path / 'cgroup.procs').read_text(encoding='ascii').split():
                    processes_empty = False
                check()
            parent_populated = population(original_unit)
        except (FileNotFoundError, NotADirectoryError, PermissionError, UnicodeDecodeError) as exc:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Cleanup cgroup tree changed or is unreadable') from exc
        check()
        if directory_identity(group) != group_before or directory_identity(original_unit) != parent_before:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original cleanup cgroup identity changed during readback')
        check()
        group_empty = group_populated == 0 and parent_populated == 0 and processes_empty
    else:
        # A vanished subgroup plus one dead birth cannot account for unknown
        # descendants, FDs or namespaces. No registered all-birth exit evidence
        # is available in this closed owner request, so retain ownership.
        group_empty=False
    inactive = fields['ActiveState'] in ('inactive', 'failed') and fields['LoadState'] == 'loaded'
    proven = bool(invocation) and not old_alive and group_empty and inactive
    check()
    return {'controlledEmpty':proven,'bootId':owner['bootId'],'pid':owner['pid'],'startTicks':owner['startTicks'],
            'originalBirthAlive':old_alive,'groupExists':group_exists,'groupEmpty':group_empty,
            'unitName':expected,'unitInvocationId':owner['unitInvocationId'],'unitReadback':fields,
            'signalsSent':0,'reason':'Exact original owner identity checked; bridge exit alone was not used'}


if __name__=='__main__':
    raise SystemExit(runtime_main())
