"""Finite root manager handoff. No format, mount, install or root solver entry."""
from __future__ import annotations

from contextlib import ExitStack
import os
from pathlib import Path
import stat
import subprocess
import sys
import time
import uuid
from typing import Callable

from tools.cfd.contracts import ContractError, Record, closed
from tools.cfd.task20_configuration import Configuration, DENIED, StorageLayout
from tools.cfd.task20_protocol import Deadline, FdChannel, Owner, ReadyGate
from tools.cfd.task20_storage import NativeSession


def unit_identity(config: StorageLayout, deadline: Deadline, *, query: Callable[[list[str]], bytes] | None = None) -> Record:
    from tools.cfd.linux_job import process_identity
    unit = 'cfdjob' + uuid.UUID(config.run_id).hex + '.service'
    fields = ('MainPID', 'InvocationID', 'ControlGroup', 'DynamicUser', 'User', 'SystemCallFilter',
              'NoNewPrivileges', 'CapabilityBoundingSet', 'AmbientCapabilities', 'LimitFSIZE', 'LimitFSIZESoft')
    argv = ['/usr/bin/systemctl', 'show', unit, *('--property=' + k for k in fields)]
    if query is None:
        result = subprocess.run(argv, capture_output=True, timeout=deadline.remaining(time.monotonic()), check=True)
        raw = result.stdout
    else:
        raw = query(argv)
    values = dict(line.split('=', 1) for line in raw.decode('utf-8').splitlines() if '=' in line)
    pid = int(values['MainPID'])
    identity = process_identity(pid)
    proc_status = dict(line.split(':', 1) for line in (Path('/proc') / str(pid) / 'status').read_text().splitlines() if ':' in line)
    uid = [int(n) for n in proc_status['Uid'].split()]
    gid = [int(n) for n in proc_status['Gid'].split()]
    expected = '/sys/fs/cgroup/cfdr2' + uuid.UUID(config.run_id).hex + '.slice/' + unit
    if (values['DynamicUser'] != 'yes' or len(set(uid)) != 1 or len(set(gid)) != 1
            or uid[0] in (0, 1000) or gid[0] != uid[0] or identity.uid != uid[0]
            or identity.cgroup_path != expected + '/supervisor'
            or '/sys/fs/cgroup' + values['ControlGroup'] != expected
            or values['NoNewPrivileges'] != 'yes' or values['CapabilityBoundingSet'] or values['AmbientCapabilities']
            or int(values['LimitFSIZE']) != config.file_bytes or int(values['LimitFSIZESoft']) != config.file_bytes
            or not set(DENIED) <= set(values['SystemCallFilter'].replace('~', '').split())):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Actual manager/kernel unit identity, dynamic credentials or frozen limits/filter differ')
    # Dynamic allocations must not collide with static passwd/group records.
    for file, number in (('/etc/passwd', uid[0]), ('/etc/group', gid[0])):
        if any(int(row.split(':')[2]) == number for row in Path(file).read_text().splitlines() if row and not row.startswith('#')):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Dynamic identity collides with static account')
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
    return NativeSession(config, deadline, me.uid, os.getgid(), root, gate, frame['logGrant'], invocation)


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


