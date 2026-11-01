"""One owner tuple and original-clock deadlines for the private stdio bridge."""
from __future__ import annotations

from dataclasses import dataclass
import math
import os
import select
import time
from typing import Callable

from tools.cfd.contracts import ContractError, Record, closed, encoded, strict_json


@dataclass(frozen=True, slots=True)
class Owner:
    job_id: str
    run_id: str
    generation: int
    nonce: str

    def frame(self) -> Record:
        return {'jobId': self.job_id, 'runId': self.run_id, 'generation': self.generation, 'nonce': self.nonce}

    def require(self, frame: Record) -> None:
        if any(frame.get(k) != v for k, v in self.frame().items()):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Stale or cross-run private control frame')


@dataclass(frozen=True, slots=True)
class Deadline:
    end: float
    reserve: float

    def __post_init__(self) -> None:
        if any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 for v in (self.end, self.reserve)):
            raise ContractError('InvalidType', '', 'Finite nonnegative absolute deadline/reserve required')

    def remaining(self, now: float) -> float:
        if not math.isfinite(now) or now >= self.end:
            raise ContractError('BlockBudgetExceeded', '', 'Original deadline exhausted')
        return self.end - now

    def solver(self, now: float, wall: float) -> float:
        self.remaining(now + self.reserve)
        if not 0 < wall <= 1800:
            raise ContractError('InvalidType', '', 'Finite solver wall required')
        return min(now + wall, self.end - self.reserve)

    def cancel(self, first_request: float, grace: float) -> Deadline:
        if not 0 < grace <= 5:
            raise ContractError('InvalidType', '', 'Cancellation grace outside frozen cap')
        return Deadline(min(self.end, first_request + grace), 0)


def guest_deadline(sample: Record, host: Deadline, timing: tuple[float, float, float]) -> Deadline:
    """H0/H1 bracket G0; transfer/ACK time is consumed rather than reopened."""
    h0, h1, error = timing
    g0 = sample['guestMonotonic_s']
    if (any(type(v) not in (int, float) or not math.isfinite(v) for v in (h0, h1, error, g0))
            or h1 < h0 or error < 0):
        raise ContractError('InvalidType', '', 'Invalid clock sample/error bound')
    remaining = host.remaining(h1)
    end = g0 + remaining - error
    if end <= g0 + host.reserve:
        raise ContractError('BlockBudgetExceeded', '', 'No native work remains after original stop/seal reserve')
    return Deadline(end, host.reserve)


class FdChannel:
    """Bounded Linux private pipes. The caller owns and closes both FDs."""
    def __init__(self, read_fd: int, write_fd: int, deadline: Deadline):
        self.read_fd, self.write_fd, self.deadline = read_fd, write_fd, deadline
        self.pending = b''
        self.max_bytes = 4096
        self.interrupted: Callable[[], bool] = lambda: False

    def receive(self) -> Record:
        while b'\n' not in self.pending:
            if self.interrupted():
                raise ContractError('Cancelled', '', 'Private control reader stopped')
            remaining = self.deadline.remaining(time.monotonic())
            if not select.select([self.read_fd], [], [], min(.05, remaining))[0]:
                continue
            raw = os.read(self.read_fd, self.max_bytes + 1 - len(self.pending))
            if not raw or len(self.pending) + len(raw) > self.max_bytes:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private frame EOF/overflow')
            self.pending += raw
        raw, self.pending = self.pending.split(b'\n', 1)
        return strict_json(raw)

    def send(self, value: Record) -> None:
        raw = encoded(value)
        if len(raw) > self.max_bytes:
            raise ContractError('InvalidType', '', 'Private frame exceeds fixed bound')
        while raw:
            remaining = self.deadline.remaining(time.monotonic())
            if not select.select([], [self.write_fd], [], remaining)[1]:
                raise ContractError('BlockBudgetExceeded', '', 'Private frame write exhausted original deadline')
            count = os.write(self.write_fd, raw)
            if count <= 0:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private frame short write')
            raw = raw[count:]


class ReadyGate:
    """Mutable one-shot HELLO/ready/solver state, never a new owner or clock."""
    def __init__(self, owner: Owner, deadline: Deadline):
        self.owner, self.deadline = owner, deadline
        self.ready = False
        self.hello = False
        self.solver_reserved = False
        self.cancel_deadline: Deadline | None = None
        self.credential: tuple[int, int] | None = None

    def accept_hello(self, frame: Record, observed: Record) -> None:
        closed(frame, 'event jobId runId generation nonce unitInvocationId pid startTicks uid gid')
        self.owner.require(frame)
        if (self.hello or frame['event'] != 'HELLO' or observed['DynamicUser'] != 'yes'
                or observed['uid'] in (0, 1000) or observed['uid'] != observed['gid']
                or any(frame[k] != observed[k] for k in ('pid', 'startTicks', 'uid', 'gid', 'unitInvocationId'))):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'HELLO differs from actual fresh manager/kernel identity')
        self.hello = True
        self.credential = (observed['uid'], observed['gid'])

    def ownership_ready(self, handover: Record, now: float) -> Record:
        self.deadline.remaining(now + self.deadline.reserve)
        if (not self.hello or self.ready or handover['beforeOwner'] != 0 or handover['afterMode'] != 0o700
                or (handover.get('afterOwner'), handover.get('afterGid')) != self.credential):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Fresh single-root handover missing or replayed')
        self.ready = True
        return {'action': 'ownership_ready', **self.owner.frame(), 'guestDeadline_s': self.deadline.end, 'root': handover}

    def reserve_solver(self, now: float, wall: float, persist: Callable[[Record], None]) -> Record:
        if not self.ready or self.solver_reserved or self.cancel_deadline is not None:
            raise ContractError('SolverBudgetExceeded', '', 'No ready unused uncancelled solver slot')
        event = {'event': 'solver_slot_reserved', **self.owner.frame(), 'guestStart_s': now,
                 'guestDeadline_s': self.deadline.solver(now, wall), 'solverCalls': 1}
        persist(event)
        self.solver_reserved = True
        return event

    def accept_solver_ack(self, frame: Record, reserved: Record, now: float) -> float:
        closed(frame, 'action jobId runId generation nonce guestDeadline_s')
        self.owner.require(frame)
        end = frame['guestDeadline_s']
        if (frame['action'] != 'solver_deadline_ack' or not self.solver_reserved or self.cancel_deadline is not None
                or type(end) not in (int, float) or not math.isfinite(end) or not now < end <= reserved['guestDeadline_s']):
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Late, missing or extended original solver ACK')
        return end
