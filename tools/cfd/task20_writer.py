"""Native exclusive claim handles for the original Windows bounded writer."""
from __future__ import annotations

import os
from pathlib import Path
from typing import BinaryIO, Callable


def exclusive_claim(path: Path) -> BinaryIO:
    """CREATE_NEW, no write/delete sharing, held until the entire claim ends."""
    if os.name != 'nt':
        return os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_NOFOLLOW, 0o600), 'w+b', buffering=0)
    import ctypes
    from ctypes import wintypes
    import msvcrt
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                    wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = kernel.CreateFileW(str(path), 0xC0000000, 0, None, 1, 0x00200000, None)
    if handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDWR | os.O_BINARY)
    except OSError:
        kernel.CloseHandle(handle)
        raise
    return os.fdopen(fd, 'w+b', buffering=0)


def retain_claim(writer, source: Path, stream: BinaryIO, *, check: Callable[[], float] | None = None) -> None:
    """Persist the charged same-inode claim before releasing its service name.

    A failed move leaves the release intent unresolved. No copy, replacement,
    refund or automatic reconcile is performed.
    """
    from tools.cfd.contracts import ContractError, encoded
    from tools.cfd.job import rename_no_replace
    relative = 'service-control/active.claim'
    target = writer.root / relative
    info = os.fstat(stream.fileno())
    intent = {'source': str(source), 'target': relative, 'device': info.st_dev, 'inode': info.st_ino,
              'bytes': writer.paths[relative][0], 'sha256': writer.paths[relative][1]}
    if check is not None:check()
    writer.write('control/claim-release-intent.json', encoded(intent))
    target.parent.mkdir(exist_ok=False)
    if check is not None:check()
    stream.close()
    if os.name == 'nt':
        rename_no_replace(source, target)
    else:
        import ctypes
        libc = ctypes.CDLL(None, use_errno=True)
        move = getattr(libc, 'renameat2', None)
        if move is None:
            raise ContractError('RuntimeBlocked', '', 'Owned claim no-replace primitive is unavailable')
        move.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
        move.restype = ctypes.c_int
        if move(-100, os.fsencode(source), -100, os.fsencode(target), 1) != 0:
            raise OSError(ctypes.get_errno(), 'Owned claim no-replace move failed')
    writer.service_handles.pop(relative)
    moved = target.lstat()
    if (moved.st_dev, moved.st_ino, moved.st_nlink) != (info.st_dev, info.st_ino, 1):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original claim identity changed during release')
    if check is not None:check()
    writer.inspect_original(relative, check=check)
    writer.write('control/claim-release.json', encoded(dict(intent, sameInodeRetained=True, fullFlushChain=False)))
