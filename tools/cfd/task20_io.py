"""Deadline-bound control writes and cancellation of owned Windows pipe I/O."""
from __future__ import annotations

from contextlib import contextmanager
import os
import subprocess
import threading
import time
from typing import BinaryIO, Iterator, Callable

from tools.cfd.contracts import ContractError
from tools.cfd.task20_protocol import Deadline


def cancel_owned_io(thread: threading.Thread) -> None:
    """Cancel this thread's synchronous I/O, never signal a process by guessed PID."""
    if os.name != 'nt' or not thread.is_alive() or thread.native_id is None:
        return
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenThread.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenThread.restype = wintypes.HANDLE
    kernel.CancelSynchronousIo.argtypes = (wintypes.HANDLE,)
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = kernel.OpenThread(0x0001, False, thread.native_id)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if not thread.is_alive():return
        if not kernel.CancelSynchronousIo(handle) and ctypes.get_last_error() != 1168:
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        kernel.CloseHandle(handle)


def bounded_write(stream: BinaryIO, raw: bytes, deadline: Deadline, *,
                  register_thread: Callable[[threading.Thread], None] | None = None) -> None:
    """One bounded private control frame; successful return includes thread exit."""
    if len(raw) > 4096:
        raise ContractError('InvalidType', '', 'Private control write exceeds frame cap')
    complete = threading.Event()
    failures: list[OSError] = []

    def write() -> None:
        try:
            pending = raw
            while pending:
                count = os.write(stream.fileno(), pending)
                if count <= 0:raise OSError('Short private control write')
                pending = pending[count:]
        except OSError as exc:
            failures.append(exc)
        finally:
            complete.set()

    worker = threading.Thread(target=write, name='task20-control-write', daemon=False)
    deadline.remaining(time.monotonic())
    if register_thread is not None:
        register_thread(worker)
    worker.start()
    done = complete.wait(timeout=max(0, deadline.end - time.monotonic()))
    if not done:
        cancel_owned_io(worker)
    worker.join(timeout=max(0, deadline.end - time.monotonic()))
    if worker.is_alive() or not done:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Control write missed original deadline; owned I/O cancelled; no deadline extension')
    if failures:raise failures[0]


@contextmanager
def bounded_launcher(argv: list[str], deadline: Deadline, *, environment: dict[str, str] | None = None,
                     stop_deadline: Callable[[], Deadline | None] | None = None) -> Iterator[subprocess.Popen]:
    """Own only the launcher handle; a forced exit never proves native cleanup."""
    child = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, close_fds=True, env=environment)
    try:
        yield child
    finally:
        forced = child.poll() is None
        if forced:
            stop = stop_deadline() if stop_deadline is not None else None
            end = min(deadline.end, stop.end) if stop is not None else deadline.end
            child.terminate()
            try:
                child.wait(timeout=max(0, end - time.monotonic()))
            except subprocess.TimeoutExpired:
                child.kill()
                child.poll()
        for stream in (child.stdin, child.stdout, child.stderr):
            if stream is not None and not stream.closed:stream.close()
        if child.poll() is None or forced:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Owned launcher forced/still active; original unit cleanup must be reconciled')
