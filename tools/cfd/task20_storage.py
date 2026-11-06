"""Readback of the manager's fresh, single-root DynamicUser mapping."""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import stat

from tools.cfd.contracts import ContractError, Record
from tools.cfd.task20_configuration import Configuration
from tools.cfd.task20_protocol import Deadline, FdChannel, ReadyGate


@dataclass(frozen=True, slots=True)
class NativeSession:
    configuration: Configuration
    deadline: Deadline
    uid: int
    gid: int
    handover: Record
    gate: ReadyGate
    log_grant: Record
    invocation_id: str
    control: FdChannel


@dataclass(frozen=True, slots=True)
class MappedStorage:
    session: NativeSession
    root: Path = Path('/job')

    @property
    def per_file_limit_bytes(self) -> int:
        return self.session.configuration.file_bytes

    def verify(self, *, require_process_limit: bool = True) -> Record:
        import resource
        config, handover = self.session.configuration, self.session.handover
        info = self.root.lstat()
        if (os.getuid() != self.session.uid or os.getgid() != self.session.gid or info.st_uid != self.session.uid
                or (info.st_mode & 0o777) != 0o700 or not stat.S_ISDIR(info.st_mode)
                or (info.st_dev, info.st_ino) != (handover['device'], handover['inode'])):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'DynamicUser mapping differs from original single-root FD handover')
        limits = resource.getrlimit(resource.RLIMIT_FSIZE)
        if require_process_limit and limits != (config.file_bytes, config.file_bytes):
            raise ContractError('RuntimeBlocked', '', 'Every native writer must inherit exact soft/hard FSIZE')
        status = dict(line.split(':', 1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
        if status['CapEff'].strip() != '0000000000000000' or status['NoNewPrivs'].strip() != '1' or status['Seccomp'].strip() != '2':
            raise ContractError('RuntimeBlocked', '', 'Native capability/no-new-privileges/syscall filter readback failed')
        usage = os.statvfs(self.root)
        if (usage.f_files != config.inodes or usage.f_frsize != config.block_bytes
                or usage.f_blocks * usage.f_frsize > config.image_bytes):
            raise ContractError('RuntimeBlocked', '', 'Actual N/block/capacity differs from fixed finite image')
        for path in (self.root, *self.root.rglob('*')):
            item = path.lstat()
            if stat.S_ISDIR(item.st_mode):
                if item.st_size > config.directory_bytes or item.st_size % config.block_bytes:
                    raise ContractError('RuntimeBlocked', '', 'Directory size/alignment violates finite inode theorem')
            elif not stat.S_ISREG(item.st_mode) or item.st_nlink != 1 or item.st_size > config.file_bytes:
                raise ContractError('UnsafePath', '', 'Special, alias or oversized native inode')
        return {'backend': 'persistent_loop_ext4_inode_fsize_dirlimit_v1', 'root': str(self.root),
                'rootFileId': f'{info.st_dev}:{info.st_ino}', 'uid': self.session.uid, 'inodeCapacity': usage.f_files,
                'logicalBound_bytes': config.logical_bound, 'hardLimitVerified': True,
                'logicalBoundVerified': require_process_limit, 'processFileLimitVerified': limits == (config.file_bytes, config.file_bytes),
                'scope': 'registered manager mapping/filter plus actual inherited process/FS readbacks; not host physical quota'}
