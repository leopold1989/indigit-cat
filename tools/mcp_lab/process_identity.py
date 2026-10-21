import ctypes
import hashlib
from ctypes import wintypes
from pathlib import Path

import win32con
import win32event

from .json_types import JsonObject


def process_identity(pid: int, handle: int, *, allow_unknown_image: bool = False) -> JsonObject:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    filetime_ptr = ctypes.POINTER(wintypes.FILETIME)
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE, filetime_ptr, filetime_ptr, filetime_ptr, filetime_ptr]
    kernel.GetProcessTimes.restype = wintypes.BOOL
    created, exited, kernel_time, user_time = (wintypes.FILETIME() for _ in range(4))
    if not kernel.GetProcessTimes(handle, ctypes.byref(created), ctypes.byref(exited), ctypes.byref(kernel_time), ctypes.byref(user_time)):
        raise ctypes.WinError(ctypes.get_last_error())
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.QueryFullProcessImageNameW.restype = wintypes.BOOL
    buffer = ctypes.create_unicode_buffer(32768)
    size = wintypes.DWORD(len(buffer))
    if not kernel.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
        error = ctypes.WinError(ctypes.get_last_error())
        if not allow_unknown_image:
            raise error
        exited_handle = win32event.WaitForSingleObject(handle, 0) == win32con.WAIT_OBJECT_0
        if allow_unknown_image and (error.winerror == 5 or (error.winerror == 31 and exited_handle)):
            return {'pid': pid, 'creationFileTime': (created.dwHighDateTime << 32) | created.dwLowDateTime,
                    'executable': None, 'executableHash': None, 'imageObservation': str(error),
                    'imageProcessExitConfirmed': exited_handle}
        raise error
    executable = Path(buffer.value)
    return {"pid": pid, "creationFileTime": (created.dwHighDateTime << 32) | created.dwLowDateTime,
            "executable": str(executable), "executableHash": hashlib.sha256(executable.read_bytes()).hexdigest()}
