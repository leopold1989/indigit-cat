"""Native exclusive claim handles for the original Windows bounded writer."""
from __future__ import annotations

import os
from pathlib import Path
import time
from typing import BinaryIO, Callable

from tools.cfd.task20_protocol import DeadlineGuard


def audit_handle(handle: int, role: str):
    """Actual held file/pipe identity, granted rights and inheritance at S3."""
    import ctypes
    from ctypes import wintypes
    from tools.cfd.contracts import ContractError
    class Basic(ctypes.Structure):
        _fields_ = [('attributes', wintypes.ULONG), ('access', wintypes.ULONG),
                    ('handles', wintypes.ULONG), ('pointers', wintypes.ULONG), ('reserved', wintypes.ULONG * 10)]
    class FileId(ctypes.Structure):
        _fields_ = [('volume', ctypes.c_ulonglong), ('identifier', ctypes.c_ubyte * 16)]
    api, native = ctypes.WinDLL('kernel32', use_last_error=True), ctypes.WinDLL('ntdll')
    api.GetHandleInformation.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    api.GetFileType.argtypes = (wintypes.HANDLE,)
    api.GetFileInformationByHandleEx.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    native.NtQueryObject.argtypes = (wintypes.HANDLE, wintypes.ULONG, ctypes.c_void_p,
                                   wintypes.ULONG, ctypes.POINTER(wintypes.ULONG))
    flags, needed, basic, identity = wintypes.DWORD(), wintypes.ULONG(), Basic(), FileId()
    if (not api.GetHandleInformation(handle, ctypes.byref(flags))
            or native.NtQueryObject(handle, 0, ctypes.byref(basic), ctypes.sizeof(basic), ctypes.byref(needed)) != 0):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Actual retained-handle access/inheritance unavailable')
    if api.GetFileType(handle) == 3:
        # NPFS has no NTFS volume/file index. Record the actual original held
        # endpoint lifetime identity, not an invented ordinary-file identity.
        volume, file_id = 'NPFS-original-held-endpoint', str(os.getpid()) + ':' + str(int(handle))
    else:
        if not api.GetFileInformationByHandleEx(handle, 18, ctypes.byref(identity), ctypes.sizeof(identity)):
            raise ctypes.WinError(ctypes.get_last_error())
        volume, file_id = str(identity.volume), bytes(identity.identifier).hex()
    return {'role': role, 'volumeId': volume, 'fileId': file_id,
            'access': basic.access, 'inheritable': bool(flags.value & 1)}


class PinnedDirectory:
    """Read-only canonical directory identity pinned without delete sharing."""
    def __init__(self, path: Path):
        from tools.cfd.contracts import ContractError
        if os.name != 'nt' or not path.is_absolute():
            raise ContractError('RuntimeBlocked', '', 'Registered Windows root identity handle required')
        import ctypes
        from ctypes import wintypes
        self.path = path
        self.api = ctypes.WinDLL('kernel32', use_last_error=True)
        self.api.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
            wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
        self.api.CreateFileW.restype = wintypes.HANDLE
        self.api.CloseHandle.argtypes = (wintypes.HANDLE,)
        self.handle = self.api.CreateFileW(str(path), 0x00100080, 3, None, 3, 0x02200000, None)
        if self.handle == wintypes.HANDLE(-1).value:
            self.handle = None
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            self.original = self.identity()
        except BaseException:
            self.close()
            raise

    def identity(self):
        import ctypes
        from ctypes import wintypes
        from tools.cfd.contracts import ContractError
        class FileId(ctypes.Structure):
            _fields_ = [('volume', ctypes.c_ulonglong), ('identifier', ctypes.c_ubyte * 16)]
        class Attributes(ctypes.Structure):
            _fields_ = [('attributes', wintypes.DWORD), ('tag', wintypes.DWORD)]
        if self.handle is None:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original root directory handle was closed')
        self.api.GetFileInformationByHandleEx.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
        info, attrs = FileId(), Attributes()
        if (not self.api.GetFileInformationByHandleEx(self.handle, 18, ctypes.byref(info), ctypes.sizeof(info))
                or not self.api.GetFileInformationByHandleEx(self.handle, 9, ctypes.byref(attrs), ctypes.sizeof(attrs))):
            raise ctypes.WinError(ctypes.get_last_error())
        if not attrs.attributes & 0x10 or attrs.attributes & 0x400:
            raise ContractError('UnsafePath', '', 'Root directory is aliased/reparsed or replaced by a file')
        result = {'path': str(self.path), 'volumeId': str(info.volume), 'fileId': bytes(info.identifier).hex()}
        if hasattr(self, 'original') and result != self.original:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original root volume/file identity changed')
        return result

    def close(self) -> None:
        handle = getattr(self, 'handle', None)
        self.handle = None
        if handle is not None:
            if not self.api.CloseHandle(handle):
                import ctypes
                raise ctypes.WinError(ctypes.get_last_error())


def flush_owned_directory(path: Path) -> None:
    """Actual directory flush capability; no callback/ACK is substituted."""
    import ctypes
    from ctypes import wintypes
    from tools.cfd.contracts import ContractError
    if os.name != 'nt' or not path.is_absolute():
        raise ContractError('RuntimeBlocked', '', 'Registered Windows directory flush required')
    api = ctypes.WinDLL('kernel32', use_last_error=True)
    api.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
        wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    api.CreateFileW.restype = wintypes.HANDLE
    api.FlushFileBuffers.argtypes = (wintypes.HANDLE,)
    api.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = api.CreateFileW(str(path), 0xC0000000, 3, None, 3, 0x02200000, None)
    if handle == wintypes.HANDLE(-1).value:
        raise ContractError('StorageFailure', '', 'Owned directory flush handle unavailable')
    try:
        if not api.FlushFileBuffers(handle):
            raise ContractError('StorageFailure', '', 'Owned directory flush failed; durability unknown')
    finally:
        api.CloseHandle(handle)


