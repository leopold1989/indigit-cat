import ctypes
import errno
import hashlib
import os
from pathlib import Path
from typing import Final

from .errors import LabError
from .json_types import JsonObject

PROC_PIDTBSDINFO: Final = 3
PROC_PIDPATHINFO_MAXSIZE: Final = 4096
SZOMB: Final = 5
MAXCOMLEN: Final = 16


class ProcBsdInfo(ctypes.Structure):
    _fields_ = [
        ("pbi_flags", ctypes.c_uint32),
        ("pbi_status", ctypes.c_uint32),
        ("pbi_xstatus", ctypes.c_uint32),
        ("pbi_pid", ctypes.c_uint32),
        ("pbi_ppid", ctypes.c_uint32),
        ("pbi_uid", ctypes.c_uint32),
        ("pbi_gid", ctypes.c_uint32),
        ("pbi_ruid", ctypes.c_uint32),
        ("pbi_rgid", ctypes.c_uint32),
        ("pbi_svuid", ctypes.c_uint32),
        ("pbi_svgid", ctypes.c_uint32),
        ("rfu_1", ctypes.c_uint32),
        ("pbi_comm", ctypes.c_char * MAXCOMLEN),
        ("pbi_name", ctypes.c_char * (2 * MAXCOMLEN)),
        ("pbi_nfiles", ctypes.c_uint32),
        ("pbi_pgid", ctypes.c_uint32),
        ("pbi_pjobc", ctypes.c_uint32),
        ("e_tdev", ctypes.c_uint32),
        ("e_tpgid", ctypes.c_uint32),
        ("pbi_nice", ctypes.c_int32),
        ("pbi_start_tvsec", ctypes.c_uint64),
        ("pbi_start_tvusec", ctypes.c_uint64),
    ]


_LIBPROC = ctypes.CDLL(None, use_errno=True)
_LIBPROC.proc_pidinfo.argtypes = [
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_uint64,
    ctypes.c_void_p,
    ctypes.c_int,
]
_LIBPROC.proc_pidinfo.restype = ctypes.c_int
_LIBPROC.proc_pidpath.argtypes = [
    ctypes.c_int,
    ctypes.c_void_p,
    ctypes.c_uint32,
]
_LIBPROC.proc_pidpath.restype = ctypes.c_int


def _missing(error: int) -> bool:
    return error in {errno.ESRCH, errno.ENOENT}


def process_identity(pid: int) -> JsonObject | None:
    if type(pid) is not int or pid <= 0:
        raise LabError("identity_mismatch", "process PID is invalid")
    info = ProcBsdInfo()
    ctypes.set_errno(0)
    received = _LIBPROC.proc_pidinfo(
        pid,
        PROC_PIDTBSDINFO,
        0,
        ctypes.byref(info),
        ctypes.sizeof(info),
    )
    error = ctypes.get_errno()
    if received == 0 and _missing(error):
        return None
    if received != ctypes.sizeof(info) or info.pbi_pid != pid:
        raise LabError(
            "identity_mismatch",
            f"proc_pidinfo failed for PID {pid}: errno={error}",
        )
    if info.pbi_status == SZOMB:
        return None

    path_buffer = ctypes.create_string_buffer(PROC_PIDPATHINFO_MAXSIZE)
    ctypes.set_errno(0)
    path_size = _LIBPROC.proc_pidpath(
        pid,
        path_buffer,
        len(path_buffer),
    )
    error = ctypes.get_errno()
    if path_size == 0 and _missing(error):
        return None
    if path_size <= 0:
        raise LabError(
            "identity_mismatch",
            f"proc_pidpath failed for PID {pid}: errno={error}",
        )
    executable = Path(os.fsdecode(path_buffer.value))
    try:
        executable_hash = hashlib.sha256(executable.read_bytes()).hexdigest()
    except OSError as failure:
        raise LabError(
            "identity_mismatch",
            f"process executable is unavailable: {failure}",
        ) from failure
    return {
        "pid": pid,
        "creationFileTime": (
            info.pbi_start_tvsec * 1_000_000 + info.pbi_start_tvusec
        ),
        "executable": str(executable),
        "executableHash": executable_hash,
    }
