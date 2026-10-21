import ctypes
import socket
import struct
import os
from contextlib import ExitStack
from ctypes import wintypes
from dataclasses import dataclass

import win32api
import win32con
import win32event
import win32job

from .errors import LabError
from .json_types import JsonObject
from .process_identity import process_identity


@dataclass(frozen=True, slots=True)
class SocketOwner:
    identity: JsonObject
    job_name: str
    process_handle: int | None = None


def tcp_rows() -> list[tuple[str, int, str, int, int, int]]:
    api = ctypes.WinDLL('iphlpapi', use_last_error=True).GetExtendedTcpTable
    api.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD), wintypes.BOOL,
                    wintypes.ULONG, ctypes.c_int, wintypes.ULONG]
    api.restype = wintypes.DWORD
    size = wintypes.DWORD()
    code = api(None, ctypes.byref(size), False, socket.AF_INET, 5, 0)
    if code not in {0, 122}:
        raise LabError('identity_unknown', 'TCP owner sizing failed')
    for _ in range(3):
        buffer = ctypes.create_string_buffer(size.value)
        code = api(buffer, ctypes.byref(size), False, socket.AF_INET, 5, 0)
        if code == 122:
            continue
        if code:
            raise LabError('identity_unknown', 'TCP owner query failed')
        count = struct.unpack_from('<I', buffer)[0]
        if 4 + count * 24 > len(buffer):
            raise LabError('identity_unknown', 'TCP owner table malformed')
        rows = []
        for offset in range(4, 4 + count * 24, 24):
            state, local, lp, remote, rp, pid = struct.unpack_from('<6I', buffer, offset)
            rows.append((socket.inet_ntoa(struct.pack('<I', local)), socket.ntohs(lp & 65535),
                         socket.inet_ntoa(struct.pack('<I', remote)), socket.ntohs(rp & 65535), pid, state))
        return rows
    raise LabError('identity_unknown', 'TCP owner table changed repeatedly')


def verify_pid(pid: int, owner: SocketOwner) -> JsonObject:
    if pid != owner.identity['pid']:
        raise LabError('identity_mismatch', 'socket PID differs from pre-resume owner')
    with ExitStack() as stack:
        handle = owner.process_handle
        if handle is None:
            handle = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION | win32con.SYNCHRONIZE, False, pid)
            stack.callback(handle.Close)
        actual = process_identity(pid, int(handle))
        if any(actual[k] != owner.identity[k] for k in ('pid', 'creationFileTime', 'executableHash')):
            raise LabError('identity_mismatch', 'socket process creation identity changed')
        if win32event.WaitForSingleObject(handle, 0) != win32con.WAIT_TIMEOUT:
            raise LabError('identity_mismatch', 'socket process exited')
        job = win32job.OpenJobObject(4, False, owner.job_name)
        stack.callback(job.Close)
        if not win32job.IsProcessInJob(handle, job):
            raise LabError('identity_mismatch', 'socket process outside owned Job')
    return actual


def verify_peer(connection: socket.socket, owner: SocketOwner, *, observations: JsonObject | None = None) -> JsonObject:
    remote, local = connection.getpeername(), connection.getsockname()
    matches = [r for r in tcp_rows() if r[:4] == (remote[0], remote[1], local[0], local[1]) and r[5] == 5]
    if len(matches) != 1:
        raise LabError('identity_unknown', 'accepted socket owner unavailable')
    if observations is not None:
        observations.update(expectedSocketPid=owner.identity['pid'], observedSocketPid=matches[0][4])
    return verify_pid(matches[0][4], owner)


def listener(port: int) -> JsonObject:
    matches = [r for r in tcp_rows() if r[:2] == ('127.0.0.1', port) and r[5] == 2]
    if len(matches) != 1:
        raise LabError('identity_unknown', 'exact loopback listener unavailable')
    pid = matches[0][4]
    with ExitStack() as stack:
        handle = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION | win32con.SYNCHRONIZE, False, pid)
        stack.callback(handle.Close)
        return process_identity(pid, int(handle))


def current_owner(job_name: str) -> SocketOwner:
    identity = process_identity(os.getpid(), int(win32api.GetCurrentProcess()))
    owner = SocketOwner(identity, job_name)
    verify_pid(os.getpid(), owner)
    return owner
