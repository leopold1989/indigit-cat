"""Finite native lease reader, solver ACK and explicit joined teardown."""
from __future__ import annotations

import queue
import select
import threading
import time
from typing import Callable

from tools.cfd.contracts import ContractError, Record, closed
from tools.cfd.contracts import digest
from tools.cfd.task20_native_protocol import native_log_ack, native_log_identity
from tools.cfd.task20_protocol import Deadline
from tools.cfd.task20_storage import NativeSession


class NativeLease:
    """Mutable original-owner control state; no new stage after lease loss."""
    def __init__(self, value: Record, binding: Record, session: NativeSession):
        self.value, self.binding, self.session = value, binding, session
        self.channel = session.control
        self.stopped = threading.Event()
        self.channel.interrupted = self.stopped.is_set
        self.control_changed = threading.Event()
        self.last = time.monotonic()
        self.cancel = False
        self.failure: ContractError | OSError | None = None
        self.acks: queue.Queue[Record] = queue.Queue(maxsize=1)
        self.solver_ack_received = False
        self.log_acks: queue.Queue[Record] = queue.Queue(maxsize=1)
        self.log_lock = threading.Lock()
        self.log_sequence = 0
        self.log_pending: Record | None = None
        self.log_ack_received = False
        self.log_usable = True
        self.record: Callable[[Record], None] | None = None
        self.send_precharge: Callable[[Record], None] | None = None
        self.solver_reservation_in_progress = False
        self.thread = threading.Thread(target=self._read, name='task20-native-lease', daemon=False)

    def __enter__(self) -> NativeLease:
        self.start()
        return self

    def start(self) -> None:
        if self.stopped.is_set():
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Closed native lease cannot be started')
        try:
            self.thread.start()
        except RuntimeError as exc:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Cannot start native lease reader') from exc

    def poll_before_start(self) -> None:
        if self.stopped.is_set() or self.thread.ident is not None:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native lease preflight is no longer available')
        original = self.channel.deadline
        try:
            while self.channel.pending or select.select([self.channel.read_fd], [], [], 0)[0]:
                limit = Deadline(min(original.end, self.last + self.binding['lease_s']), 0)
                self.channel.deadline = limit
                limit.remaining(time.monotonic())
                self._accept(self.channel.receive())
                if self.cancel:
                    raise ContractError('Cancelled', '', 'Cancellation observed before native preparation')
        except ContractError as exc:
            if exc.code == 'BlockBudgetExceeded' and time.monotonic() < original.end:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Initial native control frame exceeded its lease') from exc
            raise
        finally:
            self.channel.deadline = original
        now = time.monotonic()
        self.session.deadline.remaining(now)
        if now >= self.last + self.binding['lease_s']:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native lease expired before confinement')

    def _accept(self, frame: Record) -> None:
        self.session.gate.owner.require(frame)
        match frame.get('action'):
            case 'solver_deadline_ack':
                closed(frame, 'action jobId runId generation nonce guestDeadline_s')
                if not self.session.gate.solver_reserved and not self.solver_reservation_in_progress:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Solver acknowledgement preceded its reserved slot')
                if self.solver_ack_received:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Replayed solver deadline ACK')
                self.acks.put_nowait(frame)
                self.solver_ack_received = True
            case 'native_log_precharge_ack':
                closed(frame, 'action jobId runId generation nonce sequence stream bytes sha256')
                with self.log_lock:
                    if (not self.log_usable or self.log_pending is None or self.log_ack_received
                            or frame != self.log_pending
                            or type(frame['sequence']) is not int or type(frame['bytes']) is not int):
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log acknowledgement differs or was replayed')
                    self.log_acks.put_nowait(frame)
                    self.log_ack_received = True
            case 'lease':
                closed(frame, 'action jobId runId generation nonce')
                now = time.monotonic()
                self.session.deadline.remaining(now)
                if self.cancel or self.session.gate.cancel_deadline is not None:
                    raise ContractError('Cancelled', '', 'Cancelled native lease cannot be renewed')
                if now >= self.last + self.binding['lease_s']:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Expired native lease cannot be renewed')
                self.last = now
            case 'cancel':
                closed(frame, 'action jobId runId generation nonce')
                self.cancel = True
                if self.session.gate.cancel_deadline is None:
                    self.session.gate.cancel_deadline = self.session.deadline.cancel(time.monotonic(), self.value['budget']['cancelGrace_s'])
            case 'cancel_deadline':
                closed(frame, 'action jobId runId generation nonce guestDeadline_s')
                proposed = Deadline(frame['guestDeadline_s'], 0)
                old = self.session.gate.cancel_deadline or self.session.deadline
                self.session.gate.cancel_deadline = Deadline(min(old.end, proposed.end), 0)
                self.cancel = True
            case unsupported:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unknown original-owner control action: ' + str(unsupported))
        self.control_changed.set()

    def _read(self) -> None:
        try:
            while not self.stopped.is_set():
                self._accept(self.channel.receive())
        except (ContractError, OSError) as exc:
            if not self.stopped.is_set():
                self.failure = exc
        except queue.Full:
            self.failure = ContractError('OwnershipOrRecoveryUnknown', '', 'Replayed original owner acknowledgement')
        finally:
            self.control_changed.set()

    def valid(self) -> bool:
        return (self.thread.is_alive() and not self.stopped.is_set() and not self.cancel and self.failure is None
                and self.session.gate.cancel_deadline is None
                and time.monotonic() < min(self.session.deadline.end, self.last + self.binding['lease_s']))

    def authorize_solver(self, timing: Record) -> float:
        if self.record is None or not self.valid():
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native persistent slot/lease unavailable')
        self.solver_reservation_in_progress = True
        try:
            reserved = self.session.gate.reserve_solver(timing['guestStart_s'], self.value['budget']['solverWall_s'], self.record)
        finally:
            self.solver_reservation_in_progress = False
        ack_end = min(self.session.deadline.end, reserved['guestDeadline_s'],
                      time.monotonic() + self.binding['lease_s'])

        def remaining_before_ack(end: float) -> float:
            now = time.monotonic()
            self.session.deadline.remaining(now)
            if self.cancel or self.session.gate.cancel_deadline is not None:
                raise ContractError('Cancelled', '', 'Cancellation observed before solver authorization')
            if not self.valid():
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native lease lost before solver authorization')
            remaining = min(end, self.last + self.binding['lease_s']) - time.monotonic()
            if remaining <= 0:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'No original manager solver-deadline ACK')
            return remaining

        while True:
            self.control_changed.clear()
            remaining = remaining_before_ack(ack_end)
            try:
                ack = self.acks.get_nowait()
            except queue.Empty:
                self.control_changed.wait(remaining)
                continue
            remaining_before_ack(ack_end)
            accepted = self.session.gate.accept_solver_ack(ack, reserved, time.monotonic())
            remaining_before_ack(min(ack_end, accepted))
            return accepted

    def precharge_log(self, stream: str, raw: bytes) -> None:
        if self.send_precharge is None or not self.valid() or type(raw) is not bytes:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log journal or lease unavailable')
        with self.log_lock:
            if not self.log_usable or self.log_pending is not None:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log precharge remains unresolved')
            event = {'event': 'log_precharge', **self.session.gate.owner.frame(),
                     'sequence': self.log_sequence + 1, 'stream': stream,
                     'bytes': len(raw), 'sha256': digest(raw)}
            stage = stream.split('.', 1)[0] if type(stream) is str else ''
            identity = native_log_identity(event, self.session.gate.owner, self.log_sequence + 1, stage)
            expected = native_log_ack(self.session.gate.owner, identity)
            self.log_pending = expected
            self.log_ack_received = False
        ack_end = min(self.session.deadline.end, time.monotonic() + self.binding['lease_s'])
        complete = False
        try:
            self.send_precharge(event)
            while True:
                self.control_changed.clear()
                now = time.monotonic()
                self.session.deadline.remaining(now)
                if self.cancel or self.session.gate.cancel_deadline is not None:
                    raise ContractError('Cancelled', '', 'Cancellation observed before native log acknowledgement')
                if not self.valid():
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native lease lost before log acknowledgement')
                remaining = min(ack_end, self.last + self.binding['lease_s']) - time.monotonic()
                if remaining <= 0:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'No original native log precharge ACK')
                try:
                    ack = self.log_acks.get_nowait()
                except queue.Empty:
                    self.control_changed.wait(remaining)
                    continue
                now = time.monotonic()
                self.session.deadline.remaining(now)
                if (self.cancel or self.session.gate.cancel_deadline is not None):
                    raise ContractError('Cancelled', '', 'Cancellation observed before native log commit')
                if not self.valid() or now >= min(ack_end, self.last + self.binding['lease_s']):
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log acknowledgement exceeded its original boundary')
                with self.log_lock:
                    if ack != expected or self.log_pending != expected or not self.log_ack_received:
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native log acknowledgement identity changed')
                    self.log_sequence += 1
                    self.log_pending = None
                    self.log_ack_received = False
                complete = True
                return
        finally:
            if not complete:
                with self.log_lock:
                    self.log_usable = False

    def close(self) -> None:
        self.stopped.set()
        self.control_changed.set()
        if self.thread.ident is None:
            return
        remaining = max(0, self.session.deadline.end - time.monotonic())
        self.thread.join(timeout=remaining)
        if self.thread.is_alive():
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native lease thread did not exit within original deadline')

    def __exit__(self, *_args) -> None:
        self.close()
