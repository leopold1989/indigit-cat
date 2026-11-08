"""Finite root manager handoff. No format, mount, install or root solver entry."""
from __future__ import annotations

from contextlib import ExitStack
import os
from pathlib import Path
import stat
import sys
import time
import uuid
from typing import Callable

from tools.cfd.contracts import ContractError, Record, closed, digest, encoded, strict_json
from tools.cfd.task20_configuration import Configuration, DENIED, StorageLayout
from tools.cfd.task20_helper_protocol import (UNIT_IDENTITY_FIELDS, parse_unit_properties, spool_directory_bytes,
                                               spool_segment_count, spool_segment_name)
from tools.cfd.task20_protocol import Deadline, DeadlineGuard, FdChannel, Owner, ReadyGate
from tools.cfd.task20_storage import NativeSession


def _unsigned_value(raw: str, label: str, maximum: int = 0xffffffffffffffff) -> int:
    if not raw.isascii() or not raw.isdecimal() or len(raw) > 20:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Invalid unit identity number: ' + label)
    value = int(raw)
    if value > maximum:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unit identity number out of range: ' + label)
    return value


def _credentials(raw: str) -> tuple[list[int], list[int]]:
    values: dict[str, list[int]] = {}
    for line in raw.splitlines():
        name, separator, text = line.partition(':')
        if name not in ('Uid', 'Gid'):
            continue
        parts = text.split()
        if not separator or name in values or len(parts) != 4:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Process credentials are malformed or ambiguous')
        values[name] = [_unsigned_value(part, name, 0xffffffff) for part in parts]
    if values.keys() != {'Uid', 'Gid'}:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Process credentials are incomplete')
    return values['Uid'], values['Gid']


def unit_identity(config: StorageLayout, deadline: DeadlineGuard, *, query: Callable[[list[str]], bytes] | None = None) -> Record:
    if query is None:
        raise ContractError('RuntimeBlocked', '', 'Unit inspection requires the original accounted systemctl client')
    from tools.cfd.linux_job import process_identity
    unit = 'cfdjob' + uuid.UUID(config.run_id).hex + '.service'
    argv = ['/usr/bin/systemctl', 'show', unit, *('--property=' + k for k in UNIT_IDENTITY_FIELDS)]
    deadline.remaining(time.monotonic())
    raw = query(argv)
    deadline.remaining(time.monotonic())
    values = parse_unit_properties(raw, UNIT_IDENTITY_FIELDS)
    numbers = {name: _unsigned_value(values[name], name)
               for name in ('MainPID', 'LimitFSIZE', 'LimitFSIZESoft', 'LimitNPROC', 'LimitNPROCSoft')}
    pid = numbers['MainPID']
    syscall_filter = values['SystemCallFilter']
    if (not pid or not values['InvocationID'] or not syscall_filter.startswith('~')
            or not set(DENIED) <= set(syscall_filter[1:].split())):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unit PID, invocation or deny-list is missing')
    deadline.remaining(time.monotonic())
    identity = process_identity(pid)
    deadline.remaining(time.monotonic())
    uid, gid = _credentials((Path('/proc') / str(pid) / 'status').read_text())
    deadline.remaining(time.monotonic())
    expected = '/sys/fs/cgroup/cfdr2' + uuid.UUID(config.run_id).hex + '.slice/' + unit
    if (values['DynamicUser'] != 'yes' or len(set(uid)) != 1 or len(set(gid)) != 1
            or uid[0] in (0, 1000) or gid[0] != uid[0] or identity.uid != uid[0]
            or identity.cgroup_path != expected + '/supervisor'
            or '/sys/fs/cgroup' + values['ControlGroup'] != expected
            or values['NoNewPrivileges'] != 'yes' or values['CapabilityBoundingSet'] or values['AmbientCapabilities']
            or numbers['LimitFSIZE'] != config.file_bytes or numbers['LimitFSIZESoft'] != config.file_bytes
            or numbers['LimitNPROC'] != 3 or numbers['LimitNPROCSoft'] != 3):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Actual manager/kernel unit identity, dynamic credentials or frozen limits/filter differ')
    # Dynamic allocations must not collide with static passwd/group records.
    for file, number in (('/etc/passwd', uid[0]), ('/etc/group', gid[0])):
        deadline.remaining(time.monotonic())
        rows = Path(file).read_text().splitlines()
        try:
            collisions = any(int(row.split(':')[2]) == number for row in rows if row and not row.startswith('#'))
        except (IndexError, ValueError) as exc:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Static account inventory is malformed') from exc
        if collisions:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Dynamic identity collides with static account')
    deadline.remaining(time.monotonic())
    if process_identity(pid) != identity:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Manager PID birth changed during unit identity readback')
    deadline.remaining(time.monotonic())
    return {'pid': pid, 'uid': uid[0], 'gid': gid[0], 'startTicks': identity.start_ticks,
            'bootId': identity.boot_id, 'pgid': identity.pgid, 'sessionId': identity.session_id, 'unitInvocationId': values['InvocationID'], 'DynamicUser': values['DynamicUser'],
            'cgroupPath': identity.cgroup_path, 'cgroupInode': identity.cgroup_inode, 'unitName': unit,
            'unitReadback': values}


