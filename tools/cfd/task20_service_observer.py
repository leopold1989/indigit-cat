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

from tools.cfd.contracts import ContractError, Record
from tools.cfd.task20_observer import ObserverContext


class ServiceObserver:
    """Single-active-operation service adapter with parent retention."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._active: ObserverContext | None = None
        self._completed: list[ObserverContext] = []
        self._closed = False
        self._last_error: ContractError | None = None

    def __reduce__(self):
        raise ContractError('RuntimeBlocked', '', 'Live service observer cannot be serialized')

    def __copy__(self):
        raise ContractError('RuntimeBlocked', '', 'Live service observer cannot be copied')

    def _require_open(self) -> None:
        if self._closed:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original service observer is closed')

    def start(self, job_path: Path, action: str, *, request_id: int,
              parent: ObserverContext | None = None) -> Record:
        """Launch and bind exactly one pre-existing service-owned observation."""
        with self._lock:
            self._require_open()
            if self._active is not None:
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                                    'A service observation is already active')
            if type(request_id) is not int or request_id <= 0:
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                                    'Positive integer service request identity required')
            selected_parent = parent if parent is not None else self.last_verified_parent()
            context: ObserverContext | None = None
            try:
                context = ObserverContext(Path(job_path), action, parent=selected_parent)
                context.bind(request_id)
            except BaseException:
                if context is not None:
                    context.close()
                raise
            self._active = context
            return {
                'requestId': request_id,
                'runId': context.value['runId'],
                'jobId': context.value['jobId'],
                'generation': context.value['generation'],
                'action': action,
                'parentRunId': selected_parent.value['runId'] if selected_parent is not None else None,
                'observerBoundary': 'service-owned live ObserverContext; no JSON authority',
            }

    def observe(self) -> Record:
        """Consume the one active observation and retain it as a possible parent."""
        with self._lock:
            self._require_open()
            context = self._active
            if context is None:
                raise ContractError('OwnershipOrRecoveryUnknown', '',
                                    'No original service observation is active')
            try:
                result = context.observe()
            except BaseException as exc:
                self._last_error = exc if isinstance(exc, ContractError) else ContractError(
                    'OwnershipOrRecoveryUnknown', '', 'Original service observation failed')
                self._active = None
                try:
                    context.close()
                finally:
                    raise
            self._completed.append(context)
            self._active = None
            return result

    def last_verified_parent(self) -> ObserverContext | None:
        with self._lock:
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
                'completedObservations': len(self._completed),
                'lastError': str(self._last_error) if self._last_error is not None else None,
                'httpMcpTransportIntegrated': False,
                'nativeAllActorCoverage': False,
            }

    def abort(self) -> None:
        """Close the active observation without producing a verified candidate."""
        with self._lock:
            context = self._active
            self._active = None
            if context is not None:
                context.close()

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            if self._active is not None:
                self._active.close()
                self._active = None
            for context in self._completed:
                context.close()
            self._completed.clear()
