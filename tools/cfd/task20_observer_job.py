"""Original caller's owned Windows C/W job; kernel accounting, not report flags."""
import ctypes
from ctypes import wintypes
import os

from tools.cfd.contracts import ContractError, Record


class _Basic(ctypes.Structure):
    _fields_ = [('processTime', ctypes.c_longlong), ('jobTime', ctypes.c_longlong),
        ('flags', wintypes.DWORD), ('minWs', ctypes.c_size_t), ('maxWs', ctypes.c_size_t),
        ('activeLimit', wintypes.DWORD), ('affinity', ctypes.c_size_t),
        ('priority', wintypes.DWORD), ('scheduling', wintypes.DWORD)]


class _Io(ctypes.Structure):
    _fields_ = [(name, ctypes.c_ulonglong) for name in ('r', 'w', 'o', 'rb', 'wb', 'ob')]


class _Extended(ctypes.Structure):
    _fields_ = [('basic', _Basic), ('io', _Io), ('processMemory', ctypes.c_size_t),
        ('jobMemory', ctypes.c_size_t), ('peakProcess', ctypes.c_size_t), ('peakJob', ctypes.c_size_t)]


class _Accounting(ctypes.Structure):
    _fields_ = [('user', ctypes.c_longlong), ('kernel', ctypes.c_longlong),
        ('periodUser', ctypes.c_longlong), ('periodKernel', ctypes.c_longlong),
        ('faults', wintypes.DWORD), ('total', wintypes.DWORD), ('active', wintypes.DWORD), ('terminated', wintypes.DWORD)]


class ObserverJob:
    def __init__(self, limits: Record):
        if os.name != 'nt':
            raise ContractError('RuntimeBlocked', '', 'Actual original Windows observer job required')
        if (type(limits.get('memory_bytes')) is not int or limits['memory_bytes'] <= 0
                or type(limits.get('cpuRate')) is not int or not 0 < limits['cpuRate'] <= 10000
                or type(limits.get('activeProcesses')) is not int or not 0 < limits['activeProcesses'] <= 16):
            raise ContractError('RuntimeBlocked', '', 'Finite actual Windows memory/CPU/cohort envelope required')
        self.api = ctypes.WinDLL('kernel32', use_last_error=True)
        self.api.CreateJobObjectW.argtypes = (wintypes.LPVOID, wintypes.LPCWSTR)
        self.api.CreateJobObjectW.restype = wintypes.HANDLE
        self.api.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
        self.api.QueryInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p)
        self.api.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
        self.api.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
        self.api.TerminateJobObject.restype = wintypes.BOOL
        self.api.CloseHandle.argtypes = (wintypes.HANDLE,)
        self.handle = self.api.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        value = _Extended()
        value.basic.flags = 0x2208
        value.basic.activeLimit = limits['activeProcesses']
        value.jobMemory = limits['memory_bytes']
        cpu = (wintypes.DWORD * 2)(5, limits['cpuRate'])
        if (not self.api.SetInformationJobObject(self.handle, 9, ctypes.byref(value), ctypes.sizeof(value))
                or not self.api.SetInformationJobObject(self.handle, 15, cpu, ctypes.sizeof(cpu))):
            self.close()
            raise ContractError('RuntimeBlocked', '', 'Actual Windows job envelope could not be established')

    def assign_resume(self, child) -> None:
        if not self.api.AssignProcessToJobObject(self.handle, wintypes.HANDLE(int(child._handle))):
            raise ContractError('RuntimeBlocked', '', 'Original suspended coordinator could not enter owned job')
        native = ctypes.WinDLL('ntdll')
        native.NtResumeProcess.argtypes = (wintypes.HANDLE,)
        if native.NtResumeProcess(wintypes.HANDLE(int(child._handle))) != 0:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original coordinator resume failed')

    def final(self) -> Record:
        if self.handle is None:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original job observation was lost')
        value, accounting = _Extended(), _Accounting()
        if (not self.api.QueryInformationJobObject(self.handle, 9, ctypes.byref(value), ctypes.sizeof(value), None)
                or not self.api.QueryInformationJobObject(self.handle, 1, ctypes.byref(accounting), ctypes.sizeof(accounting), None)):
            raise ctypes.WinError(ctypes.get_last_error())
        if accounting.active:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original Windows child cohort has remaining actors')
        return {'cpu_s': (accounting.user + accounting.kernel) / 10_000_000,
            'peakMemory_bytes': value.peakJob, 'totalProcesses': accounting.total, 'activeProcesses': accounting.active}

    def terminate(self) -> None:
        if self.handle is None:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original job observation was lost')
        if not self.api.TerminateJobObject(self.handle, 1):
            raise ctypes.WinError(ctypes.get_last_error())

    def close(self) -> None:
        handle = self.handle
        self.handle = None
        if handle is not None:
            self.api.CloseHandle(handle)
