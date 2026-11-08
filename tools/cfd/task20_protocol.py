"""One owner tuple and original-clock deadlines for the private stdio bridge."""
from __future__ import annotations

from dataclasses import dataclass
import math
import os
import select
import threading
import time
import re
import uuid
from typing import Callable, Final

from tools.cfd.contracts import ContractError, Record, closed, encoded, strict_json


MAX_SAFE_INTEGER: Final = 9007199254740991
PIPE_WRITE_BYTES: Final = getattr(select, 'PIPE_BUF', 512)


@dataclass(frozen=True, slots=True)
class Owner:
    job_id: str
    run_id: str
    generation: int
    nonce: str

    def __post_init__(self) -> None:
        if type(self.generation) is not int or not 0 <= self.generation <= MAX_SAFE_INTEGER:
            raise ContractError('InvalidType', '/generation', 'Bounded integer owner generation required')

    def frame(self) -> Record:
        return {'jobId': self.job_id, 'runId': self.run_id, 'generation': self.generation, 'nonce': self.nonce}

    def matches(self, frame: Record) -> bool:
        return all(type(frame.get(k)) is type(v) and frame.get(k) == v for k, v in self.frame().items())

    def require(self, frame: Record) -> None:
        if not self.matches(frame):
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


class TighteningDeadline:
    """Share one original end that cancellation may only shorten."""
    def __init__(self, original: Deadline) -> None:
        self._original = original
        self._current = original
        self._lock = threading.Lock()

    @property
    def original(self) -> Deadline:
        return self._original

    @property
    def end(self) -> float:
        with self._lock:
            return self._current.end

    def shorten(self, deadline: Deadline) -> None:
        with self._lock:
            if deadline.end < self._current.end:
                self._current = deadline

    def remaining(self, now: float) -> float:
        with self._lock:
            return self._current.remaining(max(now, time.monotonic()))


DeadlineGuard = Deadline | TighteningDeadline


def conservative_guest_end(guest_sample: float, host_end: float, host_received: float,
                           clock_error: float) -> float:
    if (any(type(value) not in (int, float) or not math.isfinite(value)
            for value in (guest_sample, host_end, host_received, clock_error))
            or clock_error < 0):
        raise ContractError('InvalidType', '', 'Finite original clock endpoints and error bound required')
    if host_end <= host_received:
        raise ContractError('BlockBudgetExceeded', '', 'Original host deadline exhausted before clock transfer')
    remaining = math.nextafter(host_end - host_received, -math.inf)
    translated = math.nextafter(guest_sample + remaining, -math.inf)
    translated = math.nextafter(translated - clock_error, -math.inf)
    if not math.isfinite(translated):
        raise ContractError('InvalidType', '', 'Clock transfer cannot produce a finite deadline')
    return translated


def guest_deadline(sample: Record, host: Deadline, timing: tuple[float, float, float]) -> Deadline:
    """H0/H1 bracket G0; transfer/ACK time is consumed rather than reopened."""
    h0, h1, error = timing
    g0 = sample['guestMonotonic_s']
    if (any(type(v) not in (int, float) or not math.isfinite(v) for v in (h0, h1, error, g0))
            or h1 < h0 or error < 0):
        raise ContractError('InvalidType', '', 'Invalid clock sample/error bound')
    host.remaining(h1)
    end = conservative_guest_end(g0, host.end, h1, error)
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
        while True:
            if self.interrupted():
                raise ContractError('Cancelled', '', 'Private control reader stopped')
            remaining = self.deadline.remaining(time.monotonic())
            if b'\n' in self.pending:
                raw, pending = self.pending.split(b'\n', 1)
                frame = strict_json(raw)
                if self.interrupted():
                    raise ContractError('Cancelled', '', 'Private control reader stopped')
                self.deadline.remaining(time.monotonic())
                self.pending = pending
                return frame
            if not select.select([self.read_fd], [], [], min(.05, remaining))[0]:
                continue
            raw = os.read(self.read_fd, self.max_bytes + 1 - len(self.pending))
            if not raw or len(self.pending) + len(raw) > self.max_bytes:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private frame EOF/overflow')
            self.pending += raw

    def send(self, value: Record, *, pulse: Callable[[], None] | None = None) -> None:
        raw = encoded(value)
        if len(raw) > self.max_bytes:
            raise ContractError('InvalidType', '', 'Private frame exceeds fixed bound')
        def check() -> float:
            if pulse is not None:
                pulse()
            return self.deadline.remaining(time.monotonic())

        while raw:
            remaining = check()
            interval = min(.05, remaining) if pulse is not None else remaining
            if not select.select([], [self.write_fd], [], interval)[1]:
                check()
                if pulse is not None:
                    continue
                raise ContractError('BlockBudgetExceeded', '', 'Private frame write exhausted original deadline')
            check()
            # POSIX guarantees at least 512 bytes; Windows fixtures lack PIPE_BUF.
            count = os.write(self.write_fd, raw[:PIPE_WRITE_BYTES])
            if count <= 0:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'Private frame short write')
            # A late write may already have reached the peer even though it fails here.
            check()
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
                or any(type(frame[k]) is not type(observed[k]) or frame[k] != observed[k]
                       for k in ('pid', 'startTicks', 'uid', 'gid', 'unitInvocationId'))):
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


