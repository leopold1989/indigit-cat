"""Finite native stage streams; each retained segment keeps its original identity."""
from __future__ import annotations

from contextlib import ExitStack
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import stat
from typing import BinaryIO, Callable

from tools.cfd.contracts import ContractError, locked_open


@dataclass(frozen=True, slots=True)
class NativeLogSegment:
    path: Path
    device: int
    inode: int
    size: int
    sha256: str


def _segment_path(base: Path, index: int) -> Path:
    return base if index == 0 else base.with_name(base.name + '.' + str(index).zfill(8))


class NativeSpool:
    """Write one stream in order without replacing, renaming or unlinking segments."""

    def __init__(self, base: Path, file_bytes: int, identities: set[tuple[int, int]],
                 open_check: Callable[[], None]):
        if type(file_bytes) is not int or file_bytes <= 0:
            raise ContractError('RuntimeBlocked', '', 'A positive native per-file limit is required')
        self.base, self.file_bytes, self.identities = base, file_bytes, identities
        self.open_check = open_check
        self.segments: list[NativeLogSegment] = []
        self.stream: BinaryIO | None = None
        self.path: Path | None = None
        self.device = self.inode = self.size = 0
        self.hasher = hashlib.sha256()

    def __enter__(self) -> NativeSpool:
        self._open(self.open_check)
        return self

    def __exit__(self, *_args: object) -> None:
        if self.stream is not None:
            self.stream.close()
            self.stream = None

    def _open(self, check: Callable[[], None]) -> None:
        check()
        path = _segment_path(self.base, len(self.segments))
        with ExitStack() as handles:
            stream = handles.enter_context(path.open('xb', buffering=0))
            check()
            info = os.fstat(stream.fileno())
            check()
            named = path.lstat()
            check()
            identity = (info.st_dev, info.st_ino)
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size != 0
                    or (named.st_dev, named.st_ino) != identity or identity in self.identities):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log segment identity differs')
            handles.pop_all()
        self.identities.add(identity)
        self.stream, self.path = stream, path
        self.device, self.inode, self.size = info.st_dev, info.st_ino, 0
        self.hasher = hashlib.sha256()

    def _verify(self, check: Callable[[], None]) -> None:
        assert self.stream is not None and self.path is not None
        check()
        info = os.fstat(self.stream.fileno())
        check()
        named = self.path.lstat()
        check()
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or (info.st_dev, info.st_ino, info.st_size) != (self.device, self.inode, self.size)
                or (named.st_dev, named.st_ino) != (self.device, self.inode)):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log segment changed during capture')

    def sync(self, check: Callable[[], None]) -> None:
        assert self.stream is not None
        check()
        self._verify(check)
        os.fsync(self.stream.fileno())
        check()
        self._verify(check)

    def _seal(self, check: Callable[[], None]) -> None:
        assert self.stream is not None and self.path is not None
        self.sync(check)
        segment = NativeLogSegment(self.path, self.device, self.inode, self.size, self.hasher.hexdigest())
        self.stream.close()
        self.stream = None
        check()
        self.segments.append(segment)

    def write(self, raw: bytes, check: Callable[[], None]) -> None:
        if type(raw) is not bytes or not raw or self.stream is None:
            raise ContractError('InvalidType', '', 'An open native spool and nonempty bytes are required')
        offset = 0
        while offset < len(raw):
            check()
            if self.size == self.file_bytes:
                self._seal(check)
                check()
                self._open(check)
            self._verify(check)
            chunk = raw[offset:offset + min(self.file_bytes - self.size, len(raw) - offset)]
            assert self.stream is not None
            if self.stream.write(chunk) != len(chunk):
                raise OSError('Short native log write')
            self.hasher.update(chunk)
            self.size += len(chunk)
            check()
            self._verify(check)
            offset += len(chunk)

    def finish(self, check: Callable[[], None]) -> tuple[NativeLogSegment, ...]:
        if self.stream is None:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log spool is not open')
        self._seal(check)
        return tuple(self.segments)


def read_native_spool(segments: tuple[NativeLogSegment, ...], file_bytes: int,
                      check: Callable[[], None]) -> bytes:
    """Reassemble only the original, unchanged segments for the selected parser."""
    check()
    if not segments or type(file_bytes) is not int or file_bytes <= 0:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log segment inventory is missing')
    base = segments[0].path
    chunks: list[bytes] = []
    seen: set[tuple[int, int]] = set()
    for index, segment in enumerate(segments):
        check()
        identity = (segment.device, segment.inode)
        if (segment.path != _segment_path(base, index) or identity in seen
                or not 0 <= segment.size <= file_bytes
                or index < len(segments) - 1 and segment.size != file_bytes):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log segment order or length differs')
        seen.add(identity)
        with locked_open(segment.path) as stream:
            check()
            before = os.fstat(stream.fileno())
            check()
            if (before.st_dev, before.st_ino, before.st_size) != (segment.device, segment.inode, segment.size):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log segment identity changed before parsing')
            raw = stream.read(segment.size + 1)
            check()
            named = segment.path.lstat()
            check()
            if ((named.st_dev, named.st_ino) != identity or len(raw) != segment.size
                    or hashlib.sha256(raw).hexdigest() != segment.sha256):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log segment bytes changed before parsing')
            chunks.append(raw)
        check()
    result = b''.join(chunks)
    check()
    return result
