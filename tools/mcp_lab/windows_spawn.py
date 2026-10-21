import ctypes
import subprocess
from ctypes import wintypes


class StartupInfo(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR), ("lpDesktop", wintypes.LPWSTR),
        ("lpTitle", wintypes.LPWSTR), ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
        ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD), ("dwXCountChars", wintypes.DWORD),
        ("dwYCountChars", wintypes.DWORD), ("dwFillAttribute", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
        ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD), ("lpReserved2", ctypes.c_void_p),
        ("hStdInput", wintypes.HANDLE), ("hStdOutput", wintypes.HANDLE), ("hStdError", wintypes.HANDLE)]


class StartupInfoEx(ctypes.Structure):
    _fields_ = [("StartupInfo", StartupInfo), ("lpAttributeList", ctypes.c_void_p)]


class ProcessInfo(ctypes.Structure):
    _fields_ = [("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE),
                ("dwProcessId", wintypes.DWORD), ("dwThreadId", wintypes.DWORD)]


def create_suspended(argv: list[str], directory: str, handles, job, *, environment: dict[str, str] | None = None) -> tuple[int, int, int]:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.InitializeProcThreadAttributeList.argtypes = [ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.c_size_t)]
    kernel.UpdateProcThreadAttribute.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.c_size_t, ctypes.c_void_p,
                                                ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p]
    kernel.DeleteProcThreadAttributeList.argtypes = [ctypes.c_void_p]
    kernel.CreateProcessW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, wintypes.BOOL,
        wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR, ctypes.POINTER(StartupInfoEx), ctypes.POINTER(ProcessInfo)]
    size = ctypes.c_size_t()
    kernel.InitializeProcThreadAttributeList(None, 2, 0, ctypes.byref(size))
    storage = ctypes.create_string_buffer(size.value)
    if not kernel.InitializeProcThreadAttributeList(storage, 2, 0, ctypes.byref(size)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        inherited = (wintypes.HANDLE * 3)(*(int(h) for h in handles))
        if not kernel.UpdateProcThreadAttribute(storage, 0, 0x20002, inherited, ctypes.sizeof(inherited), None, None):
            raise ctypes.WinError(ctypes.get_last_error())
        jobs = (wintypes.HANDLE * 1)(int(job))
        if not kernel.UpdateProcThreadAttribute(storage, 0, 0x2000D, jobs, ctypes.sizeof(jobs), None, None):
            raise ctypes.WinError(ctypes.get_last_error())
        startup = StartupInfoEx()
        startup.StartupInfo.cb = ctypes.sizeof(startup)
        startup.StartupInfo.dwFlags = 0x100
        startup.StartupInfo.hStdOutput, startup.StartupInfo.hStdError, startup.StartupInfo.hStdInput = (int(h) for h in handles)
        startup.lpAttributeList = ctypes.cast(storage, ctypes.c_void_p)
        process = ProcessInfo()
        command = ctypes.create_unicode_buffer(subprocess.list2cmdline(argv))
        block = None
        flags = 0x4 | 0x08000000 | 0x00080000
        if environment is not None:
            if any('\0' in key or '=' in key or '\0' in value for key, value in environment.items()):
                raise OSError('invalid controlled environment block')
            block = ctypes.create_unicode_buffer('\0'.join(key + '=' + value for key, value in
                sorted(environment.items(), key=lambda item: item[0].upper())) + '\0')
            flags |= 0x400
        if not kernel.CreateProcessW(argv[0], command, None, None, True, flags,
                                     block, directory, ctypes.byref(startup), ctypes.byref(process)):
            raise ctypes.WinError(ctypes.get_last_error())
        return process.hProcess, process.hThread, process.dwProcessId
    finally:
        kernel.DeleteProcThreadAttributeList(storage)
