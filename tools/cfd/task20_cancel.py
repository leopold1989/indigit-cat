"""Original named cancel endpoint, polled by C without a post-S3 worker."""
from __future__ import annotations

import os
import time

from tools.cfd.contracts import ContractError, Record, closed, encoded, strict_json
from tools.cfd.task20_protocol import Owner, Deadline
from tools.cfd.task20_accounting import SharedLogs


class CancelEndpoint:
    """Compatible with the existing AF_PIPE Client/authkey control protocol.

    Nonce authentication correlates an owned cancel request only. It grants no
    runtime/seal authority. All operations are overlapped and polled on the
    original coordinator thread; the same handle survives payload drain.
    """
    def __init__(self, owner: Owner, deadline: Deadline, logs: SharedLogs, cancel):
        import _winapi
        self.api, self.owner, self.deadline, self.logs, self.cancel = _winapi, owner, deadline, logs, cancel
        self.path = r'\\.\pipe\vehicle-cfd-' + owner.run_id
        self.log_path = 'control/cancel.transport.jsonl'
        self.handle = _winapi.CreateNamedPipe(self.path,
            _winapi.PIPE_ACCESS_DUPLEX | _winapi.FILE_FLAG_OVERLAPPED | _winapi.FILE_FLAG_FIRST_PIPE_INSTANCE,
            _winapi.PIPE_TYPE_MESSAGE | _winapi.PIPE_READMODE_MESSAGE | _winapi.PIPE_WAIT,
            1, 4096, 4096, 0, _winapi.NULL)
        self.overlapped = None
        self.state, self.after_write = 'connect', None
        self.challenge = None
        self._arm_connect()

    @property
    def idle(self) -> bool:
        if self.state != 'connect':
            return False
        return self.api.WaitForMultipleObjects([self.overlapped.event], False, 0) != self.api.WAIT_OBJECT_0

    def _arm_connect(self) -> None:
        self.state = 'connect'
        self.overlapped = self.api.ConnectNamedPipe(self.handle, overlapped=True)

    def _read(self, state: str) -> None:
        self.state = state
        self.overlapped, _ = self.api.ReadFile(self.handle, 4097, overlapped=True)

    def _write(self, raw: bytes, following: str) -> None:
        if len(raw) > 4096:
            raise ContractError('InvalidJson', '', 'Original cancel frame exceeds bounded message size')
        self.logs.append('manager', self.log_path, encoded({'direction': 'out', 'bytes': len(raw), 'hex': raw.hex()}))
        self.state, self.after_write = 'write', following
        self.overlapped, _ = self.api.WriteFile(self.handle, raw, overlapped=True)

    def _reset(self) -> None:
        import ctypes
        from ctypes import wintypes
        try:
            kernel = ctypes.WinDLL('kernel32', use_last_error=True)
            kernel.DisconnectNamedPipe.argtypes = (wintypes.HANDLE,)
            if not kernel.DisconnectNamedPipe(self.handle):
                raise ctypes.WinError(ctypes.get_last_error())
        except OSError as exc:
            if exc.winerror not in (232, 233, 109):
                raise
        self._arm_connect()

    def poll(self) -> None:
        from multiprocessing import AuthenticationError
        from multiprocessing.connection import _CHALLENGE, _WELCOME, _FAILURE, _create_response, _verify_challenge
        if self.handle is None:
            raise ContractError('OwnershipOrRecoveryUnknown', '', 'Original cancel endpoint was closed')
        # A bounded number of ready messages keeps control from starving the
        # original case/lease loop. Incomplete authentication never blocks C.
        for _ in range(16):
            self.deadline.remaining(time.monotonic())
            if self.api.WaitForMultipleObjects([self.overlapped.event], False, 0) != self.api.WAIT_OBJECT_0:
                return
            try:
                count, error = self.overlapped.GetOverlappedResult(False)
                if error != 0:
                    raise OSError(error, 'Original cancel pipe I/O failed')
                if self.state == 'connect':
                    self.challenge = b'{sha256}' + os.urandom(40)
                    self._write(_CHALLENGE + self.challenge, 'response')
                elif self.state == 'write':
                    if self.after_write == 'reset':
                        self._reset()
                    else:
                        self._read(self.after_write)
                else:
                    raw = bytes(self.overlapped.getbuffer())[:count]
                    if len(raw) > 4096:
                        raise ContractError('InvalidJson', '', 'Oversized cancel message')
                    self.logs.append('manager', self.log_path, encoded({'direction': 'in', 'bytes': len(raw), 'hex': raw.hex()}))
                    if self.state == 'response':
                        _verify_challenge(self.owner.nonce.encode(), self.challenge, raw)
                        self._write(_WELCOME, 'challenge')
                    elif self.state == 'challenge':
                        if not raw.startswith(_CHALLENGE):
                            raise AuthenticationError('Wrong original cancel challenge')
                        self._write(_create_response(self.owner.nonce.encode(), raw[len(_CHALLENGE):]), 'welcome')
                    elif self.state == 'welcome':
                        if raw != _WELCOME:
                            raise AuthenticationError('Original cancel authentication failed')
                        self._read('request')
                    elif self.state == 'request':
                        request = closed(strict_json(raw), 'action jobId runId generation nonce')
                        valid = request['action'] == 'cancel' and all(request[k] == v for k, v in self.owner.frame().items())
                        if valid:
                            self.cancel()
                        self._write(encoded({'accepted': valid, **{k: v for k, v in self.owner.frame().items() if k != 'nonce'},
                            'reason': 'Owned cancel received; cleanup is separately proved' if valid else 'Wrong original owner tuple'}), 'peer_close')
                    elif self.state == 'peer_close':
                        # Client closes after receiving the ACK. Do not discard
                        # buffered ACK bytes by disconnecting immediately.
                        self._reset()
                    else:
                        raise ContractError('OwnershipOrRecoveryUnknown', '', 'Unknown original cancel protocol state')
            except AuthenticationError:
                self._write(_FAILURE, 'reset')
            except OSError as exc:
                if getattr(exc, 'winerror', exc.errno) not in (109, 232, 233, 234, 995):
                    raise
                self._reset()

    def close(self) -> None:
        handle, self.handle = self.handle, None
        if handle is not None:
            if self.overlapped is not None:
                self.overlapped.cancel()
            self.api.CloseHandle(handle)
