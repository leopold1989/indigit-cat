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
from tools.cfd.task20_protocol import Deadline


class OwnedExchange:
    """Own actual process/pipe/thread objects, never a caller's result dictionary.

    This transport supplies no deployment or native authority. The live runtime
    caller must verify its fixed admitted executable/source and native session.
    """
    def __init__(self, child: subprocess.Popen, deadline: Deadline, logs: SharedLogs, prefix: str):
        safe_relative(prefix)
        if not isinstance(child, subprocess.Popen) or not all((child.stdin, child.stdout, child.stderr)):
            raise ContractError('RuntimeBlocked', '', 'Direct private Popen endpoints required')
        self.child, self.deadline, self.logs, self.prefix = child, deadline, logs, prefix
        self.held = HeldChild(child, deadline)
        self.identity = self.held.identity()
        self.pending = b''
        self.queue: queue.Queue[bytes | None] = queue.Queue(maxsize=8)
        self.failures: list[ContractError | OSError] = []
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
            remaining = self.deadline.remaining(time.monotonic())
            try:
                self.queue.put(value, timeout=min(.05, remaining))
                return
            except queue.Full:
                continue

    def _read(self, name: str) -> None:
        stream = self.child.stdout if name == 'stdout' else self.child.stderr
        try:
            while not self.stop.is_set():
                raw = os.read(stream.fileno(), 32768)
                if not raw:
                    break
                self.deadline.remaining(time.monotonic())
                self.logs.append('manager', self.prefix + '/' + name + '.raw', raw)
                if name == 'stdout':
                    self._put(raw)
            if name == 'stdout':
                self._put(None)
        except (ContractError, OSError) as exc:
            self.failures.append(exc)

    def send(self, frame: Record) -> None:
        raw = encoded(frame)
        self.deadline.remaining(time.monotonic())
        self.logs.append('manager', self.prefix + '/stdin.raw', raw)
        bounded_write(self.child.stdin, raw, self.deadline, register_thread=self.threads.append)

    def receive(self, *, pulse: Callable[[], None] | None = None) -> Record:
        while b'\n' not in self.pending:
            if pulse is not None:
                pulse()
            if self.failures:
                raise self.failures[0]
            remaining = self.deadline.remaining(time.monotonic())
            try:
                raw = self.queue.get(timeout=min(.05, remaining))
            except queue.Empty:
                continue
            if raw is None:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private child EOF before complete frame')
            self.pending += raw
            if len(self.pending) > 1048576 and b'\n' not in self.pending[:1048576]:
                raise ContractError('InvalidJson', '', 'Private reply frame exceeds parser bound')
        raw, self.pending = self.pending.split(b'\n', 1)
        if len(raw) > 1048576:
            raise ContractError('InvalidJson', '', 'Private reply frame exceeds parser bound')
        return strict_json(raw)

    def finish(self) -> Record:
        """Actual child wait and every reader/writer join precede data consumption."""
        if not self.child.stdin.closed:
            self.child.stdin.close()
        self.observation = self.held.wait()
        self.child.poll()
        for thread in self.threads:
            thread.join(timeout=self.deadline.remaining(time.monotonic()))
        if any(t.is_alive() or t.ident is None for t in self.threads):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private reader/writer did not actually start and join')
        if self.failures:
            raise self.failures[0]
        if self.pending or any(raw not in (None, b'') for raw in list(self.queue.queue)):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unconsumed private reply bytes/frames')
        result = {'process': self.observation.read(),
                  'threads': [{'name': t.name, 'nativeId': t.native_id, 'joined': True} for t in self.threads]}
        if result['process']['exitCodeUnsigned'] != 0:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private inspection child failed')
        self.logs.append('manager', self.prefix + '/transport-closure.json', encoded(result))
        return result

    def close(self) -> None:
        self.stop.set()
        for thread in self.threads:
            cancel_owned_io(thread)
        for stream in (self.child.stdin, self.child.stdout, self.child.stderr):
            if stream is not None and not stream.closed:
                stream.close()
        for thread in self.threads:
            thread.join(timeout=max(0, self.deadline.end - time.monotonic()))
        self.held.close()
        if any(t.is_alive() for t in self.threads):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private transport thread remains live')

    def __enter__(self) -> OwnedExchange:
        return self

    def __exit__(self, *_args) -> None:
        self.close()
