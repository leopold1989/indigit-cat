#!/usr/bin/env python3
"""Task25 finite protected-runtime capability probe and rollback.

This module is deliberately a *capability probe*, not a claim that the full
Task20/Task25 runtime is source-ready.  It creates one uniquely owned ext4
image, mounts it only through a uniquely owned loop device, installs one
protected registry entry, starts one transient DynamicUser service with real
cgroup/FSIZE/NOFILE limits, reads the kernel/service observations back, and
cleans only its own objects after the unit has completed and is inactive.
If completion or inactivity is unverified, it preserves the objects. The
registry entry is synthetic and does not grant Task20 authority or bind a
production approval/package.

Run only as root inside the registered WSL guest.  The full Task25 acceptance
still needs the Task20 source-ready package, the production service observer,
case identity/capacity, original clocks/stop bounds and crash/flush proofs.
"""
from __future__ import annotations

import argparse
import errno
import hashlib
import json
import os
from pathlib import Path
from pathlib import PurePosixPath
import re
import shlex
import shutil
import stat
import subprocess
import sys
import uuid

SCHEMA = 'task25-runtime-probe-1'
DEFAULT_BASE = Path('/var/lib/vehicle-cfd/task25')
DEFAULT_REGISTRY = Path('/etc/vehicle-cfd/runtime-policy.json')
SERVICE_TIMEOUT_S = 30
TASK25_LIMITS = {
    'image_bytes': 67108864,
    'file_bytes': 8388608,
    'memory_bytes': 268435456,
    'cpu_rate_percent': 100,
    'tasks': 16,
    'nofile': 64,
    'cancel_grace_s': 5,
}


class Task25Error(RuntimeError):
    """A finite, explicit Task25 probe failure."""


def digest_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def digest_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as stream:
        while chunk := stream.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def all_writer_limits(file_bytes: int) -> dict:
    """Bytes allowed inside the mounted image, and the one byte that must fail."""
    if type(file_bytes) is not int or file_bytes <= 0:
        raise Task25Error('all-writer file limit must be a positive integer')
    return {'withinBytes': file_bytes, 'overBytes': file_bytes + 1}


_FILE_LIMIT_PROBE = """
import errno
import os
import resource
import signal
import sys

path, limit = sys.argv[1], int(sys.argv[2])
if resource.getrlimit(resource.RLIMIT_FSIZE) != (limit, limit):
    raise RuntimeError("actual soft/hard file-size limits differ")
signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
try:
    if os.fstat(fd).st_uid != os.geteuid():
        raise RuntimeError("probe file is not owned by the writing user")
    remaining = limit
    chunk = bytes(min(limit, 65536))
    while remaining:
        written = os.write(fd, chunk[:remaining])
        if written <= 0:
            raise RuntimeError("short file-limit probe write")
        remaining -= written
    os.fsync(fd)
    if os.fstat(fd).st_size != limit:
        raise RuntimeError("within-limit file size differs")
    try:
        os.write(fd, b"x")
    except OSError as exc:
        if exc.errno != errno.EFBIG:
            raise
    else:
        raise RuntimeError("one-byte over-limit write was not refused")
    if os.fstat(fd).st_size != limit:
        raise RuntimeError("refused write changed file size")
    print("all_writer=enforced")
    print("file_limit_bytes=" + str(limit))
    print("file_limit_errno=" + str(errno.EFBIG))
    print("file_owner_uid=" + str(os.fstat(fd).st_uid))
finally:
    os.close(fd)
"""


def all_writer_command(mount: str, file_bytes: int) -> str:
    """Observe exact file-size refusal, not arbitrary command failure."""
    all_writer_limits(file_bytes)
    probe = str(PurePosixPath(mount) / 'all-writer-probe.bin')
    return shlex.join([sys.executable, '-B', '-c', _FILE_LIMIT_PROBE, probe, str(file_bytes)])


def _systemd_word(value: str) -> str:
    """Quote one systemd directive word, including unit specifier escapes."""
    if '\0' in value:
        raise Task25Error('systemd argument contains NUL')
    return json.dumps(value, ensure_ascii=False).replace('%', '%%')


def run(argv: list[str], *, timeout: float = 30.0, check: bool = True) -> subprocess.CompletedProcess[str]:
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Task25Error(f'command failed to start/timeout: {argv[0]}: {exc}') from exc
    if check and proc.returncode != 0:
        raise Task25Error(
            f'command failed: {argv!r}: exit={proc.returncode}; '
            f'stderr={proc.stderr[-1024:]!r}'
        )
    return proc


