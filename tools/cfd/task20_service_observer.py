"""Long-lived service-side owner of the Task20 observer boundary.

This is the missing *service actor* seam around ``ObserverContext``.  It does
not expose raw HTTP/MCP authority and it never accepts JSON as a capability:
a request only selects one observed job/action, while the retained
``ObserverContext`` owns the real Windows child handle, parent observation and
kernel accounting.

The full production acceptance still requires the later HTTP/MCP transport and
native all-actor coverage; this module deliberately reports that boundary as
unverified rather than inventing a successful runtime result.
"""
from __future__ import annotations

from pathlib import Path
import threading
import time

from tools.cfd.contracts import ContractError, Record
from tools.cfd.task20_observer import ObserverContext


class ServiceObserver:
    """Single-active-operation service adapter with parent retention."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._active: ObserverContext | None = None
        self._completed: list[ObserverContext] = []
        self._starting = False
        self._observing = False
        self._abort_requested = False
        self._abort_started_s: float | None = None
        self._closed = False
        self._last_error: ContractError | None = None

    def __reduce__(self):
        raise ContractError('RuntimeBlocked', '', 'Live service observer cannot be serialized')

    def __copy__(self):
        raise ContractError('RuntimeBlocked', '', 'Live service observer cannot be copied')

    def _require_open(self) -> None:
        if self._closed:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original service observer is closed')

    def _finish_close(self) -> None:
        if self._closed and not self._starting and not self._observing and self._active is None:
            while self._completed:
                self._completed[-1].close()
                self._completed.pop()

    def start(self, job_path: Path, action: str, *, request_id: int,
              parent: ObserverContext | None = None) -> Record:
        """Launch and bind exactly one pre-existing service-owned observation."""
        with self._lock:
            self._require_open()
            if self._starting or self._observing or self._active is not None:
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                                    'A service observation is already active')
            if type(request_id) is not int or request_id <= 0:
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                                    'Positive integer service request identity required')
            selected_parent = parent if parent is not None else self.last_verified_parent()
            self._starting = True
            self._abort_requested = False
            self._abort_started_s = None
        context: ObserverContext | None = None
        try:
            context = ObserverContext(Path(job_path), action, parent=selected_parent)
            with self._lock:
                if self._abort_requested or self._closed:
                    raise ContractError('OwnershipOrRecoveryUnknown', '',
                                        'Service observation was aborted during startup')
                self._active = context
            context.bind(request_id)
            with self._lock:
                if self._abort_requested or self._closed:
                    raise ContractError('OwnershipOrRecoveryUnknown', '',
                                        'Service observation was aborted during binding')
                result = {
                    'requestId': request_id,
                    'runId': context.value['runId'],
                    'jobId': context.value['jobId'],
                    'generation': context.value['generation'],
                    'action': action,
                    'parentRunId': selected_parent.value['runId'] if selected_parent is not None else None,
                    'observerBoundary': 'service-owned live ObserverContext; no JSON authority',
                }
                self._starting = False
                return result
        except BaseException as exc:
            with self._lock:
                try:
                    aborted = self._abort_requested or self._closed
                    error = ContractError('OwnershipOrRecoveryUnknown', '',
                                          'Service observation aborted; native cleanup is unconfirmed')
                    self._last_error = error if aborted else (
                        exc if isinstance(exc, ContractError) else ContractError(
                            'OwnershipOrRecoveryUnknown', '', 'Original service observation startup failed'))
                    if context is not None:
                        try:
                            if aborted and self._active is not context:
                                context.request_abort(self._abort_started_s)
                            context.close()
                        except BaseException:
                            self._active = context
                            raise
                        if self._active is context:
                            self._active = None
                finally:
                    self._starting = False
                self._finish_close()
            if aborted and isinstance(exc, Exception):
                raise error from exc
            raise

    def observe(self) -> Record:
        """Consume the one active observation and retain it as a possible parent."""
        with self._lock:
            self._require_open()
            context = self._active
            if context is None or self._starting or self._observing or self._abort_requested:
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                                    'No unconsumed service observation is ready')
            self._observing = True
        try:
            result = context.observe()
        except BaseException as exc:
            with self._lock:
                aborted = self._abort_requested or self._closed
                error = ContractError('OwnershipOrRecoveryUnknown', '',
                                      'Service observation aborted; native cleanup is unconfirmed')
                self._last_error = error if aborted else (
                    exc if isinstance(exc, ContractError) else ContractError(
                        'OwnershipOrRecoveryUnknown', '', 'Original service observation failed'))
                self._observing = False
                context.close()
                self._active = None
                self._finish_close()
            if aborted and isinstance(exc, Exception):
                raise error from exc
            raise
        with self._lock:
            self._observing = False
            if self._abort_requested or self._closed:
                error = ContractError('OwnershipOrRecoveryUnknown', '',
                                      'Service observation aborted; native cleanup is unconfirmed')
                self._last_error = error
                context.close()
                self._active = None
                self._finish_close()
                raise error
            self._completed.append(context)
            self._active = None
            return result

    def last_verified_parent(self) -> ObserverContext | None:
        with self._lock:
            if self._closed:
                return None
            for context in reversed(self._completed):
                if not getattr(context, '_closed', False):
                    return context
            return None

    def status(self) -> Record:
        with self._lock:
            active = self._active
            return {
                'closed': self._closed,
                'activeRequestId': getattr(active, 'request_id', None),
                'activeRunId': active.value['runId'] if active is not None else None,
                'operationStarting': self._starting,
                'observationInProgress': self._observing,
                'abortRequested': self._abort_requested,
                'completedObservations': len(self._completed),
                'lastError': str(self._last_error) if self._last_error is not None else None,
                'httpMcpTransportIntegrated': False,
                'nativeAllActorCoverage': False,
            }

    def abort(self) -> None:
        """Request closure; this does not prove native cleanup."""
        with self._lock:
            context = self._active
            if context is None and not self._starting:
                return
            if not self._abort_requested:
                self._abort_started_s = time.monotonic()
            self._abort_requested = True
            self._last_error = ContractError(
                'OwnershipOrRecoveryUnknown', '', 'Service observation aborted; native cleanup is unconfirmed')
            if context is not None:
                context.request_abort(self._abort_started_s)
                if not self._starting and not self._observing:
                    context.close()
                    self._active = None

    def close(self) -> None:
        with self._lock:
            if self._closed and self._active is None and not self._completed:
                return
            self._closed = True
            self.abort()
            self._finish_close()
