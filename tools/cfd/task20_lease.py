"""Finite native lease reader, solver ACK and explicit joined teardown."""
from __future__ import annotations

import queue
import threading
import time
from typing import Callable

from tools.cfd.contracts import ContractError, Record, closed
from tools.cfd.task20_protocol import FdChannel
from tools.cfd.task20_storage import NativeSession


class NativeLease:
    """Mutable original-owner control state; no new stage after lease loss."""
    def __init__(self, value: Record, binding: Record, session: NativeSession):
        self.value, self.binding, self.session = value, binding, session
        self.channel = FdChannel(0, 1, session.deadline)
        self.stopped = threading.Event()
        self.channel.interrupted = self.stopped.is_set
        self.last = time.monotonic()
        self.cancel = False
        self.failure: ContractError | OSError | None = None
        self.acks: queue.Queue[Record] = queue.Queue(maxsize=1)
        self.record: Callable[[Record], None] | None = None
        self.thread = threading.Thread(target=self._read, name='task20-native-lease', daemon=False)

    def __enter__(self) -> NativeLease:
        self.thread.start()
        return self

    def _read(self) -> None:
        try:
            while not self.stopped.is_set():
                frame = self.channel.receive()
                self.session.gate.owner.require(frame)
                match frame.get('action'):
                    case 'solver_deadline_ack':
                        closed(frame, 'action jobId runId generation nonce guestDeadline_s')
                        self.acks.put_nowait(frame)
                    case 'lease':
                        closed(frame, 'action jobId runId generation nonce')
                        self.last = time.monotonic()
                    case 'cancel':
                        closed(frame, 'action jobId runId generation nonce')
                        self.cancel = True
                        if self.session.gate.cancel_deadline is None:
                            self.session.gate.cancel_deadline = self.session.deadline.cancel(time.monotonic(), self.value['budget']['cancelGrace_s'])
                    case 'cancel_deadline':
                        closed(frame, 'action jobId runId generation nonce guestDeadline_s')
                        from tools.cfd.task20_protocol import Deadline
                        proposed = Deadline(frame['guestDeadline_s'], 0)
                        old = self.session.gate.cancel_deadline or self.session.deadline
                        self.session.gate.cancel_deadline = Deadline(min(old.end, proposed.end), 0)
                        self.cancel = True
                    case unsupported:
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unknown original-owner control action: ' + str(unsupported))
        except (ContractError, OSError) as exc:
            if not self.stopped.is_set():
                self.failure = exc
        except queue.Full:
            self.failure = ContractError('OwnershipOrRecoveryUnknown', '', 'Replayed solver deadline ACK')

    def valid(self) -> bool:
        return not self.stopped.is_set() and self.failure is None and time.monotonic() - self.last < self.binding['lease_s']

    def authorize_solver(self, timing: Record) -> float:
        if self.record is None or not self.valid():
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native persistent slot/lease unavailable')
        reserved = self.session.gate.reserve_solver(timing['guestStart_s'], self.value['budget']['solverWall_s'], self.record)
        remaining = min(self.session.deadline.remaining(time.monotonic()), self.binding['lease_s'])
        try:
            ack = self.acks.get(timeout=remaining)
        except queue.Empty as exc:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'No original manager solver-deadline ACK') from exc
        return self.session.gate.accept_solver_ack(ack, reserved, time.monotonic())

    def close(self) -> None:
        self.stopped.set()
        remaining = max(0, self.session.deadline.end - time.monotonic())
        self.thread.join(timeout=remaining)
        if self.thread.is_alive():
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native lease thread did not exit within original deadline')

    def __exit__(self, *_args) -> None:
        self.close()