def _require_root() -> None:
    if (sys.platform != 'linux' or os.geteuid() != 0
            or not _is_registered_linux_guest()):
        raise Task25Error('Task25 runtime probe requires root inside the registered Ubuntu-24.04 WSL guest')


def _is_registered_linux_guest() -> bool:
    try:
        kernel = Path('/proc/sys/kernel/osrelease').read_text(encoding='ascii').lower()
        release = Path('/etc/os-release').read_text(encoding='ascii')
    except OSError:
        return False
    fields = {}
    for line in release.splitlines():
        key, separator, value = line.partition('=')
        if separator:
            fields[key] = value.strip().strip('"')
    return ('microsoft-standard-wsl' in kernel
            and fields.get('ID') == 'ubuntu'
            and fields.get('VERSION_ID') == '24.04')


def _fsync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write_all(fd: int, data: bytes) -> None:
    remaining = memoryview(data)
    while remaining:
        written = os.write(fd, remaining)
        if written <= 0:
            raise Task25Error('short write while updating protected registry')
        remaining = remaining[written:]


class ProtectedRegistry:
    """One exact registry file with byte-preserving rollback.

    The prior bytes/mode are captured before installation.  Rollback refuses to
    overwrite bytes that no longer equal the entry this probe installed.
    """

    def __init__(self, path: Path = DEFAULT_REGISTRY) -> None:
        self.path = Path(path)
        self._prior: bytes | None = None
        self._prior_mode: int | None = None
        self._installed_sha: str | None = None
        self._installed_identity: tuple[int, int, int] | None = None
        self._created_parents: list[Path] = []
        self.installed = False

    def _stat_regular(self, path: Path) -> os.stat_result:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode):
            raise Task25Error(f'protected registry is not a regular non-symlink file: {path}')
        if info.st_uid != 0 or info.st_gid != 0:
            raise Task25Error(f'protected registry is not root-owned: {path}')
        if info.st_nlink != 1:
            raise Task25Error(f'protected registry must have nlink=1: {path}')
        if info.st_mode & 0o022:
            raise Task25Error(f'protected registry must not be group/world writable: {path}')
        return info

    def _read_regular(self, path: Path) -> tuple[os.stat_result, bytes]:
        before = self._stat_regular(path)
        flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
        fd = os.open(path, flags)
        try:
            opened = os.fstat(fd)
            if ((before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino)
                    or not stat.S_ISREG(opened.st_mode) or opened.st_uid != 0
                    or opened.st_gid != 0 or opened.st_nlink != 1
                    or opened.st_mode & 0o022):
                raise Task25Error('protected registry changed while opening')
            identity = lambda info: (info.st_dev, info.st_ino, info.st_size,
                                     info.st_mtime_ns, info.st_ctime_ns)
            raw = bytearray()
            while len(raw) <= 1048576:
                chunk = os.read(fd, min(65536, 1048577 - len(raw)))
                if not chunk:
                    break
                raw.extend(chunk)
            after = os.fstat(fd)
            if identity(opened) != identity(after) or len(raw) != after.st_size or len(raw) > 1048576:
                raise Task25Error('protected registry changed during same-handle read')
            return after, bytes(raw)
        finally:
            os.close(fd)

    def _validate_parent(self) -> list[Path]:
        missing: list[Path] = []
        current = self.path.parent
        while not current.exists():
            missing.append(current)
            parent = current.parent
            if parent == current:
                raise Task25Error(f'protected registry parent has no existing ancestor: {self.path}')
            current = parent
        directory = self.path.parent
        existing = []
        while directory != directory.parent:
            if directory.exists():
                existing.append(directory)
            directory = directory.parent
        for directory in reversed(existing):
            info = directory.lstat()
            if (not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode)
                    or info.st_uid != 0 or info.st_mode & 0o022):
                raise Task25Error(f'protected registry ancestor is not a protected root directory: {directory}')
        return missing

    @staticmethod
    def _registry_entries(raw: bytes | None) -> list[dict]:
        if raw is None:
            return []

        def unique_object(pairs):
            document = {}
            for key, value in pairs:
                if key in document:
                    raise ValueError(f'duplicate registry key: {key}')
                document[key] = value
            return document

        try:
            document = json.loads(raw, object_pairs_hook=unique_object)
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            raise Task25Error(f'protected registry is not valid JSON: {exc}') from exc
        if not isinstance(document, dict) or set(document) != {'entries'}:
            raise Task25Error('protected registry must contain exactly the entries array')
        entries = document['entries']
        if not isinstance(entries, list):
            raise Task25Error('protected registry entries must be an array')
        ids = set()
        for entry in entries:
            if not isinstance(entry, dict) or not isinstance(entry.get('configId'), str) or not entry['configId']:
                raise Task25Error('protected registry entry has no configuration identity')
            if entry['configId'] in ids:
                raise Task25Error('protected registry configuration identities are not unique')
            ids.add(entry['configId'])
        return entries

    def install(self, record: dict) -> dict:
        missing_parents = self._validate_parent()
        self._created_parents = missing_parents
        self.path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
        self._validate_parent()
        if self.path.exists() or self.path.is_symlink():
            info, self._prior = self._read_regular(self.path)
            self._prior_mode = info.st_mode & 0o777
        entries = self._registry_entries(self._prior)
        config_id = record.get('configId')
        if not isinstance(config_id, str) or not config_id or any(
                entry['configId'] == config_id for entry in entries):
            raise Task25Error('probe registry entry identity is missing or already present')
        expected = {'configId', 'jobId', 'runId', 'generation', 'bindingSha256',
                    'approvalSha256', 'evidence', 'authorityKind'}
        if (not isinstance(record, dict) or set(record) != expected
                or any(not isinstance(record.get(key), str) or not record[key]
                       for key in ('configId', 'jobId', 'runId'))
                or type(record.get('generation')) is not int or record['generation'] < 0
                or any(not isinstance(record.get(key), str)
                       or not re.fullmatch(r'[0-9a-f]{64}', record[key])
                       for key in ('bindingSha256', 'approvalSha256'))
                or record.get('authorityKind') != 'synthetic-capability-probe'
                or not isinstance(record.get('evidence'), list)):
            raise Task25Error('probe registry entry does not match the protected entry schema')
        entries.append(record)
        raw = (json.dumps({'entries': entries}, sort_keys=True, separators=(',', ':')) + '\n').encode('utf-8')
        # Create a fresh regular file, fsync it, then atomically replace the one
        # owned entry.  No shared file rewriting or inherited symlink path.
        temp = self.path.parent / ('.' + self.path.name + '.' + uuid.uuid4().hex + '.tmp')
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
        fd = os.open(temp, flags, 0o600)
        try:
            _write_all(fd, raw)
        finally:
            os.close(fd)
        os.chmod(temp, 0o600)
        with temp.open('r+b') as stream:
            os.fsync(stream.fileno())
        temp_info = temp.lstat()
        temp_identity = (temp_info.st_dev, temp_info.st_ino, temp_info.st_mode & 0o777)
        self._installed_sha = digest_bytes(raw)
        self._installed_identity = temp_identity
        self.installed = True
        try:
            os.replace(temp, self.path)
            _fsync_dir(self.path.parent)
        finally:
            try:
                temp.unlink()
            except FileNotFoundError:
                pass
        info, installed_raw = self._read_regular(self.path)
        if installed_raw != raw:
            raise Task25Error('protected registry readback differs from installed bytes')
        self._installed_identity = (info.st_dev, info.st_ino, info.st_mode & 0o777)
        return {
            'path': str(self.path),
            'bytes': len(raw),
            'sha256': digest_bytes(raw),
            'mode': oct(info.st_mode & 0o777),
            'nlink': info.st_nlink,
            'uid': info.st_uid,
            'gid': info.st_gid,
            'priorPresent': self._prior is not None,
            'priorSha256': digest_bytes(self._prior) if self._prior is not None else None,
        }

    def rollback(self) -> dict:
        if not self.installed:
            return {'registryPresent': self.path.exists(), 'rolledBack': False}
        try:
            info, current = self._read_regular(self.path)
        except OSError as exc:
            raise Task25Error(f'protected registry unavailable before rollback: {exc}') from exc
        identity = (info.st_dev, info.st_ino, info.st_mode & 0o777)
        if identity != self._installed_identity or digest_bytes(current) != self._installed_sha:
            raise Task25Error('protected registry changed after probe installation; refusing blind rollback')
        if self._prior is None:
            self.path.unlink()
            self.installed = False
            _fsync_dir(self.path.parent)
            if self.path.exists():
                raise Task25Error('owned registry entry still exists after rollback')
            return {'registryPresent': False, 'rolledBack': True, 'priorPresent': False}
        temp = self.path.parent / ('.' + self.path.name + '.' + uuid.uuid4().hex + '.restore')
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
        fd = os.open(temp, flags, self._prior_mode or 0o600)
        try:
            _write_all(fd, self._prior)
        finally:
            os.close(fd)
        os.chmod(temp, self._prior_mode or 0o600)
        with temp.open('r+b') as stream:
            os.fsync(stream.fileno())
        os.replace(temp, self.path)
        self.installed = False
        _fsync_dir(self.path.parent)
        restored_info, restored = self._read_regular(self.path)
        if restored != self._prior or restored_info.st_mode & 0o777 != self._prior_mode:
            raise Task25Error('protected registry prior bytes were not restored exactly')
        return {'registryPresent': True, 'rolledBack': True, 'priorPresent': True,
                'priorSha256': digest_bytes(self._prior), 'restoredSha256': digest_bytes(restored)}

