"""One directly owned bounded private child exchange, charged to the same writer."""
from __future__ import annotations

import os
import queue
import subprocess
import threading
import time
from typing import Callable

from tools.cfd.contracts import ContractError, Record, encoded, safe_relative, strict_json
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_io import bounded_write, cancel_owned_io
from tools.cfd.task20_observer import HeldChild, HeldExit
from tools.cfd.task20_protocol import Deadline, TighteningDeadline


class OwnedExchange:
    """Own actual process/pipe/thread objects, never a caller's result dictionary.

    This transport supplies no deployment or native authority. The live runtime
    caller must verify its fixed admitted executable/source and native session.
    """
    def __init__(self, child: subprocess.Popen, deadline: Deadline, logs: SharedLogs, prefix: str, *,
                 read_deadline: TighteningDeadline | None = None):
        safe_relative(prefix)
        if not isinstance(child, subprocess.Popen) or not all((child.stdin, child.stdout, child.stderr)):
            raise ContractError('RuntimeBlocked', '', 'Direct private Popen endpoints required')
        if read_deadline is not None and read_deadline.original != deadline:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private reader must retain the original deadline')
        self.child, self.deadline, self.logs, self.prefix = child, deadline, logs, prefix
        self.read_deadline = read_deadline if read_deadline is not None else TighteningDeadline(deadline)
        self.held = HeldChild(child, deadline)
        self.identity = self.held.identity()
        self.pending = b''
        self.queue: queue.Queue[bytes | None] = queue.Queue(maxsize=8)
        self.failures: list[BaseException] = []
        self.stop = threading.Event()
        self.threads: list[threading.Thread] = []
        self.observation: HeldExit | None = None
        self.readers = [threading.Thread(target=self._read, args=(name,),
            name='task20-private-' + name, daemon=False) for name in ('stdout', 'stderr')]
        for thread in self.readers:
            self.threads.append(thread)
            thread.start()

    def _put(self, value: bytes | None) -> None:
        while not self.stop.is_set():
            remaining = self.read_deadline.remaining(time.monotonic())
            try:
                self.queue.put(value, timeout=min(.05, remaining))
                self.read_deadline.remaining(time.monotonic())
                return
            except queue.Full:
                continue

    def _read(self, name: str) -> None:
        stream = self.child.stdout if name == 'stdout' else self.child.stderr
        try:
            while not self.stop.is_set():
                self.read_deadline.remaining(time.monotonic())
                raw = os.read(stream.fileno(), 32768)
                if self.stop.is_set():
                    break
                self.read_deadline.remaining(time.monotonic())
                if not raw:
                    break
                self.logs.append('manager', self.prefix + '/' + name + '.raw', raw, deadline=self.read_deadline)
                if name == 'stdout':
                    self._put(raw)
            if name == 'stdout':
                self._put(None)
        except (ContractError, OSError) as exc:
            self.failures.append(exc)

    def send(self, frame: Record, *, pulse: Callable[[], None] | None = None,
             stop_deadline: Callable[[], Deadline | None] | None = None,
             deadline: Deadline | None = None) -> None:
        if self.failures:
            raise self.failures[0]
        cutoff = self.deadline if deadline is None else Deadline(min(self.deadline.end, deadline.end), 0)
        try:
            if pulse is not None:
                pulse()
            cutoff.remaining(time.monotonic())
            raw = encoded(frame)
            self.logs.append('manager', self.prefix + '/stdin.raw', raw, deadline=cutoff)
            if pulse is not None:
                pulse()
            cutoff.remaining(time.monotonic())
            bounded_write(self.child.stdin, raw, cutoff, register_thread=self.threads.append,
                          pulse=pulse, stop_deadline=stop_deadline)
            if self.failures:
                raise self.failures[0]
        except BaseException as exc:
            if not any(exc is failure for failure in self.failures):
                self.failures.append(exc)
            self.held.mark_forced()
            raise

    def receive(self, *, pulse: Callable[[], None] | None = None) -> Record:
        while True:
            if pulse is not None:
                pulse()
            if self.failures:
                raise self.failures[0]
            remaining = self.read_deadline.remaining(time.monotonic())
            if b'\n' in self.pending:
                raw, pending = self.pending.split(b'\n', 1)
                if len(raw) > 1048576:
                    raise ContractError('InvalidJson', '', 'Private reply frame exceeds parser bound')
                frame = strict_json(raw)
                if pulse is not None:
                    pulse()
                if self.failures:
                    raise self.failures[0]
                self.read_deadline.remaining(time.monotonic())
                self.pending = pending
                return frame
            try:
                raw = self.queue.get(timeout=min(.05, remaining))
            except queue.Empty:
                continue
            if raw is None:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private child EOF before complete frame')
            self.pending += raw
            if len(self.pending) > 1048576 and b'\n' not in self.pending[:1048576]:
                raise ContractError('InvalidJson', '', 'Private reply frame exceeds parser bound')

    def finish(self, *, pulse: Callable[[], None] | None = None) -> Record:
        """Actual child wait and every reader/writer join precede data consumption."""
        def check() -> None:
            if self.failures:
                raise self.failures[0]
            if pulse is not None:
                pulse()
            self.read_deadline.remaining(time.monotonic())

        check()
        if not self.child.stdin.closed:
            self.child.stdin.close()
        check()
        observation = self.held.wait(pulse=check)
        check()
        self.child.poll()
        check()
        for thread in self.threads:
            while True:
                check()
                remaining = self.read_deadline.remaining(time.monotonic())
                thread.join(timeout=min(.05, remaining))
                check()
                if not thread.is_alive():
                    break
        check()
        if any(t.is_alive() or t.ident is None for t in self.threads):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private reader/writer did not actually start and join')
        if self.failures:
            raise self.failures[0]
        if self.pending or any(raw not in (None, b'') for raw in list(self.queue.queue)):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unconsumed private reply bytes/frames')
        result = {'process': observation.read(),
                  'threads': [{'name': t.name, 'nativeId': t.native_id, 'joined': True} for t in self.threads]}
        check()
        if result['process']['exitCodeUnsigned'] != 0:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private inspection child failed')
        self.logs.append('manager', self.prefix + '/transport-closure.json', encoded(result), deadline=self.read_deadline)
        check()
        self.observation = observation
        return result

    def close(self, *, stop_deadline: Deadline | None = None) -> None:
        self.stop.set()
        end = min(self.deadline.end, stop_deadline.end) if stop_deadline is not None else self.deadline.end
        while any(thread.is_alive() for thread in self.threads):
            for thread in self.threads:
                if thread.is_alive():
                    try:
                        cancel_owned_io(thread)
                    except OSError as exc:
                        if thread.is_alive():
                            raise ContractError('OwnershipOrRecoveryUnknown', '',
                                'Could not stop the original private transport thread; streams are retained') from exc
            for thread in self.threads:
                if thread.is_alive():
                    remaining = end - time.monotonic()
                    if remaining <= 0:
                        raise ContractError('OwnershipOrRecoveryUnknown', '',
                            'Private transport thread remains live; its original streams are retained')
                    thread.join(timeout=min(.05, remaining))
        for stream in (self.child.stdin, self.child.stdout, self.child.stderr):
            if stream is not None and not stream.closed:
                stream.close()
        self.held.close()

    def __enter__(self) -> OwnedExchange:
        return self

    def __exit__(self, *_args) -> None:
        self.close()