SEAL_BINDINGS = 'requestSha256 bindingSha256 approvalSha256 policySnapshotHash inputInventoryHash sourceManifestSha256 rootBindingSha256'
READER_FIELDS = 'bootId pid startTicks uid gid sessionId pgid cgroupPath cgroupInode timeNamespaceInode'


def inspector_cgroup_path(run_id: str) -> str:
    try:
        if type(run_id) is not str:
            raise ValueError('run identity must be text')
        parsed = uuid.UUID(run_id)
        if str(parsed) != run_id:
            raise ValueError('run identity must be canonical')
    except (ValueError, AttributeError) as exc:
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original inspector run identity is malformed') from exc
    nonce = parsed.hex
    return f'/sys/fs/cgroup/cfdr2{nonce}.slice/cfdinspect{nonce}.service'


def check_inspector_identity(run_id: str, candidate: Record, original_clock: Record) -> Record:
    """Match reported inspector data; the owned endpoint remains a separate proof."""
    identity = closed(candidate, READER_FIELDS)
    for key in ('pid', 'startTicks', 'sessionId', 'pgid', 'cgroupInode', 'timeNamespaceInode'):
        if type(identity[key]) is not int or identity[key] <= 0:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Actual reader identity required')
    if (type(identity['uid']) is not int or identity['uid'] != 0
            or type(identity['gid']) is not int or identity['gid'] < 0
            or type(identity['bootId']) is not str or not identity['bootId']
            or identity['cgroupPath'] != inspector_cgroup_path(run_id)
            or any(type(identity[k]) is not type(original_clock[k]) or identity[k] != original_clock[k]
                   for k in ('bootId', 'timeNamespaceInode'))):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Inspector credentials, cgroup or original clock differ')
    return identity


def seal_request(owner: Owner, bindings: Record, operation_id: str, sequence: int, challenge: str) -> Record:
    """Build closed correlation data. This function grants no authority."""
    closed(bindings, SEAL_BINDINGS)
    if any(not isinstance(v, str) or re.fullmatch('[0-9a-f]{64}', v) is None for v in bindings.values()):
        raise ContractError('InvalidType', '', 'Exact original seal binding hashes required')
    try:
        valid = all(str(uuid.UUID(v)) == v for v in (operation_id, challenge))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ContractError('InvalidType', '', 'Canonical operation/challenge UUID required') from exc
    if not valid or type(sequence) is not int or not 0 < sequence <= MAX_SAFE_INTEGER:
        raise ContractError('InvalidType', '', 'Canonical operation and positive bounded sequence required')
    return {'action': 'seal_authority_check', **owner.frame(), 'operationId': operation_id,
            'sequence': sequence, 'challenge': challenge, **bindings}


def check_seal_reply(request: Record, reply: Record, original_clock: Record) -> Record:
    """Data matcher only. Caller must independently own the admitted live channel."""
    common = 'jobId runId generation nonce operationId sequence challenge ' + SEAL_BINDINGS
    closed(request, 'action ' + common)
    closed(reply, 'event ' + common + ' authority readerIdentity')
    if request['action'] != 'seal_authority_check' or reply['event'] != 'seal_authority_checked':
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Wrong private seal action/event')
    if any(reply[k] != request[k] or type(reply[k]) is not type(request[k]) for k in common.split()):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Wrong/replayed seal operation or original binding')
    check_inspector_identity(request['runId'], reply['readerIdentity'], original_clock)
    proof = closed(reply['authority'], 'configId registrySha256 entryIndex jobId runId generation bindingSha256 approvalSha256 evidence')
    if (any(type(proof[k]) is not type(request[k]) or proof[k] != request[k]
            for k in ('jobId', 'runId', 'generation', 'bindingSha256', 'approvalSha256'))
            or not isinstance(proof['configId'], str) or not proof['configId']
            or type(proof['entryIndex']) is not int or proof['entryIndex'] < 0
            or not isinstance(proof['registrySha256'], str)
            or re.fullmatch('[0-9a-f]{64}', proof['registrySha256']) is None
            or not isinstance(proof['evidence'], list)):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Native registration data differs from admitted job')
    return reply


def check_observer_bind(frame: Record, owner: Owner, wall_s: int, now: float) -> Deadline:
    """Parse original Windows clock data; inherited endpoint provenance is separate."""
    closed(frame, 'action jobId runId generation nonce requestId hostStarted_s hostDeadline_s')
    owner.require(frame)
    start, end = frame['hostStarted_s'], frame['hostDeadline_s']
    if (frame['action'] != 'observer_bind' or type(frame['requestId']) is not int or frame['requestId'] <= 0
            or type(wall_s) is not int or not 0 < wall_s <= 7200
            or any(type(v) not in (int, float) or not math.isfinite(v) for v in (start, end, now))
            or not 0 <= start <= now < end <= start + wall_s):
        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Observer cannot reopen or extend original host deadline')
    return Deadline(end, 0)
