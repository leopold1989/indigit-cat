"""Live helper cancellation over the original private maintenance pipe."""
from __future__ import annotations

from contextlib import contextmanager
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job, task20_initialization as initialization
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_io import bounded_launcher
from tools.cfd.task20_maintenance import MaintenanceSession, Phase
from tools.cfd.task20_protocol import Deadline, FdChannel, Owner


@unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0,
                     'requires non-root Linux private pipes and wait4')
class MaintenanceLiveCancellationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix='task20-maintenance-cancel-')
        self.addCleanup(self.temporary.cleanup)
        run_id, nonce = str(uuid.uuid4()), str(uuid.uuid4())
        self.owner = Owner(str(uuid.uuid4()), run_id, 0, nonce)
        self.writer = job.LogicalWriter(Path(self.temporary.name) / 'journal',
                                        1_000_000, 10_000, run_id, 0, nonce)
        self.deadline = Deadline(time.monotonic() + 25, 0)
        self.session = MaintenanceSession.__new__(MaintenanceSession)
        self.session.owner = self.owner
        self.session.request = self.owner.frame()
        self.session.request_hash = 'a' * 64
        self.session.writer = self.writer
        self.session.deadline = self.deadline
        self.session.cancel_deadline = None
        self.session.bounds = {'budget': {'cancelGrace_s': 5, 'log_bytes': 200_000}}
        self.session.phase = Phase.FRESH
        self.session.operations = 0
        self.session.facts = None
        self.session.native = None
        self.session.logs = SharedLogs(self.writer, 200_000)
        self.session.logs.allocate(150_000)
        program = str(Path(sys.executable).resolve())
        resolved, count, sha = initialization.target_file(program)
        self.program = {'path': program, 'resolved': resolved, 'bytes': count, 'sha256': sha}
        self.argv = [program, '-I', '-S', '-B', '-u', '-c', 'import time; time.sleep(20)']
        self.children = []

    def frame(self, action: str, **changes) -> dict:
        return {'action': action, **self.owner.frame(), 'requestSha256': self.session.request_hash, **changes}

    def run_with_input(self, pieces: list[bytes], *, close_input: bool = False):
        read_fd, write_fd = os.pipe()
        reply_read, reply_write = os.pipe()
        errors, sent = [], []
        created = self.writer.root / 'control' / 'helper-events.jsonl'

        def send() -> None:
            nonlocal write_fd
            try:
                end = time.monotonic() + 10
                while not created.exists() and time.monotonic() < end:
                    time.sleep(.01)
                if not created.exists():
                    raise AssertionError('helper did not reach its persisted creation event')
                for piece in pieces:
                    sent.append(time.monotonic())
                    os.write(write_fd, piece)
                    if len(pieces) > 1:
                        time.sleep(.12)
                if close_input:
                    os.close(write_fd)
                    write_fd = -1
            except BaseException as exc:
                errors.append(exc)

        @contextmanager
        def capture(argv, deadline, **kwargs):
            with bounded_launcher(argv, deadline, **kwargs) as child:
                self.children.append(child)
                yield child

        def initialize(_request, _writer, deadline, **kwargs):
            self.assertIn('pulse', kwargs)
            self.assertIn('stop_deadline', kwargs)
            return initialization.run_helper(self.argv, self.session.logs, deadline,
                                             program=self.program, **kwargs)

        sender = threading.Thread(target=send, name='test-maintenance-control')
        sender.start()
        try:
            with patch.object(self.session, 'check'), \
                    patch.object(initialization, 'initialize', side_effect=initialize), \
                    patch.object(initialization, 'bounded_launcher', capture):
                with self.assertRaises((contracts.ContractError, job.ServiceFailure)) as caught:
                    self.session.serve(FdChannel(read_fd, reply_write, self.deadline), 'initialize')
            sender.join(timeout=3)
            self.assertFalse(sender.is_alive())
            self.assertEqual(errors, [])
            self.assertEqual(len(self.children), 1)
            self.assertIsNotNone(self.children[0].returncode)
            self.assertEqual(self.session.phase, Phase.UNKNOWN)
            self.assertFalse((self.writer.root / 'control' / 'initialization-observations.json').exists())
            return caught.exception, sent
        finally:
            for child in self.children:
                if child.poll() is None:
                    child.kill()
                child.wait(timeout=2)
            sender.join(timeout=11)
            if write_fd != -1:
                os.close(write_fd)
            os.close(read_fd)
            os.close(reply_read)
            os.close(reply_write)

    def input_bytes(self, name: str = 'maintenance.input') -> bytes:
        path = self.writer.root / 'control' / name
        return path.read_bytes() if path.exists() else b''

    def test_fragmented_cancel_interrupts_live_helper_and_preserves_input(self) -> None:
        raw = contracts.encoded(self.frame('cancel'))
        error, sent = self.run_with_input([raw[:-1], raw[-1:]])
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown', str(error))
        self.assertEqual(error.__context__.code, 'Cancelled')
        self.assertIsNotNone(self.session.cancel_deadline)
        self.assertGreaterEqual(self.session.cancel_deadline.end, sent[-1] + 5)
        self.assertLess(self.session.cancel_deadline.end, sent[-1] + 5.5)
        self.assertEqual(self.input_bytes(), raw)
        events = (self.writer.root / 'control' / 'helper-events.jsonl').read_bytes().splitlines()
        self.assertEqual([contracts.strict_json(line)['event'] for line in events], ['created'])
        logs = SharedLogs(self.writer, 200_000)
        total = sum((self.writer.root / 'control' / name).stat().st_size for name in
                    ('helper-events.jsonl', 'maintenance.input', 'maintenance-phases.jsonl'))
        self.assertEqual(logs.charged['manager'], total)

    def test_wrong_owner_does_not_start_cancel_deadline_and_is_preserved(self) -> None:
        raw = contracts.encoded(self.frame('cancel', nonce='different-owner'))
        error, _ = self.run_with_input([raw])
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(error.__context__.code, 'OwnershipOrRecoveryUnknown')
        self.assertIsNone(self.session.cancel_deadline)
        self.assertEqual(self.input_bytes(), raw)

    def test_wrong_request_is_preserved_without_starting_cancel(self) -> None:
        raw = contracts.encoded(self.frame('cancel', requestSha256='wrong'))
        error, _ = self.run_with_input([raw])
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(error.__context__.code, 'HashMismatch')
        self.assertIsNone(self.session.cancel_deadline)
        self.assertEqual(self.input_bytes(), raw)

    def test_invalid_json_is_preserved_without_starting_cancel(self) -> None:
        raw = b'{"action":"cancel",}\n'
        error, _ = self.run_with_input([raw])
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(error.__context__.code, 'InvalidJson')
        self.assertIsNone(self.session.cancel_deadline)
        self.assertEqual(self.input_bytes('maintenance.input-invalid'), raw)

    def test_partial_frame_eof_stops_helper_and_retains_original_bytes(self) -> None:
        raw = b'{"action":"cancel"'
        error, _ = self.run_with_input([raw], close_input=True)
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        self.assertIsNone(self.session.cancel_deadline)
        self.assertEqual(self.input_bytes('maintenance.input-invalid'), raw)

    def test_queued_phase_cannot_hide_a_later_cancel_in_same_read(self) -> None:
        phase = contracts.encoded(self.frame('probe'))
        cancel = contracts.encoded(self.frame('cancel'))
        error, sent = self.run_with_input([phase + cancel])
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        self.assertGreaterEqual(self.session.cancel_deadline.end, sent[-1] + 5)
        self.assertEqual(self.input_bytes(), phase + cancel)
        self.assertEqual(self.session.operations, 1)

    def test_cancel_retains_following_bytes_already_read_from_pipe(self) -> None:
        cancel = contracts.encoded(self.frame('cancel'))
        trailing = contracts.encoded(self.frame('probe'))
        error, _ = self.run_with_input([cancel + trailing])
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(self.input_bytes(), cancel)
        self.assertEqual(self.input_bytes('maintenance.input-unprocessed'), trailing)

    def test_cancel_input_log_failure_is_not_retried_or_acknowledged(self) -> None:
        raw = contracts.encoded(self.frame('cancel'))
        original_append = SharedLogs.append
        failures = []

        def append(logs, stream, target, content, **kwargs):
            if target == 'control/maintenance.input':
                failures.append(content)
                raise contracts.ContractError('LogBudgetExceeded', '', 'fixture input log failure')
            return original_append(logs, stream, target, content, **kwargs)

        with patch.object(SharedLogs, 'append', append):
            error, _ = self.run_with_input([raw])
        self.assertEqual(error.code, 'LogBudgetExceeded')
        self.assertIsNotNone(self.session.cancel_deadline)
        self.assertEqual(failures, [raw])
        self.assertEqual(self.input_bytes(), b'')

    def test_service_failure_in_input_log_is_not_retried(self) -> None:
        raw = contracts.encoded(self.frame('cancel'))
        original_append = SharedLogs.append
        failures = []

        def append(logs, stream, target, content, **kwargs):
            if target == 'control/maintenance.input':
                failures.append(content)
                raise job.ServiceFailure(8, 'fixture journal write failure')
            return original_append(logs, stream, target, content, **kwargs)

        with patch.object(SharedLogs, 'append', append):
            error, _ = self.run_with_input([raw])
        self.assertIsInstance(error, job.ServiceFailure)
        self.assertIsNotNone(self.session.cancel_deadline)
        self.assertEqual(failures, [raw])
        self.assertEqual(self.input_bytes(), b'')

    def test_cancel_during_initial_manager_check_uses_original_control(self) -> None:
        root = Path(self.temporary.name)
        writer = job.LogicalWriter(root / 'startup-journal', 1_000_000, 10_000,
                                   self.owner.run_id, 0, self.owner.nonce)
        request_path = root / 'request.json'
        request_path.write_bytes(contracts.encoded(self.owner.frame()))
        bounds = {'budget': {'cancelGrace_s': 5, 'log_bytes': 200_000}, 'managerLog_bytes': 150_000}
        manifest = SimpleNamespace(sha256='b' * 64)
        input_read, input_write = os.pipe()
        reply_read, reply_write = os.pipe()
        channel = FdChannel(input_read, reply_write, self.deadline)
        created = writer.root / 'control' / 'helper-events.jsonl'
        raw = contracts.encoded({'action': 'cancel', **self.owner.frame(),
                                 'requestSha256': contracts.digest(request_path.read_bytes())})
        observed, failures = [], []

        def verify(session):
            observed.append(session)
            return initialization.run_helper(self.argv, session.logs, session.cutoff,
                                             program=self.program, pulse=session._helper_pulse(),
                                             stop_deadline=lambda: session.cancel_deadline)

        def send():
            try:
                end = time.monotonic() + 10
                while not created.exists() and time.monotonic() < end:
                    time.sleep(.01)
                if not created.exists():
                    raise AssertionError('startup helper did not persist its creation event')
                os.write(input_write, raw)
            except BaseException as exc:
                failures.append(exc)

        @contextmanager
        def capture(argv, deadline, **kwargs):
            with bounded_launcher(argv, deadline, **kwargs) as child:
                self.children.append(child)
                yield child

        sender = threading.Thread(target=send, name='test-startup-control')
        sender.start()
        try:
            with patch.object(MaintenanceSession, 'verify_manager_unit', verify), \
                    patch.object(initialization, 'bounded_launcher', capture):
                with self.assertRaises(contracts.ContractError) as caught:
                    MaintenanceSession(request_path, manifest, writer, self.deadline,
                                       self.owner.frame(), bounds, {'fixtureOnly': True}, control=channel)
            sender.join(timeout=3)
            self.assertFalse(sender.is_alive())
            self.assertEqual(failures, [])
            self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
            self.assertEqual(caught.exception.__context__.code, 'Cancelled')
            self.assertIsNotNone(observed[0].cancel_deadline)
            self.assertIsNone(observed[0]._control)
            self.assertEqual((writer.root / 'control' / 'maintenance.input').read_bytes(), raw)
            self.assertNotIn('control/maintenance-session.json', writer.paths)
            self.assertIsNotNone(self.children[0].returncode)
        finally:
            for child in self.children:
                if child.poll() is None:
                    child.kill()
                child.wait(timeout=2)
            sender.join(timeout=11)
            os.close(input_read)
            os.close(input_write)
            os.close(reply_read)
            os.close(reply_write)


if __name__ == '__main__':
    unittest.main()