def reconcile_claim(root: Path, parent_root: Path, expected: dict, history: dict, *,
                    check: Callable[[], float]) -> None:
    """Explicit already-proved parent release; retain exact old bytes/inode.

    The caller first checks the original live O, real C exit and complete native
    cleanup. This primitive alone grants no recovery/continue authority.
    """
    import ctypes
    from ctypes import wintypes
    import msvcrt
    from tools.cfd.contracts import ContractError, digest, strict_json
    from tools.cfd.task20_protocol import Owner
    if os.name != 'nt' or parent_root.parent != root:
        raise ContractError('RuntimeBlocked', '', 'Original fixed owned Windows claim reconciliation required')
    check()
    target = parent_root / 'service-control/active.claim'
    target.parent.mkdir(exist_ok=True)
    if target.exists():
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Old claim was already reconciled; no automatic repeat')
    # Verify actual flush support before freeing the original service name.
    flush_owned_directory(root)
    flush_owned_directory(target.parent)
    api = ctypes.WinDLL('kernel32', use_last_error=True)
    api.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
        wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    api.CreateFileW.restype = wintypes.HANDLE
    api.SetFileInformationByHandle.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    api.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = api.CreateFileW(str(root / 'active.claim'), 0xC0010000, 0, None, 3, 0x00200000, None)
    if handle == wintypes.HANDLE(-1).value:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Cannot exclusively hold the original retained claim')
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDWR | os.O_BINARY)
    except OSError:
        api.CloseHandle(handle)
        raise
    with os.fdopen(fd, 'r+b', buffering=0) as stream:
        info, raw = os.fstat(stream.fileno()), stream.read(65537)
        old = strict_json(raw)
        Owner(expected['jobId'], expected['runId'], expected['generation'], expected['nonce']).require(old)
        if (type(expected['pid']) is not int or type(old.get('pid')) is not int or old['pid'] != expected['pid']
                or info.st_nlink != 1
                or [info.st_dev, info.st_ino] != history['fileIds']['service-control/active.claim']
                or (len(raw), digest(raw)) != (history['paths']['service-control/active.claim']['bytes'],
                                               history['paths']['service-control/active.claim']['sha256'])):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original retained claim identity/charge differs')
        name = str(target)
        class Rename(ctypes.Structure):
            _fields_ = [('replace', wintypes.BOOLEAN), ('root', wintypes.HANDLE),
                        ('length', wintypes.DWORD), ('name', wintypes.WCHAR * (len(name) + 1))]
        rename = Rename(False, None, len(name.encode('utf-16-le')), name)
        check()
        if not api.SetFileInformationByHandle(handle, 3, ctypes.byref(rename), ctypes.sizeof(rename)):
            raise ContractError('StorageFailure', '', 'Original held-handle no-replace claim rename failed')
        def check_moved() -> None:
            try:
                check()
            except ContractError as error:
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                    'Original claim moved but its continuation deadline expired; preserve the moved claim') from error
        try:
            check_moved()
            after = os.fstat(stream.fileno())
            if (after.st_dev, after.st_ino, after.st_nlink) != (info.st_dev, info.st_ino, 1):
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Claim identity changed during explicit release')
            flush_owned_directory(root)
            flush_owned_directory(target.parent)
            check_moved()
        except (ContractError, OSError) as error:
            if isinstance(error, ContractError) and error.code == 'OwnershipOrRecoveryUnknown':
                raise
            raise ContractError('OwnershipOrRecoveryUnknown', '',
                'Original claim moved but post-move verification or flush failed; preserve the moved claim: '
                + str(error)) from error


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


def retain_claim(writer, source: Path, stream: BinaryIO, *, check: Callable[[], float] | None = None,
                 deadline: DeadlineGuard | None = None) -> None:
    """Persist the charged same-inode claim before releasing its service name.

    A failed move leaves the release intent unresolved. No copy, replacement,
    refund or automatic reconcile is performed.
    """
    from tools.cfd.contracts import ContractError, encoded
    from tools.cfd.job import ServiceFailure, rename_no_replace

    def control() -> None:
        if deadline is not None:
            deadline.remaining(time.monotonic())
        if check is not None:
            check()
        if deadline is not None:
            deadline.remaining(time.monotonic())

    control()
    relative = 'service-control/active.claim'
    target = writer.root / relative
    info = os.fstat(stream.fileno())
    control()
    intent = {'source': str(source), 'target': relative, 'device': info.st_dev, 'inode': info.st_ino,
              'bytes': writer.paths[relative][0], 'sha256': writer.paths[relative][1]}
    writer.write('control/claim-release-intent.json', encoded(intent), deadline=deadline)
    control()
    target.parent.mkdir(exist_ok=False)
    control()
    stream.close()
    control()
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
    try:
        control()
        writer.service_handles.pop(relative)
        moved = target.lstat()
        control()
        if (moved.st_dev, moved.st_ino, moved.st_nlink) != (info.st_dev, info.st_ino, 1):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original claim identity changed during release')
        writer.inspect_original(relative, check=check, deadline=deadline)
        control()
        writer.write('control/claim-release.json', encoded(dict(intent, sameInodeRetained=True, fullFlushChain=False)),
                     deadline=deadline)
        control()
    except (ContractError, OSError, ServiceFailure) as exc:
        raise ContractError('OwnershipOrRecoveryUnknown', '',
                            'Claim was moved but its original release is not confirmed: ' + str(exc)) from exc
