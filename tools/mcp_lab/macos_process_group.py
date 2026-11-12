import ctypes
import errno
from typing import Final

from .errors import LabError
from .macos_process_identity import process_identity

PROC_PIDTASKINFO: Final = 4


class ProcTaskInfo(ctypes.Structure):
    _fields_ = [
        ("pti_virtual_size", ctypes.c_uint64),
        ("pti_resident_size", ctypes.c_uint64),
        ("pti_total_user", ctypes.c_uint64),
        ("pti_total_system", ctypes.c_uint64),
        ("pti_threads_user", ctypes.c_uint64),
        ("pti_threads_system", ctypes.c_uint64),
        ("pti_policy", ctypes.c_int32),
        ("pti_faults", ctypes.c_int32),
        ("pti_pageins", ctypes.c_int32),
        ("pti_cow_faults", ctypes.c_int32),
        ("pti_messages_sent", ctypes.c_int32),
        ("pti_messages_received", ctypes.c_int32),
        ("pti_syscalls_mach", ctypes.c_int32),
        ("pti_syscalls_unix", ctypes.c_int32),
        ("pti_csw", ctypes.c_int32),
        ("pti_threadnum", ctypes.c_int32),
        ("pti_numrunning", ctypes.c_int32),
        ("pti_priority", ctypes.c_int32),
    ]


_LIBPROC = ctypes.CDLL(None, use_errno=True)
_LIBPROC.proc_listpgrppids.argtypes = [
    ctypes.c_int,
    ctypes.c_void_p,
    ctypes.c_int,
]
_LIBPROC.proc_listpgrppids.restype = ctypes.c_int
_LIBPROC.proc_pidinfo.argtypes = [
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_uint64,
    ctypes.c_void_p,
    ctypes.c_int,
]
_LIBPROC.proc_pidinfo.restype = ctypes.c_int


def process_group_members(process_group: int) -> tuple[int, ...]:
    if type(process_group) is not int or process_group <= 0:
        raise LabError("identity_mismatch", "process group is invalid")
    capacity = 64
    for _ in range(4):
        values = (ctypes.c_int * capacity)()
        ctypes.set_errno(0)
        count = _LIBPROC.proc_listpgrppids(
            process_group,
            values,
            ctypes.sizeof(values),
        )
        error = ctypes.get_errno()
        if count < 0:
            raise LabError(
                "identity_mismatch",
                f"process group enumeration failed: errno={error}",
            )
        if count <= capacity:
            return tuple(values[index] for index in range(count))
        capacity = count + 16
    raise LabError(
        "resource_exhausted",
        "process group membership did not settle",
    )


def live_group_members(process_group: int) -> tuple[int, ...]:
    return tuple(
        pid
        for pid in process_group_members(process_group)
        if process_identity(pid) is not None
    )


def resident_bytes(pid: int) -> int:
    info = ProcTaskInfo()
    ctypes.set_errno(0)
    received = _LIBPROC.proc_pidinfo(
        pid,
        PROC_PIDTASKINFO,
        0,
        ctypes.byref(info),
        ctypes.sizeof(info),
    )
    error = ctypes.get_errno()
    if received == 0 and error in {errno.ESRCH, errno.ENOENT}:
        return 0
    if received != ctypes.sizeof(info):
        raise LabError(
            "identity_mismatch",
            f"process memory query failed: errno={error}",
        )
    return info.pti_resident_size


def process_group_resident_bytes(process_group: int) -> int:
    return sum(
        resident_bytes(pid)
        for pid in process_group_members(process_group)
    )