def handover_root(config: StorageLayout, observed: Record, deadline: Deadline, *, query: Callable[[list[str]], bytes] | None = None) -> Record:
    """Only this fresh FS root inode is chowned; parent/image/old data stay private."""
    if sys.platform!='linux' or os.getuid() != 0:
        raise ContractError('RuntimeBlocked', '', 'Only the registered root manager can transfer the fresh root FD')
    from tools.cfd.linux_job import process_identity
    registration=observed['storageRegistration']
    if registration['root']!=config.parent+'/payload.fs' or registration['backingFile']!=config.parent+'/payload.img':
        raise ContractError('UnsafePath','','Manager cannot adopt an old or foreign persistent root')
    for path in (Path(config.parent),*Path(config.parent).parents):
        node=path.lstat()
        if not stat.S_ISDIR(node.st_mode) or node.st_uid!=0 or node.st_mode&0o022:
            raise ContractError('RuntimeBlocked','','Persistent root ancestor can be replaced or aliased')
    with ExitStack() as descriptors:
        parent = os.open(config.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        descriptors.callback(os.close, parent)
        info = os.fstat(parent)
        if info.st_uid != 0 or info.st_mode & 0o777 != 0o700:
            raise ContractError('RuntimeBlocked', '', 'Persistent external parent is not root-private0700')
        image = os.open('payload.img', os.O_RDONLY | os.O_NOFOLLOW, dir_fd=parent)
        descriptors.callback(os.close, image)
        backing = os.fstat(image)
        root = os.open('payload.fs', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
        descriptors.callback(os.close, root)
        before = os.fstat(root)
        usage = os.fstatvfs(root)
        if (not stat.S_ISREG(backing.st_mode) or backing.st_uid != 0 or backing.st_nlink != 1
                or backing.st_mode & 0o777 != 0o600 or backing.st_size != config.image_bytes
                or before.st_uid != 0 or before.st_ino!=registration['rootInode'] or backing.st_ino!=registration['backingInode']
                or usage.f_files != config.inodes or usage.f_frsize != config.block_bytes
                or usage.f_blocks * usage.f_frsize > config.image_bytes
                or any(name != 'lost+found' for name in os.listdir(root))):
            raise ContractError('RuntimeBlocked', '', 'Fresh root/image/actual inode geometry precondition failed')
        mounts=[]
        for line in Path('/proc/self/mountinfo').read_text().splitlines():
            left,right=line.split(' - ',1);fields,fs=left.split(),right.split()
            if int(fields[0])==registration['mountId']:mounts.append((fields,fs))
        if len(mounts)!=1:raise ContractError('OwnershipOrRecoveryUnknown','','Registered mount identity missing')
        fields,fs=mounts[0]
        if (fields[4]!=registration['root'] or fields[3]!='/' or fs[0]!='ext4' or fs[1]!=registration['device']
                or not {'nodev','nosuid'}<=set(fields[5].split(','))
                or 'max_dir_size_kb='+str(config.directory_bytes//1024) not in fs[2].split(',')):
            raise ContractError('RuntimeBlocked','','Actual loop/ext4 mount flags or directory bound differ')
        device=Path('/sys/dev/block')/fields[2]
        if ((device/'loop/backing_file').read_text().strip()!=registration['backingFile']
                or int((device/'size').read_text())*512!=config.image_bytes
                or int((device/'loop/offset').read_text())!=0
                or int((device/'loop/sizelimit').read_text())!=config.image_bytes):
            raise ContractError('OwnershipOrRecoveryUnknown','','Loop/backing identity or finite size changed')
        payload=Path(registration['root'])
        for path in (payload,*payload.rglob('*')):
            entry=path.lstat()
            if (not stat.S_ISDIR(entry.st_mode) or entry.st_size>config.directory_bytes or entry.st_size%config.block_bytes
                    or path!=payload and any(path.iterdir())):
                raise ContractError('RuntimeBlocked','','Initial root/lost+found is nonempty, special or not directory-aligned')
        birth = process_identity(observed['pid'])
        if (birth.start_ticks, birth.boot_id, birth.uid, birth.cgroup_inode) != (observed['startTicks'], observed['bootId'], observed['uid'], observed['cgroupInode']):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original MainPID birth changed before handover')
        pidfd = os.pidfd_open(birth.pid)
        descriptors.callback(os.close, pidfd)
        deadline.remaining(time.monotonic())
        if unit_identity(config, deadline, query=query) != {k:v for k,v in observed.items() if k!='storageRegistration'}:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unit invocation changed before FD transfer')
        os.fchown(root, observed['uid'], observed['gid'])
        os.fchmod(root, 0o700)
        os.fsync(root)
        after = os.fstat(root)
        if (after.st_dev, after.st_ino, after.st_uid, after.st_gid, after.st_mode & 0o777) != (before.st_dev, before.st_ino, observed['uid'], observed['gid'], 0o700):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Single-root handover readback differs')
        if unit_identity(config, deadline, query=query) != {k:v for k,v in observed.items() if k!='storageRegistration'}:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unit identity changed during handover')
        return {'device': after.st_dev, 'inode': after.st_ino, 'beforeOwner': before.st_uid,
                'afterOwner': after.st_uid, 'afterGid': after.st_gid, 'afterMode': after.st_mode & 0o777,
                'backingDevice': backing.st_dev, 'backingInode': backing.st_ino, 'backingBytes': backing.st_size}


def native_ready(value: Record, binding: Record, config: Configuration) -> NativeSession:
    """Native first operation: HELLO, then wait. No /job write before ready."""
    from tools.cfd.linux_job import process_identity
    me = process_identity(os.getpid())
    if me.uid in (0, 1000):
        raise ContractError('RuntimeBlocked', '', 'Fresh non-root DynamicUser required')
    owner = Owner(value['jobId'], value['runId'], value['generation'], binding['nonce'])
    # Initial wait is bounded by the already-running systemd unit. The granted
    # absolute clock is read next; it never derives a new solver/block duration.
    bootstrap = FdChannel(0, 1, Deadline(time.monotonic() + binding['lease_s'], 0))
    invocation = os.environ.get('INVOCATION_ID', '')
    if not invocation:raise ContractError('OwnershipOrRecoveryUnknown','','Native manager invocation environment is missing')
    bootstrap.send({'event': 'HELLO', **owner.frame(), 'unitInvocationId': invocation,
                    'pid': me.pid, 'startTicks': me.start_ticks, 'uid': os.getuid(), 'gid': os.getgid()})
    frame = bootstrap.receive()
    closed(frame, 'action jobId runId generation nonce guestDeadline_s root logGrant')
    owner.require(frame)
    deadline = Deadline(frame['guestDeadline_s'], binding['stopSealReserve_s'])
    deadline.remaining(time.monotonic() + deadline.reserve)
    root = frame['root']
    if (frame['action'] != 'ownership_ready' or root['afterOwner'] != me.uid or root['afterGid'] != os.getgid()
            or root['afterMode'] != 0o700 or root['beforeOwner'] != 0):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Ready ownership/identity proof differs')
    gate = ReadyGate(owner, deadline)
    gate.hello = True
    gate.ready = True
    bootstrap.deadline = deadline
    return NativeSession(config, deadline, me.uid, os.getgid(), root, gate, frame['logGrant'], invocation, bootstrap)


def _external_owned_bytes(parent: Path, deadline: DeadlineGuard) -> int:
    """Measure owned external entries without following aliases or entering payload.fs."""
    def fail(error: OSError) -> None:
        raise error

    deadline.remaining(time.monotonic())
    node = parent.lstat()
    if not stat.S_ISDIR(node.st_mode):
        raise ContractError('UnsafePath', '', 'External owned parent is not a directory')
    total = node.st_size
    for current, directories, files in os.walk(parent, followlinks=False, onerror=fail):
        deadline.remaining(time.monotonic())
        if Path(current) == parent:
            directories[:] = [name for name in directories if name != 'payload.fs']
        for name in [*directories, *files]:
            deadline.remaining(time.monotonic())
            path = Path(current) / name
            if path == parent / 'payload.img':
                continue
            node = path.lstat()
            if (not stat.S_ISREG(node.st_mode) and not stat.S_ISDIR(node.st_mode)
                    or stat.S_ISREG(node.st_mode) and node.st_nlink != 1):
                raise ContractError('UnsafePath', '', 'External owned inventory contains alias/special inode')
            total += node.st_size
    deadline.remaining(time.monotonic())
    return total


def append_manager_stderr(config: Configuration, raw: bytes, deadline: DeadlineGuard, *,
                          previous: Record | None) -> Record:
    """Append one precharged chunk to the ordered root-private stderr spool."""
    return _append_manager_spool(config, 'manager.stderr', raw, deadline, previous=previous)


def append_manager_helper(config: Configuration, stream: str, raw: bytes, deadline: DeadlineGuard, *,
                          previous: Record | None) -> Record:
    """Keep acknowledged helper originals in finite, distinct root-private spools."""
    names = {'events': 'manager-helper.events', 'stdout': 'manager-helper.stdout',
             'stderr': 'manager-helper.stderr'}
    if type(stream) is not str or stream not in names:
        raise ContractError('InvalidType', '', 'A declared manager helper stream is required')
    return _append_manager_spool(config, names[stream], raw, deadline, previous=previous)


def append_inspector_helper(config: Configuration, stream: str, raw: bytes, deadline: DeadlineGuard, *,
                            previous: Record | None) -> Record:
    """Keep inspector originals separate from every manager spool."""
    names = {'events': 'inspector-helper.events', 'stdout': 'inspector-helper.stdout',
             'stderr': 'inspector-helper.stderr'}
    if type(stream) is not str or stream not in names:
        raise ContractError('InvalidType', '', 'A declared inspector helper stream is required')
    return _append_manager_spool(config, names[stream], raw, deadline, previous=previous)


def _append_manager_spool(config: Configuration, name: str, raw: bytes, deadline: DeadlineGuard, *,
                          previous: Record | None) -> Record:
    if type(raw) is not bytes or not 0 < len(raw) <= 32768:
        raise ContractError('InvalidType', '', 'One finite manager spool chunk is required')
    file_limit = config.file_bytes
    max_segments = spool_segment_count(file_limit, config.manager_log_bytes)
    if config.directory_bytes < spool_directory_bytes(file_limit, config.manager_log_bytes, config.block_bytes):
        raise ContractError('StorageFailure', '', 'External directory cannot bound the finite manager spool inventory')
    identities: list[list[int]] = []
    current = None
    total = 0
    if previous is not None:
        closed(previous, 'device inode bytes segment total segments identities')
        if (any(type(previous[key]) is not int for key in ('device', 'inode', 'bytes', 'segment', 'total'))
                or previous['device'] < 0 or previous['inode'] <= 0
                or not 0 < previous['bytes'] <= file_limit
                or not 0 <= previous['segment'] < max_segments
                or previous['total'] != previous['segment'] * file_limit + previous['bytes']
                or type(previous['identities']) is not list
                or len(previous['identities']) != previous['segment'] + 1
                or any(type(pair) is not list or len(pair) != 2 or any(type(value) is not int for value in pair)
                       or pair[0] < 0 or pair[1] <= 0 for pair in previous['identities'])
                or len({tuple(pair) for pair in previous['identities']}) != len(previous['identities'])
                or previous['identities'][-1] != [previous['device'], previous['inode']]):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original manager spool cursor differs')
        identities = [list(pair) for pair in previous['identities']]
        current = {key: previous[key] for key in ('device', 'inode', 'bytes', 'segment')}
        total = previous['total']
    if total + len(raw) > config.manager_log_bytes:
        raise ContractError('LogBudgetExceeded', '', 'Manager spool exceeds the original manager grant')
    if os.getuid() != 0:
        raise ContractError('RuntimeBlocked', '', 'Actual root manager required')
    parent = Path(config.parent)
    node = parent.lstat()
    if node.st_uid != 0 or node.st_mode & 0o777 != 0o700 or node.st_size > config.directory_bytes:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original root-private external parent changed')
    if _external_owned_bytes(parent, deadline) + len(raw) > config.external_bytes:
        raise ContractError('StorageFailure', '', 'External inventory plus manager spool exceeds C_linux')
    parts = []
    with ExitStack() as handles:
        directory = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        handles.callback(os.close, directory)
        deadline.remaining(time.monotonic())

        def verify(fd: int, expected: Record | None) -> os.stat_result:
            before = os.fstat(fd)
            if (not stat.S_ISREG(before.st_mode) or before.st_uid != 0 or before.st_nlink != 1
                    or before.st_mode & 0o777 != 0o600
                    or (expected is None and before.st_size != 0)
                    or (expected is not None and (before.st_dev, before.st_ino, before.st_size)
                        != (expected['device'], expected['inode'], expected['bytes']))):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original manager spool changed')
            return before

        if current is not None and current['bytes'] == file_limit:
            deadline.remaining(time.monotonic())
            old_fd = os.open(spool_segment_name(name, current['segment']),
                             os.O_RDONLY | os.O_NOFOLLOW, dir_fd=directory)
            try:
                verify(old_fd, current)
            finally:
                os.close(old_fd)
            deadline.remaining(time.monotonic())

        offset = 0
        while offset < len(raw):
            create = current is None or current['bytes'] == file_limit
            index = 0 if current is None else current['segment'] + int(create)
            if index >= max_segments:
                raise ContractError('LogBudgetExceeded', '', 'Finite manager spool segment inventory exhausted')
            before_bytes = 0 if create else current['bytes']
            chunk = raw[offset:offset + min(file_limit - before_bytes, len(raw) - offset)]
            deadline.remaining(time.monotonic())
            flags = os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW
            if create:
                flags |= os.O_CREAT | os.O_EXCL
            with ExitStack() as segment:
                fd = os.open(spool_segment_name(name, index), flags, 0o600, dir_fd=directory)
                segment.callback(os.close, fd)
                before = verify(fd, None if create else current)
                if create and [before.st_dev, before.st_ino] in identities:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original manager spool inode was reused')
                if (parent.lstat().st_size > config.directory_bytes
                        or _external_owned_bytes(parent, deadline) + len(chunk) > config.external_bytes):
                    raise ContractError('StorageFailure', '', 'External inventory grew before manager spool write')
                pending = chunk
                while pending:
                    deadline.remaining(time.monotonic())
                    count = os.write(fd, pending)
                    if count <= 0:
                        raise OSError('Short manager spool write')
                    pending = pending[count:]
                deadline.remaining(time.monotonic())
                os.fsync(fd)
                deadline.remaining(time.monotonic())
                os.fsync(directory)
                deadline.remaining(time.monotonic())
                after = os.fstat(fd)
                if ((after.st_dev, after.st_ino, after.st_uid, after.st_nlink, after.st_mode & 0o777, after.st_size)
                        != (before.st_dev, before.st_ino, 0, 1, 0o600, before.st_size + len(chunk))):
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Manager spool changed during append')
                deadline.remaining(time.monotonic())
                current = {'device': after.st_dev, 'inode': after.st_ino, 'bytes': after.st_size, 'segment': index}
            deadline.remaining(time.monotonic())
            if create:
                identities.append([current['device'], current['inode']])
            parts.append({'segmentIndex': index, 'device': current['device'], 'inode': current['inode'],
                          'spoolBytes': current['bytes']})
            offset += len(chunk)
        if (_external_owned_bytes(parent, deadline) > config.external_bytes
                or parent.lstat().st_size > config.directory_bytes):
            raise ContractError('StorageFailure', '', 'External inventory grew during manager spool append')
        result = {**current, 'total': total + len(raw), 'segments': parts, 'identities': identities}
    deadline.remaining(time.monotonic())
    return result


def persist_seal_origin(config: Configuration, value: Record, binding: Record,
                        native_owner: Record, root_hash: str, deadline: Deadline, *,
                        precharged_origin: bytes,
                        query: Callable[[list[str]], bytes] | None = None) -> int:
    """Recheck the original admission and persist the bytes already precharged."""
    raw = precharged_origin
    if len(raw) > config.external_bytes:
        raise ContractError('StorageFailure', '', 'Original manager record exceeds finite external partition')
    earlier, earlier_at = _seal_origin_identity(raw)
    later, later_at = _seal_origin_identity(
        seal_origin_bytes(config, value, binding, native_owner, root_hash, deadline, query=query))
    if earlier != later or later_at < earlier_at:
        raise ContractError('OwnershipOrRecoveryUnknown', '',
                            'Original native identity or admission changed after seal precharge')
    parent = Path(config.parent)
    if os.getuid() != 0 or parent.lstat().st_uid != 0 or parent.lstat().st_mode & 0o777 != 0o700:
        raise ContractError('RuntimeBlocked', '', 'Only the original root-private manager may persist seal origin')
    # Account every external owned entry; never traverse the finite payload FS
    # or count the image again in C_linux (P is independently retained).
    if _external_owned_bytes(parent, deadline) + len(raw) > config.external_bytes:
        raise ContractError('StorageFailure', '', 'Actual original external inventory plus seal record exceeds C_linux')
    deadline.remaining(time.monotonic())
    with ExitStack() as descriptors:
        directory = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        descriptors.callback(os.close, directory)
        deadline.remaining(time.monotonic())
        fd = os.open('seal-origin.json', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=directory)
        descriptors.callback(os.close, fd)
        if _external_owned_bytes(parent, deadline) + len(raw) > config.external_bytes:
            raise ContractError('StorageFailure', '', 'External inventory grew before seal record write')
        pending = raw
        while pending:
            deadline.remaining(time.monotonic())
            count = os.write(fd, pending)
            if count <= 0:
                raise OSError('Short original-manager record write')
            pending = pending[count:]
        deadline.remaining(time.monotonic())
        os.fsync(fd)
        deadline.remaining(time.monotonic())
        os.fsync(directory)
        deadline.remaining(time.monotonic())
    deadline.remaining(time.monotonic())
    return len(raw)


def _seal_origin_identity(raw: bytes) -> tuple[bytes, float]:
    original = closed(strict_json(raw),
        'jobId runId generation nonce bootId timeNamespaceInode guestDeadline_s sourceManifestSha256 rootBindingSha256 nativeOwner fdAdmission')
    admission = closed(original['fdAdmission'],
        'stdio mountNamespaceInode unitReadback rootParent payloadDevice readAt_s')
    observed_at = admission['readAt_s']
    if type(observed_at) not in (int, float) or observed_at < 0:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Invalid seal admission observation time')
    stable = {**original, 'fdAdmission': {k: v for k, v in admission.items() if k != 'readAt_s'}}
    return encoded(stable), observed_at


def seal_origin_bytes(config: Configuration, value: Record, binding: Record,
                      native_owner: Record, root_hash: str, deadline: Deadline, *,
                      query: Callable[[list[str]], bytes] | None = None) -> bytes:
    from tools.cfd.task20_native_seal import clock_identity
    import re
    if not isinstance(root_hash, str) or re.fullmatch('[0-9a-f]{64}', root_hash) is None:
        raise ContractError('IdentityMismatch', '', 'Exact original root binding hash required')
    observed = unit_identity(config, deadline, query=query)
    for key in ('pid', 'startTicks', 'uid', 'bootId', 'cgroupPath', 'cgroupInode', 'unitInvocationId'):
        if observed[key] != native_owner[key]:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original native owner changed before seal binding')
    clock = clock_identity()
    pid_root = Path('/proc') / str(observed['pid'])
    descriptors = {}
    for path in (pid_root / 'fd').iterdir():
        try:
            descriptors[path.name] = os.readlink(path)
        except FileNotFoundError:
            continue
    if set(descriptors) != {'0', '1', '2'}:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native controller has undeclared inherited descriptors before ready')
    namespace = (pid_root / 'ns/mnt').stat().st_ino
    admission = {'stdio': descriptors, 'mountNamespaceInode': namespace,
        'unitReadback': observed['unitReadback'], 'rootParent': config.parent,
        'payloadDevice': Path(config.parent + '/payload.fs').stat().st_dev,
        'readAt_s': time.monotonic()}
    return encoded({'jobId': value['jobId'], 'runId': value['runId'], 'generation': value['generation'],
        'nonce': binding['nonce'], **clock, 'guestDeadline_s': deadline.end,
        'sourceManifestSha256': digest(encoded([{'path': p, 'sha256': h} for p, h in config.dependencies])),
        'rootBindingSha256': root_hash, 'nativeOwner': native_owner, 'fdAdmission': admission})


def persist_payload_exit(config: Configuration, body: Record, deadline: Deadline, *,
                         precharged_payload: bytes) -> int:
    """Root-only immutable native payload cutoff; never claims manager's own exit."""
    raw = precharged_payload
    if type(raw) is not bytes or encoded(body) != raw:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native payload differs from the precharged bytes')
    if os.getuid() != 0:
        raise ContractError('RuntimeBlocked', '', 'Actual root manager required')
    if len(raw) > config.external_bytes:
        raise ContractError('StorageFailure', '', 'Native payload exceeds finite external partition')
    parent = Path(config.parent)
    node = parent.lstat()
    if node.st_uid != 0 or node.st_mode & 0o777 != 0o700:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original root-private external parent changed')
    if _external_owned_bytes(parent, deadline) + len(raw) > config.external_bytes:
        raise ContractError('StorageFailure', '', 'Actual external inventory plus native payload exceeds C_linux')
    deadline.remaining(time.monotonic())
    with ExitStack() as handles:
        directory = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        handles.callback(os.close, directory)
        deadline.remaining(time.monotonic())
        fd = os.open('native-payload-exit.json', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=directory)
        handles.callback(os.close, fd)
        if _external_owned_bytes(parent, deadline) + len(raw) > config.external_bytes:
            raise ContractError('StorageFailure', '', 'External inventory grew before native payload write')
        pending = raw
        while pending:
            deadline.remaining(time.monotonic())
            count = os.write(fd, pending)
            if count <= 0:
                raise OSError('Short protected native payload original')
            pending = pending[count:]
        deadline.remaining(time.monotonic())
        os.fsync(fd)
        deadline.remaining(time.monotonic())
        os.fsync(directory)
        deadline.remaining(time.monotonic())
    deadline.remaining(time.monotonic())
    return len(raw)


def maintenance_probe(request: Record, deadline: Deadline) -> Record:
    """A fresh DynamicUser performs bounded file/type probes after private ready."""
    from tools.cfd.linux_job import process_identity
    from tools.cfd.task20_preparation import derive_request
    from tools.cfd.task20_protocol import FdChannel, Owner
    import errno
    import resource
    import signal
    bounds = derive_request(request)
    me = process_identity(os.getpid())
    if me.uid in (0, 1000) or os.getgid() != me.uid:
        raise ContractError('RuntimeBlocked', '', 'Maintenance probe requires fresh non-root dynamic credentials')
    owner = Owner(request['jobId'], request['runId'], request['generation'], request['nonce'])
    channel = FdChannel(0, 1, deadline)
    channel.send({'event': 'HELLO', **owner.frame(), 'unitInvocationId': os.environ.get('INVOCATION_ID', ''),
                  'pid': me.pid, 'startTicks': me.start_ticks, 'uid': me.uid, 'gid': os.getgid()})
    ready = channel.receive()
    closed(ready, 'action jobId runId generation nonce guestDeadline_s root logGrant')
    owner.require(ready)
    grant = closed(ready['logGrant'], 'manager_bytes native_bytes log_bytes')
    if (ready['guestDeadline_s'] != deadline.end or
            grant != {'manager_bytes': bounds['managerLog_bytes'], 'native_bytes': bounds['nativeLog_bytes'],
                      'log_bytes': bounds['budget']['log_bytes']}):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Probe ready cannot reset its original end or log partition')
    root = Path('/job')
    node = root.lstat()
    handover = ready.get('root', {})
    if (ready.get('action') != 'ownership_ready' or handover.get('beforeOwner') != 0
            or (node.st_dev, node.st_ino, node.st_uid, node.st_gid, node.st_mode & 0o777)
            != (handover.get('device'), handover.get('inode'), me.uid, os.getgid(), 0o700)
            or resource.getrlimit(resource.RLIMIT_FSIZE) != (bounds['f'], bounds['f'])):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Probe cannot write before actual single-root ready/FSIZE')
    status = dict(line.split(':', 1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
    if status['NoNewPrivs'].strip() != '1' or status['Seccomp'].strip() != '2' or int(status['CapEff'].strip(), 16) != 0:
        raise ContractError('RuntimeBlocked', '', 'Native probe lacks inherited sandbox restrictions')
    deadline.remaining(time.monotonic())
    signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    payload = root / 'file-limit.raw'
    with payload.open('xb') as stream:
        stream.write(b'p' * bounds['f'])
        stream.flush()
        os.fsync(stream.fileno())
    denied = []
    def overrun() -> None:
        with payload.open('ab', buffering=0) as stream:
            stream.write(b'x')
    actions = [('append-over-fsize', overrun), ('symlink', lambda: os.symlink(payload, root / 'forbidden-symlink')),
               ('hardlink', lambda: os.link(payload, root / 'forbidden-hardlink')),
               ('fifo', lambda: os.mkfifo(root / 'forbidden-fifo'))]
    for name, action in actions:
        deadline.remaining(time.monotonic())
        try:
            action()
        except OSError as exc:
            if exc.errno not in (errno.EPERM, errno.EACCES, errno.EFBIG):
                raise
            denied.append({'operation': name, 'errno': exc.errno})
        else:
            raise ContractError('RuntimeBlocked', '', 'Native maintenance escape/overrun succeeded: ' + name)
    result = {'event': 'maintenance_probe', **owner.frame(), 'denied': denied, 'payloadBytes': payload.stat().st_size,
              'runtimeReady': False, 'solverLaunches': 0, 'unproven': ['remaining growth APIs/FD routes', 'clock/stop bounds', 'full flush chain']}
    channel.send(result)
    return result
