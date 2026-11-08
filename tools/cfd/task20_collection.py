"""Read-only finite maintenance originals copied through the original writer."""
from __future__ import annotations
import hashlib
from itertools import chain
import os
from pathlib import Path
import stat
from typing import Callable
from tools.cfd.contracts import ContractError, Record, encoded, locked_open
from tools.cfd.task20_accounting import SharedLogs, Writer
from tools.cfd.task20_protocol import Deadline


def collect_native(request: Record, facts: Record, native: Record, bounds: Record,
                   writer: Writer, deadline: Deadline, *,
                   pulse: Callable[[], None] | None = None,
                   stop_deadline: Callable[[], Deadline | None] | None = None) -> list[Record]:
    """Retain image/raw and charge each export chunk; never echo it as log."""
    from tools.cfd.linux_job import inspect_native_cleanup
    from tools.cfd.task20_initialization import _check_control, run_pinned_helper
    _check_control(deadline, pulse)
    logs = SharedLogs(writer, bounds['budget']['log_bytes'], deadline=deadline)
    cleanup = inspect_native_cleanup(request, {'nonce': request['nonce']}, native['nativeOwner'],
        query=lambda args: run_pinned_helper(request, args, logs, deadline,
                                             pulse=pulse, stop_deadline=stop_deadline),
        deadline=deadline, pulse=pulse)
    _check_control(deadline, pulse)
    if not cleanup['controlledEmpty']:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Cannot collect while original native writers are unresolved')
    image = Path('/var/lib/vehicle-cfd-owned') / request['runId'] / 'payload.img'
    payload = image.parent / 'payload.fs'
    if ((image.lstat().st_dev, image.lstat().st_ino, image.lstat().st_size) !=
            (facts['backingDevice'], facts['backingInode'], bounds['P_request'])):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Image identity changed before collection')
    selected = [(image, 'collected/payload.img', bounds['P_request'])]
    count = 0
    for path in chain((payload,), payload.rglob('*')):
        _check_control(deadline, pulse)
        node = path.lstat()
        count += 1
        if count > facts['geometry']['inodes'] or path.is_symlink() or getattr(node, 'st_file_attributes', 0) & 0x400:
            raise ContractError('UnsafePath', '', 'Native collection inventory is aliased or exceeds actual inode bound')
        if stat.S_ISDIR(node.st_mode):
            if node.st_size > bounds['d'] or node.st_size % bounds['b_request']:
                raise ContractError('RuntimeBlocked', '', 'Native directory differs from original bound')
        elif stat.S_ISREG(node.st_mode) and path == payload / 'file-limit.raw' and node.st_nlink == 1:
            if node.st_size != native['probe']['payloadBytes'] or node.st_size > bounds['f']:
                raise ContractError('IdentityMismatch', '', 'Native probe raw length changed')
            selected.append((path, 'collected/native/file-limit.raw', bounds['f']))
        else:
            raise ContractError('UnsafePath', '', 'Unknown native maintenance output/type cannot be collected')
    if len(selected) != 2:
        raise ContractError('IdentityMismatch', '', 'Native maintenance raw is missing')
    if any(target in writer.paths or (writer.root / target).exists() for _, target, _ in selected):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Existing/partial collection requires explicit reconciliation')
    copied = []
    for source, target, maximum in selected:
        _check_control(deadline, pulse)
        count, hasher = 0, hashlib.sha256()
        with locked_open(source) as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_size > maximum:
                raise ContractError('UnsafePath', '', 'Collection source is aliased, special or over bound')
            while chunk := stream.read(32768):
                _check_control(deadline, pulse)
                writer.write(target, chunk, append=count > 0, deadline=deadline)
                _check_control(deadline, pulse)
                count += len(chunk)
                hasher.update(chunk)
            after = os.fstat(stream.fileno())
            if ((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) !=
                    (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns) or count != before.st_size):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Collection source changed; retain all partial charges')
        actual = writer.inspect_original(target, check=lambda: _check_control(deadline, pulse), deadline=deadline)
        if (actual.bytes, actual.sha256) != (count, hasher.hexdigest()):
            raise ContractError('HashMismatch', '', 'Export copy differs from its original')
        copied.append({'source': str(source), 'path': target, 'bytes': count, 'sha256': hasher.hexdigest()})
    writer.write('control/maintenance-native-originals.json', encoded({'originals': copied, 'sourceRetained': True,
                 'fullFlushChain': False, 'runtimeReady': False}), deadline=deadline)
    _check_control(deadline, pulse)
    return copied
