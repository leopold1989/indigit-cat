import ctypes
from ctypes import wintypes
from pathlib import Path

import win32api
import win32con
import win32file

from .errors import LabError
from .guard_catalog import check_ancestors
from .guard_wire import digest
from .windows_security import security_attributes


class LockedConfig:
    def __init__(self, path: Path, *, create: bool = False):
        self.path, self.create = path, create
        self.handle = None
        self.existed = True

    def __enter__(self):
        check_ancestors(self.path, Path(self.path.anchor))
        if self.create:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        attributes = security_attributes()
        access = win32con.GENERIC_READ | win32con.GENERIC_WRITE | win32con.DELETE
        try:
            if self.create:
                try:
                    self.handle = win32file.CreateFile(str(self.path), access, win32con.FILE_SHARE_READ,
                        attributes, win32con.CREATE_NEW, win32file.FILE_FLAG_OPEN_REPARSE_POINT, None)
                    self.existed = False
                except win32api.error as error:
                    if error.winerror not in {80, 183}:
                        raise
            if self.handle is None:
                self.handle = win32file.CreateFile(str(self.path), access, win32con.FILE_SHARE_READ,
                    attributes, win32con.OPEN_EXISTING, win32file.FILE_FLAG_OPEN_REPARSE_POINT, None)
            info = win32file.GetFileInformationByHandle(self.handle)
            if info[0] & win32con.FILE_ATTRIBUTE_REPARSE_POINT or info[7] != 1:
                raise LabError('path_forbidden', 'project config is a reparse point or hardlink')
            return self
        except (LabError, OSError, win32api.error):
            self.__exit__(None, None, None)
            raise

    def read(self) -> bytes:
        size = win32file.GetFileSize(self.handle)
        if size > 1048576:
            raise LabError('resource_exhausted', 'project config exceeds 1 MiB')
        win32file.SetFilePointer(self.handle, 0, win32con.FILE_BEGIN)
        return win32file.ReadFile(self.handle, size)[1] if size else b''

    def replace(self, before_hash: str, raw: bytes) -> None:
        if digest(self.read()) != before_hash:
            raise LabError('idempotency_conflict', 'project config preimage changed')
        win32file.SetFilePointer(self.handle, 0, win32con.FILE_BEGIN)
        written = win32file.WriteFile(self.handle, raw)[1]
        if written != len(raw):
            raise LabError('recording_failed', 'project config write incomplete; protected backup retained')
        win32file.SetEndOfFile(self.handle)
        win32file.FlushFileBuffers(self.handle)

    def remove_on_close(self) -> None:
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.SetFileInformationByHandle.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        kernel.SetFileInformationByHandle.restype = wintypes.BOOL
        delete = wintypes.BOOL(True)
        if not kernel.SetFileInformationByHandle(int(self.handle), 4, ctypes.byref(delete), ctypes.sizeof(delete)):
            raise ctypes.WinError(ctypes.get_last_error())

    def __exit__(self, *_):
        if self.handle is not None:
            self.handle.Close()
            self.handle = None
