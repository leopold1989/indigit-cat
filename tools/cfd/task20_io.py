"""Deadline-bound control writes and cancellation of owned Windows pipe I/O."""
from __future__ import annotations

from contextlib import contextmanager
import os
import subprocess
import threading
import time
from typing import BinaryIO, Iterator, Callable

from tools.cfd.contracts import ContractError
from tools.cfd.task20_protocol import Deadline, DeadlineGuard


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
        error = ctypes.get_last_error()
        if not thread.is_alive():
            return
        raise ctypes.WinError(error)
    try:
        if not thread.is_alive():return
        if not kernel.CancelSynchronousIo(handle):
            error = ctypes.get_last_error()
            if error != 1168 and thread.is_alive():
                raise ctypes.WinError(error)
    finally:
        kernel.CloseHandle(handle)


def bounded_write(stream: BinaryIO, raw: bytes, deadline: Deadline, *,
                  register_thread: Callable[[threading.Thread], None] | None = None,
                  pulse: Callable[[], None] | None = None,
                  stop_deadline: Callable[[], Deadline | None] | None = None) -> None:
    """One bounded private control frame; successful return includes thread exit."""
    if len(raw) > 4096:
        raise ContractError('InvalidType', '', 'Private control write exceeds frame cap')
    complete, stop = threading.Event(), threading.Event()
    failures: list[BaseException] = []

    def write() -> None:
        try:
            pending = raw
            while pending and not stop.is_set():
                count = os.write(stream.fileno(), pending)
                if count <= 0:raise OSError('Short private control write')
                pending = pending[count:]
        except BaseException as exc:
            failures.append(exc)
        finally:
            complete.set()

    def check() -> float:
        if pulse is not None:
            pulse()
        return deadline.remaining(time.monotonic())

    worker = threading.Thread(target=write, name='task20-control-write', daemon=False)
    check()
    if register_thread is not None:
        register_thread(worker)
    worker.start()
    try:
        while True:
            remaining = check()
            interval = min(.05, remaining) if pulse is not None else remaining
            if complete.wait(timeout=interval):
                remaining = check()
                interval = min(.05, remaining) if pulse is not None else remaining
                worker.join(timeout=interval)
                if not worker.is_alive():
                    break
        check()
        if failures:
            raise failures[0]
    except BaseException as error:
        stop.set()
        if worker.is_alive():
            try:
                cutoff = stop_deadline() if stop_deadline is not None else None
            except Exception as exc:
                try:
                    cancel_owned_io(worker)
                except OSError as cancel_error:
                    raise ContractError('OwnershipOrRecoveryUnknown', '',
                        'Private writer stop deadline unavailable and cancellation failed; delivery and thread exit are unconfirmed') from cancel_error
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                    'Private writer stop deadline unavailable; delivery and thread exit are unconfirmed') from exc
            end = min(deadline.end, cutoff.end) if cutoff is not None else deadline.end
        while worker.is_alive():
            try:
                cancel_owned_io(worker)
            except OSError as exc:
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                    'Could not cancel the original private writer; delivery and thread exit are unconfirmed') from exc
            remaining = end - time.monotonic()
            if remaining <= 0:
                break
            worker.join(timeout=min(.05, remaining))
        if worker.is_alive():
            raise ContractError('OwnershipOrRecoveryUnknown', '',
                'Original private writer did not exit within its deadline; delivery is unconfirmed') from error
        worker.join(timeout=0)
        raise


@contextmanager
def bounded_launcher(argv: list[str], deadline: DeadlineGuard, *, environment: dict[str, str] | None = None,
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
