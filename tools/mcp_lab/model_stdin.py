"""Open a sealed role input read-only and verify the exact inherited handle."""
import hashlib
import re
from pathlib import Path

import pywintypes
import win32con
import win32file

from .errors import LabError


def open_stdin(path: Path, directory: Path, expected_sha256: str | None,
               security: pywintypes.SECURITY_ATTRIBUTES) -> pywintypes.HANDLE:
    if (expected_sha256 is None or not re.fullmatch('[0-9a-f]{64}', expected_sha256) or
            path.is_symlink() or path.resolve().parent != directory.resolve() or path.parent != directory):
        raise LabError('path_forbidden', 'stdin must be a hash-bound file directly inside the owned directory')
    handle = win32file.CreateFile(str(path), win32con.GENERIC_READ, win32con.FILE_SHARE_READ,
                                  security, win32con.OPEN_EXISTING, 0, None)
    transferred = False
    try:
        final_path = win32file.GetFinalPathNameByHandle(handle, 0)
        actual = Path(final_path[4:] if final_path.startswith(chr(92) * 2 + "?" + chr(92)) else final_path)
        if actual.resolve() != path.resolve():
            raise LabError('path_forbidden', 'stdin handle final path differs')
        _, raw = win32file.ReadFile(handle, 262145)
        if len(raw) > 262144:
            raise LabError('resource_exhausted', 'stdin exceeds 256 KiB')
        if hashlib.sha256(raw).hexdigest() != expected_sha256:
            raise LabError('artifact_corrupt', 'stdin bytes changed after sealing')
        win32file.SetFilePointer(handle, 0, win32con.FILE_BEGIN)
        transferred = True
        return handle
    finally:
        if not transferred:
            handle.Close()