class RuntimeProbe:
    """Create, observe and remove one finite owned runtime capability set."""

    def __init__(self, *, base: Path = DEFAULT_BASE, registry: Path = DEFAULT_REGISTRY,
                 limits: dict | None = None) -> None:
        _require_root()
        self.run_id = uuid.uuid4().hex
        self.base = Path(base) / self.run_id
        self.registry = ProtectedRegistry(Path(registry))
        self.limits = dict(TASK25_LIMITS if limits is None else limits)
        for key, value in self.limits.items():
            if type(value) is not int or value <= 0:
                raise Task25Error(f'limit must be a positive integer: {key}')
        if self.limits['cancel_grace_s'] >= SERVICE_TIMEOUT_S:
            raise Task25Error('service stop grace must fit within the finite service timeout')
        self.image = self.base / 'owned.ext4'
        self.mountpoint = self.base / 'mnt'
        self._created_base_parents: list[Path] = []
        self.loop: str | None = None
        self.unit: str | None = None
        self._unit_completed = False
        self.result: dict | None = None

    def _mkimage(self) -> dict:
        current = self.base.parent
        while not current.exists():
            self._created_base_parents.append(current)
            parent = current.parent
            if parent == current:
                raise Task25Error(f'owned base has no existing ancestor: {self.base}')
            current = parent
        self.base.mkdir(mode=0o700, parents=True, exist_ok=False)
        self.base.chmod(0o700)
        self.image.touch(mode=0o600, exist_ok=False)
        os.truncate(self.image, self.limits['image_bytes'])
        with self.image.open('r+b') as stream:
            os.fsync(stream.fileno())
        run(['mke2fs', '-q', '-t', 'ext4', '-F', str(self.image)], timeout=60)
        return {'image': str(self.image), 'imageBytes': self.image.stat().st_size,
                'imageSha256': digest_file(self.image)}

    def _mount(self) -> dict:
        self.mountpoint.mkdir(mode=0o700, exist_ok=False)
        loop = run(['losetup', '--find', '--show', str(self.image)]).stdout.strip()
        if not re.fullmatch(r'/dev/loop[0-9]+', loop):
            raise Task25Error(f'unexpected loop device: {loop!r}')
        self.loop = loop
        run(['mount', '-t', 'ext4', '-o', 'nodev,nosuid,noexec', loop, str(self.mountpoint)], timeout=30)
        if not os.path.ismount(self.mountpoint):
            raise Task25Error('owned mountpoint did not become a mount')
        if self._mount_source() != loop:
            raise Task25Error('owned mountpoint does not match the recorded loop device')
        self.mountpoint.chmod(0o700)
        probe_file = self.mountpoint / 'probe.txt'
        fd = os.open(probe_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        try:
            content = b'task25-owned-runtime-probe\n'
            if os.write(fd, content) != len(content):
                raise Task25Error('short owned ext4 probe write')
            os.fsync(fd)
        finally:
            os.close(fd)
        if probe_file.read_bytes() != b'task25-owned-runtime-probe\n':
            raise Task25Error('owned ext4 write/readback differs')
        st = os.statvfs(self.mountpoint)
        return {'loopDevice': loop, 'mountPoint': str(self.mountpoint),
                'mountId': Path('/proc/self/mountinfo').read_text().find(str(self.mountpoint)) >= 0,
                'filesystemBlockBytes': st.f_frsize,
                'filesystemBytes': st.f_blocks * st.f_frsize}

    def _grant_service_traversal(self) -> tuple[int, int]:
        info = self.base.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
                or stat.S_IMODE(info.st_mode) != 0o700):
            raise Task25Error('owned base is not a private directory owned by the probe')
        self.base.chmod(0o711)
        return info.st_dev, info.st_ino

    def _revoke_service_traversal(self, identity: tuple[int, int]) -> None:
        info = self.base.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
                or (info.st_dev, info.st_ino) != identity):
            raise Task25Error('owned base changed before service traversal could be revoked')
        self.base.chmod(0o700)

    def _verify_service_file(self, uid: int) -> int:
        path = self.mountpoint / 'all-writer-probe.bin'
        try:
            info = path.lstat()
        except OSError as exc:
            raise Task25Error(f'file-limit probe output unavailable: {exc}') from exc
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != uid
                or info.st_size != self.limits['file_bytes'] or info.st_nlink != 1):
            raise Task25Error('file-limit probe output identity or size differs')
        return info.st_size

    def _require_unused_unit(self, unit: str) -> None:
        properties = ('LoadState', 'ActiveState', 'InvocationID', 'ControlGroup')
        result = run(['systemctl', 'show', unit, *(f'--property={name}' for name in properties)],
                     check=False, timeout=10)
        values: dict[str, str] = {}
        for line in result.stdout.splitlines():
            name, separator, value = line.partition('=')
            if not separator or name not in properties or name in values:
                raise Task25Error('unit preflight returned malformed or duplicate properties')
            values[name] = value
        if (result.returncode not in (0, 4)
                or values != {'LoadState': 'not-found', 'ActiveState': 'inactive',
                              'InvocationID': '', 'ControlGroup': ''}):
            raise Task25Error('probe unit is not verifiably unused')

    def _service(self) -> dict:
        unit = f'vehicle-cfd-task25-{self.run_id[:12]}.service'
        user = unit.removesuffix('.service')
        for database in ('passwd', 'group'):
            lookup = run(['getent', database, user], check=False, timeout=10)
            if lookup.returncode != 2:
                raise Task25Error(f'fresh DynamicUser {database} lookup failed or already exists: '
                                  f'exit={lookup.returncode}')
        self._require_unused_unit(unit)
        fsize_blocks = self.limits['file_bytes'] // 512
        command = (
            'set -eu; '
            + all_writer_command(self.mountpoint, self.limits['file_bytes']) + '; '
            'id; '
            'echo "ulimit_f=$(ulimit -f)"; '
            'echo "nofile=$(ulimit -n)"; '
            'cg=$(awk -F: \'{print $3}\' /proc/self/cgroup); '
            'echo "cgroup=$cg"; '
            'echo "memory_max=$(cat /sys/fs/cgroup$cg/memory.max)"; '
            'echo "cpu_max=$(cat /sys/fs/cgroup$cg/cpu.max)"; '
            'echo "pids_max=$(cat /sys/fs/cgroup$cg/pids.max)"; '
            'echo probe-ok'
        )
        argv = [
            'systemd-run', f'--unit={unit}', '--wait', '--pipe',
            '--property=DynamicUser=yes',
            f'--property=User={user}',
            '--property=ExecStartPre=+:/usr/bin/chown --no-dereference -- '
            f'{_systemd_word(user)} {_systemd_word(str(self.mountpoint))}',
            f'--property=MemoryMax={self.limits["memory_bytes"]}',
            '--property=MemorySwapMax=0',
            f'--property=CPUQuota={self.limits["cpu_rate_percent"]}%',
            f'--property=TasksMax={self.limits["tasks"]}',
            f'--property=LimitFSIZE={self.limits["file_bytes"]}:{self.limits["file_bytes"]}',
            f'--property=LimitNOFILE={self.limits["nofile"]}:{self.limits["nofile"]}',
            f'--property=RuntimeMaxSec={SERVICE_TIMEOUT_S - self.limits["cancel_grace_s"]}s',
            f'--property=TimeoutStopSec={self.limits["cancel_grace_s"]}s',
            '--property=NoNewPrivileges=yes',
            '--property=PrivateTmp=yes',
            '--property=ProtectSystem=strict',
            f'--property=ReadWritePaths={_systemd_word(str(self.mountpoint))}',
            '/bin/sh', '-c', command,
        ]
        identity = self._grant_service_traversal()
        try:
            self._unit_completed = False
            self.unit = unit
            proc = run(argv, timeout=SERVICE_TIMEOUT_S, check=False)
            self._unit_completed = proc.returncode == 0
        finally:
            self._revoke_service_traversal(identity)
        output = proc.stdout + proc.stderr
        if proc.returncode != 0 or 'probe-ok' not in output:
            raise Task25Error(f'transient DynamicUser probe failed: exit={proc.returncode}; output={output[-2048:]!r}')

        def field(name: str) -> str:
            match = re.search(rf'^{re.escape(name)}=(.+)$', output, re.MULTILINE)
            if match is None:
                raise Task25Error(f'DynamicUser probe did not report {name}: {output[-1024:]!r}')
            return match.group(1).strip()

        uid_match = re.search(r'uid=(\d+)\(([^)]+)\)', output)
        if uid_match is None:
            raise Task25Error('DynamicUser probe did not report an actual uid')
        uid, observed_user = int(uid_match.group(1)), uid_match.group(2)
        if not 61184 <= uid <= 65519 or observed_user != user:
            raise Task25Error('DynamicUser probe did not run as the expected fresh dynamic identity')
        all_writer = field('all_writer')
        if all_writer != 'enforced':
            raise Task25Error(f'all-writer limit was not enforced: {all_writer}')
        if (field('file_limit_bytes') != str(self.limits['file_bytes'])
                or field('file_limit_errno') != str(errno.EFBIG)
                or field('file_owner_uid') != str(uid)):
            raise Task25Error('file-size refusal observation differs from the expected limit/EFBIG')
        ulimit_f, nofile = field('ulimit_f'), field('nofile')
        memory_max, cpu_max, pids_max = field('memory_max'), field('cpu_max'), field('pids_max')
        fsize_blocks = self.limits['file_bytes'] // 512
        if ulimit_f != str(fsize_blocks):
            raise Task25Error(f'actual LimitFSIZE differs: ulimit_f={ulimit_f}, expected={fsize_blocks}')
        if nofile != str(self.limits['nofile']):
            raise Task25Error(f'actual LimitNOFILE differs: {nofile}')
        if memory_max != str(self.limits['memory_bytes']):
            raise Task25Error(f'actual MemoryMax differs: {memory_max}')
        cpu_parts = cpu_max.split()
        if cpu_parts != [str(self.limits['cpu_rate_percent'] * 1000), '100000']:
            raise Task25Error(f'actual CPU quota differs: {cpu_max}')
        if pids_max != str(self.limits['tasks']):
            raise Task25Error(f'actual TasksMax differs: {pids_max}')
        observed_file_bytes = self._verify_service_file(uid)
        return {'unit': self.unit, 'exitCode': proc.returncode, 'output': output,
                'uid': uid, 'user': observed_user, 'ulimitF': ulimit_f, 'noFile': nofile,
                'allWriter': all_writer,
                'fileLimitProof': {'limitBytes': self.limits['file_bytes'],
                                   'refusedErrno': errno.EFBIG,
                                   'fileOwnerUid': uid,
                                   'postExitBytes': observed_file_bytes,
                                   'scope': 'One file under the unit file-size limit; not all-writer storage accounting'},
                'cgroup': field('cgroup'), 'cgroupLimits': {
                    'memory.max': memory_max, 'cpu.max': cpu_max, 'pids.max': pids_max},
                'expected': {'MemoryMax': str(self.limits['memory_bytes']),
                             'TasksMax': str(self.limits['tasks']),
                             'DynamicUser': 'yes',
                             'LimitFSIZE': str(fsize_blocks),
                             'LimitNOFILE': str(self.limits['nofile'])},
                }

    def _remove_empty_parents(self, *, registry_only: bool = False) -> list[str]:
        candidates = [*getattr(self.registry, '_created_parents', [])]
        if not registry_only:
            candidates = [*self._created_base_parents, *candidates]
        errors = []
        for parent in candidates:
            try:
                if parent.exists() and parent.is_dir() and not any(parent.iterdir()):
                    parent.rmdir()
            except OSError as exc:
                errors.append(f'empty owned parent removal failed: {parent}: {exc}')
        return errors

    def _mount_source(self) -> str | None:
        expected = str(self.mountpoint.resolve())
        matches = []
        for line in Path('/proc/self/mountinfo').read_text(encoding='ascii').splitlines():
            fields = line.split()
            try:
                separator = fields.index('-')
            except ValueError:
                continue
            if len(fields) <= separator + 2 or len(fields) < 6:
                continue
            mountpoint = re.sub(r'\\([0-7]{3})', lambda m: chr(int(m.group(1), 8)), fields[4])
            if mountpoint == expected:
                source = re.sub(r'\\([0-7]{3})', lambda m: chr(int(m.group(1), 8)), fields[separator + 2])
                matches.append(source)
        if len(matches) > 1:
            raise Task25Error('owned mountpoint has multiple active mount records')
        return matches[0] if matches else None

    def _loop_backing_is_owned(self, loop: str) -> bool:
        return self._loop_devices_for_image() == [loop]

    def _loop_devices_for_image(self) -> list[str]:
        proc = run(['losetup', '-j', str(self.image)], check=False, timeout=10)
        if proc.returncode != 0:
            raise Task25Error(f'cannot verify loop backing image: {proc.stderr.strip()}')
        return [line.partition(':')[0].strip()
                for line in proc.stdout.splitlines() if ':' in line]

    def _cleanup(self, *, preserve_evidence: bool = False) -> dict:
        errors: list[str] = []
        unit_inactive = True
        if self.unit:
            # A failed or timed-out client does not rule out a pending systemd start.
            if not self._unit_completed:
                unit_inactive = False
                errors.append(f'unit start completion not verified; preserving resources: {self.unit}')
            try:
                status = run(['systemctl', 'is-active', self.unit], check=False, timeout=10)
                active = status.stdout.strip()
                if active != 'inactive' or status.returncode not in (3, 4):
                    unit_inactive = False
                    errors.append(f'unit inactivity not verified; refusing unowned stop/reset: {self.unit}: '
                                  f'state={active!r}, status={status.returncode}')
            except Task25Error as exc:
                unit_inactive = False
                errors.append(f'unit inactivity verification failed: {self.unit}: {exc}')
        mounted = False
        if self.mountpoint and os.path.ismount(self.mountpoint):
            mounted = True
            if not unit_inactive:
                errors.append('owned mount preserved because unit inactivity is unverified')
            else:
                try:
                    source = self._mount_source()
                except (OSError, Task25Error) as exc:
                    source = None
                    errors.append(f'mount ownership check failed: {exc}')
                if source == self.loop:
                    try:
                        proc = run(['umount', str(self.mountpoint)], check=False, timeout=30)
                        if proc.returncode != 0:
                            errors.append(f'unmount failed: {proc.stderr.strip()}')
                    except Task25Error as exc:
                        errors.append(f'unmount failed: {exc}')
                    mounted = os.path.ismount(self.mountpoint)
                    if mounted:
                        errors.append('owned mount remains after unmount')
                elif source is not None:
                    errors.append(f'mountpoint is mounted from an unowned source: {source}')
                elif not any(error.startswith('mount ownership check failed:') for error in errors):
                    errors.append('mounted path has no verifiable mount source')
        loop_for_cleanup = self.loop
        loop_detached = loop_for_cleanup is None
        if loop_for_cleanup and not mounted and unit_inactive and self.image.exists():
            try:
                if self._loop_backing_is_owned(loop_for_cleanup):
                    proc = run(['losetup', '-d', loop_for_cleanup], check=False, timeout=30)
                    if proc.returncode != 0:
                        errors.append(f'loop detach failed: {loop_for_cleanup}: {proc.stderr.strip()}')
                    else:
                        loop_devices = self._loop_devices_for_image()
                        loop_detached = not loop_devices
                        if loop_devices:
                            errors.append(f'loop backing remains after detach: {loop_devices}')
                else:
                    errors.append(f'loop device is not uniquely backed by the owned image: {loop_for_cleanup}')
            except (OSError, Task25Error) as exc:
                errors.append(f'loop ownership check failed: {exc}')
        elif loop_for_cleanup and mounted:
            errors.append('loop remains attached because its mount is still active')
        elif loop_for_cleanup and not unit_inactive:
            errors.append('loop remains attached because unit inactivity is unverified')
        if self.mountpoint and self.mountpoint.exists() and not mounted and unit_inactive:
            try:
                self.mountpoint.rmdir()
            except OSError as exc:
                errors.append(f'mountpoint removal failed: {exc}')
        if (self.base.exists() and not preserve_evidence and not errors
                and unit_inactive and not mounted and loop_detached):
            try:
                shutil.rmtree(self.base)
            except OSError as exc:
                errors.append(f'owned base removal failed: {exc}')
        if self.mountpoint and os.path.ismount(self.mountpoint):
            errors.append('mount remains after cleanup')
        if not self.base.exists():
            errors.extend(self._remove_empty_parents())
        return {'clean': not errors, 'errors': errors, 'unit': self.unit,
                'loopDevice': loop_for_cleanup, 'base': str(self.base),
                'evidencePreserved': self.base.exists()}

    def run(self) -> dict:
        source_binding = {
            'runtimeSha256': digest_file(Path(__file__)),
            'scope': 'executing runtime source file only; not a clean-tree or full dependency binding',
        }
        created: dict = {}
        service: dict = {}
        registry_info: dict | None = None
        cleanup: dict | None = None
        try:
            created = self._mkimage()
            mount = self._mount()
            record = {
                'configId': f'task25-probe-{self.run_id}',
                'jobId': f'task25-probe-{uuid.uuid4().hex}',
                'runId': self.run_id,
                'generation': 0,
                'bindingSha256': digest_bytes(uuid.uuid4().bytes),
                'approvalSha256': digest_bytes(uuid.uuid4().bytes),
                'evidence': [],
                'authorityKind': 'synthetic-capability-probe',
            }
            registry_info = self.registry.install(record)
            service = self._service()
            self.result = {
                'schema': SCHEMA,
                'sourceBinding': source_binding,
                'runId': self.run_id,
                'image': created,
                'mount': mount,
                'registry': registry_info,
                'service': service,
                'limits': dict(self.limits),
                'registryAuthority': {
                    'kind': 'synthetic-capability-probe',
                    'task20Authority': False,
                    'productionPackageBound': False,
                    'productionApprovalBound': False,
                },
                'sourceReady': False,
                'runtimeReady': False,
                'fullTask25': False,
                'note': 'finite capability probe; Task20 source-ready/package and full Task25 acceptance remain open',
            }
            registry_rollback = self.registry.rollback()
            cleanup = self._cleanup()
            self.result['cleanup'] = cleanup
            self.result['registryRollback'] = registry_rollback
            self.result['status'] = 'PASS' if cleanup['clean'] and registry_rollback.get('rolledBack') else 'FAIL'
            if self.result['status'] != 'PASS':
                raise Task25Error('cleanup or registry rollback incomplete: ' + json.dumps(self.result, sort_keys=True))
            return self.result
        except BaseException:
            if cleanup is None:
                cleanup = self._cleanup(preserve_evidence=True)
            if self.registry.installed:
                try:
                    self.result = self.result or {'schema': SCHEMA, 'runId': self.run_id}
                    self.result['registryRollback'] = self.registry.rollback()
                except (Task25Error, OSError) as exc:
                    self.result = self.result or {'schema': SCHEMA, 'runId': self.run_id}
                    self.result['registryRollback'] = {'rolledBack': False, 'error': str(exc)}
                parent_errors = self._remove_empty_parents(
                    registry_only=self.base.exists())
                cleanup['errors'].extend(parent_errors)
                cleanup['clean'] = cleanup['clean'] and not parent_errors
            if self.result is None:
                self.result = {'schema': SCHEMA, 'runId': self.run_id}
            self.result['sourceBinding'] = source_binding
            self.result.setdefault('cleanup', cleanup)
            self.result['status'] = 'FAIL'
            raise
        finally:
            # Ensure the registry is not left installed even if an exception
            # happened before the normal rollback path.
            if self.registry.installed:
                try:
                    self.registry.rollback()
                except Task25Error:
                    if self.result is not None:
                        self.result['registryRollback'] = {
                            'rolledBack': False, 'error': 'final rollback attempt failed; see prior error'}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Task25 finite protected-runtime capability probe')
    sub = parser.add_subparsers(dest='command', required=True)
    probe = sub.add_parser('probe')
    probe.add_argument('--output', type=Path, required=True)
    probe.add_argument('--base', type=Path, default=DEFAULT_BASE)
    probe.add_argument('--registry', type=Path, default=DEFAULT_REGISTRY)
    args = parser.parse_args(argv)
    if args.command != 'probe':
        parser.error('unknown command')
    runtime = RuntimeProbe(base=args.base, registry=args.registry)
    try:
        result = runtime.run()
        code = 0
    except Task25Error as exc:
        result = runtime.result or {'schema': SCHEMA, 'runId': runtime.run_id,
                                    'status': 'FAIL', 'error': str(exc)}
        result.setdefault('error', str(exc))
        code = 1
    args.output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    raw = (json.dumps(result, indent=2, sort_keys=True) + '\n').encode('utf-8')
    args.output.write_bytes(raw)
    os.chmod(args.output, 0o600)
    print(json.dumps({'status': result.get('status'), 'output': str(args.output),
                      'sha256': digest_bytes(raw)}, sort_keys=True))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
