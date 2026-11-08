"""Original caller frames and identity cannot be accepted after the deadline."""
from __future__ import annotations

from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import queue
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import uuid

from tools.cfd import contracts
from tools.cfd.task20_caller import CallerLink
from tools.cfd.task20_protocol import Deadline, Owner


class CallerDeadlineTests(unittest.TestCase):
    def caller(self, deadline: Deadline) -> CallerLink:
        caller = CallerLink.__new__(CallerLink)
        caller.deadline = deadline
        caller._read_threads = []
        caller.control_frames = []
        caller.bind_raw = b'original bind'
        return caller

    @contextmanager
    def input_pipe(self, frame: bytes):
        reader, writer = os.pipe()
        try:
            os.write(writer, frame)
        finally:
            os.close(writer)
        with os.fdopen(reader, 'rb', buffering=0) as stream, \
                patch('tools.cfd.task20_caller.sys.stdin', SimpleNamespace(buffer=stream)):
            yield

    def test_timely_bind_reads_and_records_one_frame(self) -> None:
        caller = self.caller(Deadline(time.monotonic() + 5, 0))
        raw = contracts.encoded({'action': 'fixture'})
        with self.input_pipe(raw):
            self.assertEqual(caller._read_bind(), {'action': 'fixture'})
        self.assertEqual(caller.bind_raw, raw)
        self.assertEqual(caller.control_frames, [raw])
        self.assertFalse(caller._read_threads[0].is_alive())

    def test_bind_read_ready_after_deadline_is_not_recorded(self) -> None:
        deadline = Deadline(time.monotonic() + .4, 0)
        caller = self.caller(deadline)
        actual_get = queue.Queue.get

        def delayed_get(instance, *args, **kwargs):
            raw = actual_get(instance, *args, **kwargs)
            time.sleep(max(0, deadline.end - time.monotonic()) + .02)
            return raw

        with self.input_pipe(contracts.encoded({'action': 'fixture'})), \
                patch('tools.cfd.task20_caller.queue.Queue.get', new=delayed_get):
            with self.assertRaises(contracts.ContractError) as caught:
                caller._read_bind()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(caller.bind_raw, b'original bind')
        self.assertEqual(caller.control_frames, [])
        self.assertFalse(caller._read_threads[0].is_alive())

    def test_bind_parsed_after_deadline_is_not_recorded(self) -> None:
        deadline = Deadline(time.monotonic() + .4, 0)
        caller = self.caller(deadline)
        parse = contracts.strict_json

        def delayed_parse(raw):
            frame = parse(raw)
            time.sleep(max(0, deadline.end - time.monotonic()) + .02)
            return frame

        with self.input_pipe(contracts.encoded({'action': 'fixture'})), \
                patch('tools.cfd.task20_caller.strict_json', side_effect=delayed_parse):
            with self.assertRaises(contracts.ContractError) as caught:
                caller._read_bind()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(caller.bind_raw, b'original bind')
        self.assertEqual(caller.control_frames, [])
        self.assertFalse(caller._read_threads[0].is_alive())

    def test_parent_reply_expired_during_final_identity_check_is_rejected(self) -> None:
        caller = self.caller(Deadline(10, 0))
        caller.owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
        caller.request_id = 1
        identity = {'pid': 42, 'creationTime_100ns': 123, 'imagePath': 'fixture.exe'}
        clock, checks = {'now': 9}, []

        def check():
            checks.append(True)
            if len(checks) == 2:
                clock['now'] = 10
            return identity

        def reply():
            request = contracts.strict_json(caller.control_frames[-1])
            return {'action': 'parent_observation', **{key: request[key] for key in
                    ('jobId', 'runId', 'generation', 'nonce', 'requestId',
                     'parentRunId', 'parentManifestSha256', 'challenge')},
                    'available': True, 'finalUsage': {}, 'coordinatorExit': {},
                    'observerIdentity': identity, 'reason': 'fixture'}

        caller.check = check
        caller._read_bind = reply
        with patch('tools.cfd.task20_caller.time.monotonic', side_effect=lambda: clock['now']), \
                patch('tools.cfd.task20_io.bounded_write'):
            with self.assertRaises(contracts.ContractError) as caught:
                caller.parent_observation(str(uuid.uuid4()), 'a' * 64)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(caller.bind_raw, b'original bind')

    def test_identity_check_finishing_after_deadline_is_rejected(self) -> None:
        caller = self.caller(Deadline(10, 0))
        image, module = (Path.cwd() / 'observer.exe').resolve(), (Path.cwd() / 'observer-module.dll').resolve()
        modules = [{'path': str(module), 'sha256': 'b' * 64}]
        caller._profile = {'imagePath': str(image), 'imageSha256': 'a' * 64, 'modules': modules,
                           'sourceManifestSha256': contracts.digest(contracts.encoded(modules))}
        caller._parent_pid, caller._birth, caller._handle = 42, 123, 1
        caller._api = SimpleNamespace(WaitForSingleObject=lambda *_args: 258)
        caller._parent_identity = lambda: {'pid': 42, 'creationTime_100ns': 123, 'imagePath': str(image)}
        clock = {'now': 9}

        def file_hash(path):
            if path == module:
                clock['now'] = 10
                return 'b' * 64
            return 'a' * 64

        def enumerate_modules(_handle, handles, _size, needed, _flags):
            handles[0] = 1
            ctypes.cast(needed, ctypes.POINTER(wintypes.DWORD))[0] = ctypes.sizeof(wintypes.HMODULE)
            return True

        def module_name(_handle, _module, path, _size):
            path.value = str(module)
            return len(path.value)

        caller._file_hash = file_hash
        api = SimpleNamespace(EnumProcessModulesEx=Mock(side_effect=enumerate_modules),
                              GetModuleFileNameExW=Mock(side_effect=module_name))
        with patch('tools.cfd.task20_caller.time.monotonic', side_effect=lambda: clock['now']), \
                patch('tools.cfd.task20_caller.ctypes.WinDLL', return_value=api, create=True):
            with self.assertRaises(contracts.ContractError) as caught:
                caller.check()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')


if __name__ == '__main__':
    unittest.main()
