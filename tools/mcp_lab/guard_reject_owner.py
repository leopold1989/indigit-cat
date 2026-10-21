from __future__ import annotations

import select
import socket
import time
from contextlib import contextmanager
from typing import TYPE_CHECKING

import h11
import pywintypes

from .errors import LabError
from .guard_forward import RejectionHandler
from .guard_http import already_read, deadline_check
from .guard_identity import verify_pid
from .guard_scan import EarlyScan
from .guard_wire import digest

if TYPE_CHECKING:
    from .guard_server import Guard


def rejection_handler(guard: Guard, connection: socket.socket) -> RejectionHandler:
    publishing, last_slot_check = False, 0.0

    def latch() -> None:
        guard.capture_pending.set()
        guard.failed.set()

    def check() -> None:
        nonlocal last_slot_check
        if not guard.failed.is_set() or guard.closed.is_set():
            raise LabError('cancelled', 'reject capture unavailable after shutdown')
        deadline_check(guard.config.deadline)
        if not publishing and time.monotonic() - last_slot_check >= .05:
            guard.config.slot.check()
            last_slot_check = time.monotonic()
        if select.select([connection], [], [], 0)[0]:
            raise LabError('cancelled', 'native disconnected or pipelined during reject cleanup')

    @contextmanager
    def authority(publication):
        nonlocal publishing
        with guard.config.slot.rejected_capture(publication) as identity:
            publishing = True
            try:
                yield identity
            finally:
                publishing = False

    def closed(scanner: EarlyScan, protocol: h11.Connection) -> None:
        first = scanner.failure
        guard.receipt.setdefault('error', {'code': first.code, 'message': first.message})
        if first.diagnostic is not None:
            guard.receipt['error'].setdefault('validation', first.diagnostic)
        try:
            check()
            verify_pid(guard.native.identity['pid'], guard.native)
            guard.config.slot.check()
            eof = already_read(protocol, scanner.remember, check)
            guard.receipt.update(inboundReadBytes=len(scanner.raw), inboundReadSha256=digest(bytes(scanner.raw)))
            if not guard.receipt.get('rejectedCaptureTransportEligible'):
                raise LabError('isolation_failed', 'rejected_capture_transport_ineligible')
            scanner.capture(check=check, binding=lambda: {}, eof_observed=eof, authority=authority)
        except (LabError, OSError, h11.ProtocolError, pywintypes.error) as error:
            guard.receipt['rejectedCapture'] = {'policyVersion': 'rejected-capture-1', 'status': 'suppressed',
                'reason': error.code if isinstance(error, LabError) else 'transport_or_identity_unknown',
                'completeOriginalPublished': False}
        finally:
            guard.capture_pending.clear()

    return RejectionHandler(latch, closed)
