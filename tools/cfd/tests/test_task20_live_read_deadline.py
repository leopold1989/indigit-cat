"""Original cancellation must bound concurrent private reader accounting."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import uuid

from tools.cfd import contracts, job, task20_channel, task20_context
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_channel import OwnedExchange
from tools.cfd.task20_protocol import Deadline, TighteningDeadline


class _LiveReadFixture:
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix='task20-live-read-')
        self.addCleanup(temporary.cleanup)
        run_id, nonce = str(uuid.uuid4()), str(uuid.uuid4())
        self.writer = job.LogicalWriter(Path(temporary.name) / 'journal', 100_000, 10_000,
                                        run_id, 0, nonce)
        self.logs = SharedLogs(self.writer, 10_000)
        self.logs.allocate(8_000)
        self.now = [10.0]
        self.context = task20_context.RunContext.__new__(task20_context.RunContext)
        self.context.deadline = Deadline(100, 0)
        self.context.read_deadline = TighteningDeadline(self.context.deadline)
        self.context.cancel_deadline = None
        self.context.value = {'budget': {'cancelGrace_s': 5}}
        self.context._cancel = threading.Event()
        self.context.state = task20_context.SealState.UNCHECKED
        self.channel = OwnedExchange.__new__(OwnedExchange)
        self.channel.deadline = self.context.deadline
        self.channel.read_deadline = self.context.read_deadline
        self.channel.child = SimpleNamespace(stdout=SimpleNamespace(fileno=lambda: 51),
                                             stderr=SimpleNamespace(fileno=lambda: 52))
        self.channel.logs, self.channel.prefix = self.logs, 'control/private'
        self.channel.stop, self.channel.failures = threading.Event(), []
        self.channel.queue = queue.Queue()


class LiveReadDeadlineTests(_LiveReadFixture, unittest.TestCase):
    def test_writer_reservation_flush_crossing_cutoff_does_not_create_target(self) -> None:
        original_flush = job.flush_file

        def late_flush(stream, **kwargs):
            original_flush(stream, **kwargs)
            self.context.cancel(10.0)
            self.now[0] = 15.0

        with patch.object(job.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(job, 'flush_file', side_effect=late_flush):
            with self.assertRaises(contracts.ContractError) as caught:
                self.writer.write('payload.raw', b'raw', deadline=self.context.read_deadline)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertFalse((self.writer.root / 'payload.raw').exists())
        self.assertNotIn('payload.raw', self.writer.paths)
        self.assertTrue(self.writer.poisoned)
        self.assertGreater(self.writer.pending, 0)

    def test_writer_identity_fstat_crossing_cutoff_does_not_write_reservation(self) -> None:
        journal = self.writer.root / 'journal.jsonl'
        original_size = journal.stat().st_size
        original_write, original_fstat = self.writer._checked_write, os.fstat

        def late_fstat(stream, raw, **kwargs):
            fd = stream.fileno()

            def fstat(target):
                result = original_fstat(target)
                if target == fd:
                    self.context.cancel(10.0)
                    self.now[0] = 15.0
                return result

            with patch.object(os, 'fstat', fstat):
                return original_write(stream, raw, **kwargs)

        with patch.object(job.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(self.writer, '_checked_write', side_effect=late_fstat):
            with self.assertRaises(contracts.ContractError) as caught:
                self.writer.write('payload.raw', b'raw', deadline=self.context.read_deadline)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(journal.stat().st_size, original_size)
        self.assertFalse((self.writer.root / 'payload.raw').exists())
        self.assertTrue(self.writer.poisoned)
        self.assertGreater(self.writer.pending, 0)

    def test_writer_data_write_crossing_cutoff_keeps_partial_without_commit(self) -> None:
        original_write = self.writer._checked_write

        def late_write(stream, raw, **kwargs):
            count = original_write(stream, raw, **kwargs)
            if raw == b'raw':
                self.context.cancel(10.0)
                self.now[0] = 15.0
            return count

        with patch.object(job.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(self.writer, '_checked_write', side_effect=late_write):
            with self.assertRaises(contracts.ContractError) as caught:
                self.writer.write('payload.raw', b'raw', deadline=self.context.read_deadline)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual((self.writer.root / 'payload.raw').read_bytes(), b'raw')
        self.assertNotIn('payload.raw', self.writer.paths)
        self.assertTrue(self.writer.poisoned)
        self.assertGreater(self.writer.pending, 0)

    def test_writer_commit_flush_crossing_cutoff_does_not_report_success(self) -> None:
        original_flush = job.flush_file
        calls = 0

        def late_flush(stream, **kwargs):
            nonlocal calls
            original_flush(stream, **kwargs)
            calls += 1
            if calls == 3:
                self.context.cancel(10.0)
                self.now[0] = 15.0

        with patch.object(job.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(job, 'flush_file', side_effect=late_flush):
            with self.assertRaises(contracts.ContractError) as caught:
                self.writer.write('payload.raw', b'raw', deadline=self.context.read_deadline)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(calls, 3)
        self.assertEqual((self.writer.root / 'payload.raw').read_bytes(), b'raw')
        self.assertNotIn('payload.raw', self.writer.paths)
        self.assertTrue(self.writer.poisoned)
        self.assertGreater(self.writer.pending, 0)

    def test_writer_directory_creation_crossing_cutoff_keeps_only_created_parent(self) -> None:
        parent = self.writer.root / 'new-parent'
        original_mkdir = Path.mkdir

        def late_mkdir(path, *args, **kwargs):
            result = original_mkdir(path, *args, **kwargs)
            if path == parent:
                self.context.cancel(10.0)
                self.now[0] = 15.0
            return result

        with patch.object(job.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(Path, 'mkdir', late_mkdir):
            with self.assertRaises(contracts.ContractError) as caught:
                self.writer.write('new-parent/child/payload.raw', b'raw', deadline=self.context.read_deadline)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertTrue(parent.is_dir())
        self.assertFalse((parent / 'child').exists())
        self.assertTrue(self.writer.poisoned)
        self.assertGreater(self.writer.pending, 0)

    def test_writer_target_open_crossing_cutoff_closes_empty_original(self) -> None:
        target = self.writer.root / 'payload.raw'
        original_open = self.writer._open_file
        opened = []

        @contextmanager
        def late_open(path, **kwargs):
            with original_open(path, **kwargs) as stream:
                if path == target:
                    opened.append(stream)
                    self.context.cancel(10.0)
                    self.now[0] = 15.0
                yield stream

        with patch.object(job.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(self.writer, '_open_file', side_effect=late_open):
            with self.assertRaises(contracts.ContractError) as caught:
                self.writer.write('payload.raw', b'raw', deadline=self.context.read_deadline)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(len(opened), 1)
        self.assertTrue(opened[0].closed)
        self.assertEqual(target.read_bytes(), b'')
        self.assertNotIn('payload.raw', self.writer.paths)
        self.assertTrue(self.writer.poisoned)
        self.assertGreater(self.writer.pending, 0)

    def test_stream_flush_crossing_cutoff_does_not_start_platform_sync(self) -> None:
        stream = Mock()

        def flush():
            self.context.cancel(10.0)
            self.now[0] = 15.0

        stream.flush.side_effect = flush
        with patch.object(job.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(job.os, 'fsync') as fsync:
            with self.assertRaises(contracts.ContractError) as caught:
                job.flush_file(stream, deadline=self.context.read_deadline)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        stream.fileno.assert_not_called()
        fsync.assert_not_called()

    def test_reader_returning_after_cancel_cutoff_does_not_charge_or_enqueue(self) -> None:
        reads = iter((b'late', b''))

        def read(_fd, _size):
            raw = next(reads)
            if raw:
                self.context.cancel(10.0)
                self.now[0] = 15.0
            return raw

        with patch.object(task20_channel.os, 'read', side_effect=read), \
                patch.object(task20_channel.time, 'monotonic', side_effect=lambda: self.now[0]):
            self.channel._read('stdout')
        self.assertEqual(len(self.channel.failures), 1)
        self.assertEqual(self.channel.failures[0].code, 'BlockBudgetExceeded')
        self.assertEqual(SharedLogs(self.writer, 10_000).charged['manager'], 0)
        self.assertNotIn('control/private/stdout.raw', self.writer.paths)
        self.assertTrue(self.channel.queue.empty())

    def test_stderr_eof_returning_after_cutoff_is_not_a_successful_drain(self) -> None:
        def late_eof(_fd, _size):
            self.context.cancel(10.0)
            self.now[0] = 15.0
            return b''

        with patch.object(task20_channel.os, 'read', side_effect=late_eof), \
                patch.object(task20_channel.time, 'monotonic', side_effect=lambda: self.now[0]):
            self.channel._read('stderr')
        self.assertEqual(len(self.channel.failures), 1)
        self.assertEqual(self.channel.failures[0].code, 'BlockBudgetExceeded')

    def test_cancel_during_writer_lock_wait_prevents_late_precharge(self) -> None:
        entered = threading.Event()
        original_check = self.logs._check

        def blocked_check(**kwargs):
            entered.set()
            original_check(**kwargs)

        worker = threading.Thread(target=self.channel._read, args=('stderr',))
        self.writer.mutex.acquire()
        held = True
        try:
            with patch.object(task20_channel.os, 'read', side_effect=(b'late', b'')), \
                    patch.object(task20_channel.time, 'monotonic', side_effect=lambda: self.now[0]), \
                    patch.object(self.logs, '_check', side_effect=blocked_check):
                worker.start()
                self.assertTrue(entered.wait(2), 'reader did not reach the writer lock')
                self.context.cancel(10.0)
                self.now[0] = 15.0
                self.writer.mutex.release()
                held = False
                worker.join(timeout=3)
                self.assertFalse(worker.is_alive())
        finally:
            if held:
                self.writer.mutex.release()
            if worker.ident is not None:
                worker.join(timeout=3)
        self.assertEqual(len(self.channel.failures), 1)
        self.assertEqual(self.channel.failures[0].code, 'BlockBudgetExceeded')
        self.assertEqual(SharedLogs(self.writer, 10_000).charged['manager'], 0)
        self.assertNotIn('control/private/stderr.raw', self.writer.paths)

    def test_cancel_during_reservation_lock_wait_prevents_late_precharge(self) -> None:
        before_event, proceed, write_entered = threading.Event(), threading.Event(), threading.Event()
        original_event, original_write = self.logs._event, self.writer.write

        def delayed_event(kind, stream, count, *, deadline=None):
            before_event.set()
            if not proceed.wait(3):
                raise TimeoutError('fixture event was not released')
            original_event(kind, stream, count, deadline=deadline)

        def tracked_write(*args, **kwargs):
            write_entered.set()
            return original_write(*args, **kwargs)

        worker = threading.Thread(target=self.channel._read, args=('stderr',))
        held = False
        try:
            with patch.object(task20_channel.os, 'read', side_effect=(b'late', b'')), \
                    patch.object(task20_channel.time, 'monotonic', side_effect=lambda: self.now[0]), \
                    patch.object(self.logs, '_event', side_effect=delayed_event), \
                    patch.object(self.writer, 'write', side_effect=tracked_write):
                worker.start()
                self.assertTrue(before_event.wait(2), 'reader did not reach precharge')
                self.writer.mutex.acquire()
                held = True
                proceed.set()
                self.assertTrue(write_entered.wait(2), 'reader did not reach the reservation writer')
                self.context.cancel(10.0)
                self.now[0] = 15.0
                self.writer.mutex.release()
                held = False
                worker.join(timeout=3)
                self.assertFalse(worker.is_alive())
        finally:
            proceed.set()
            if held:
                self.writer.mutex.release()
            if worker.ident is not None:
                worker.join(timeout=3)
        self.assertEqual(len(self.channel.failures), 1)
        self.assertEqual(self.channel.failures[0].code, 'BlockBudgetExceeded')
        self.assertEqual(SharedLogs(self.writer, 10_000).charged['manager'], 0)
        self.assertNotIn('control/private/stderr.raw', self.writer.paths)

    def test_first_cancel_freezes_reader_cutoff(self) -> None:
        first = self.context.cancel(10.0)
        later = self.context.cancel(12.0)
        self.assertEqual(first, later)
        self.assertEqual(self.context.read_deadline.end, 15.0)
        with self.assertRaises(contracts.ContractError) as caught:
            self.context.read_deadline.remaining(15.0)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')

    def test_cancel_after_consumption_does_not_shorten_readers(self) -> None:
        self.context.state = task20_context.SealState.CONSUMED
        self.assertIsNone(self.context.cancel(10.0))
        self.assertEqual(self.context.read_deadline.end, 100.0)
        self.assertFalse(self.context._cancel.is_set())

    def test_cutoff_cannot_extend_original_or_first_shortening(self) -> None:
        deadline = self.context.read_deadline
        deadline.shorten(Deadline(120, 0))
        self.assertEqual(deadline.end, 100.0)
        deadline.shorten(Deadline(15, 0))
        deadline.shorten(Deadline(80, 0))
        self.assertEqual(deadline.end, 15.0)
        self.assertEqual(deadline.original, self.context.deadline)

    def test_context_shares_one_cutoff_with_all_owned_exchanges(self) -> None:
        deadline = Deadline(time.monotonic() + 10, 0)
        self.context.deadline = deadline
        self.context.read_deadline = TighteningDeadline(deadline)
        self.context.binding, self.context.job_path = {}, self.writer.root / 'job.json'
        self.context.value = {'budget': {'cancelGrace_s': 5}}
        self.context.logs, self.context.exchanges = self.logs, []
        self.context.check = lambda: None
        child = SimpleNamespace()
        bridge = self.writer.root / 'System32' / 'wsl.exe'

        def create(_child, _deadline, _logs, _prefix, *, read_deadline):
            return SimpleNamespace(identity={'imagePath': str(bridge)}, read_deadline=read_deadline)

        with patch.dict(os.environ, {'SystemRoot': str(self.writer.root)}), \
                patch.object(job, '_bridge_argv', return_value=['fixture']), \
                patch.object(task20_context.subprocess, 'Popen', return_value=child), \
                patch.object(task20_context, 'OwnedExchange', side_effect=create):
            first = self.context.exchange('inspect', 'control/first')
            second = self.context.exchange('inspect', 'control/second')
        self.assertIs(first.read_deadline, self.context.read_deadline)
        self.assertIs(second.read_deadline, self.context.read_deadline)
        self.assertEqual(self.context.exchanges, [first, second])
        cancelled = self.context.cancel(time.monotonic())
        self.assertEqual(first.read_deadline.end, cancelled.end)
        self.assertEqual(second.read_deadline.end, cancelled.end)

    def test_deadline_lock_wait_does_not_use_stale_time(self) -> None:
        deadline = TighteningDeadline(Deadline(15, 0))
        captured, finished, errors = threading.Event(), [], []

        def check():
            before_lock = time.monotonic()
            captured.set()
            try:
                finished.append(deadline.remaining(before_lock))
            except contracts.ContractError as exc:
                errors.append(exc)

        worker = threading.Thread(target=check)
        deadline._lock.acquire()
        held = True
        try:
            with patch.object(task20_channel.time, 'monotonic', side_effect=lambda: self.now[0]):
                worker.start()
                self.assertTrue(captured.wait(2))
                self.now[0] = 15.0
                deadline._lock.release()
                held = False
                worker.join(timeout=3)
                self.assertFalse(worker.is_alive())
        finally:
            if held:
                deadline._lock.release()
            if worker.ident is not None:
                worker.join(timeout=3)
        self.assertEqual(finished, [])
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].code, 'BlockBudgetExceeded')

    def test_deadline_check_preserves_a_later_caller_time(self) -> None:
        deadline = TighteningDeadline(Deadline(15, 0))
        with patch.object(task20_channel.time, 'monotonic', return_value=10.0):
            with self.assertRaises(contracts.ContractError) as caught:
                deadline.remaining(15.0)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')

    def test_queue_put_finishing_after_cutoff_is_not_reported_as_success(self) -> None:
        original_put = self.channel.queue.put

        def late_put(value, *, timeout):
            original_put(value, block=False)
            self.context.cancel(10.0)
            self.now[0] = 15.0

        with patch.object(task20_channel.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(self.channel.queue, 'put', side_effect=late_put):
            with self.assertRaises(contracts.ContractError) as caught:
                self.channel._put(b'frame\n')
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(self.channel.queue.get_nowait(), b'frame\n')

    def test_buffered_frame_cannot_be_consumed_after_cutoff(self) -> None:
        self.channel.pending = b'{"event":"fixture"}\n'
        self.context.cancel(10.0)
        self.now[0] = 15.0
        with patch.object(task20_channel.time, 'monotonic', side_effect=lambda: self.now[0]):
            with self.assertRaises(contracts.ContractError) as caught:
                self.channel.receive()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(self.channel.pending, b'{"event":"fixture"}\n')

    def test_finish_refuses_late_input_close_without_wait_or_publication(self) -> None:
        def close_input():
            self.context.cancel(10.0)
            self.now[0] = 15.0

        self.channel.child.stdin = SimpleNamespace(closed=False, close=close_input)
        self.channel.child.poll = lambda: 0
        self.channel.held = SimpleNamespace(wait=Mock(
            return_value=SimpleNamespace(read=lambda: {'exitCodeUnsigned': 0})))
        self.channel.observation, self.channel.threads, self.channel.pending = None, [], b''
        self.channel.logs = SimpleNamespace(append=Mock())
        with patch.object(task20_channel.time, 'monotonic', side_effect=lambda: self.now[0]):
            with self.assertRaises(contracts.ContractError) as caught:
                self.channel.finish()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.channel.held.wait.assert_not_called()
        self.channel.logs.append.assert_not_called()
        self.assertIsNone(self.channel.observation)

    def test_finish_wait_polls_the_shortened_cutoff_without_external_pulse(self) -> None:
        def wait(*, pulse):
            self.context.cancel(10.0)
            self.now[0] = 15.0
            pulse()
            self.fail('expired wait must not return an observation')

        self.channel.child.stdin = SimpleNamespace(closed=True)
        self.channel.child.poll = lambda: 0
        self.channel.held = SimpleNamespace(wait=Mock(side_effect=wait))
        self.channel.observation, self.channel.threads, self.channel.pending = None, [], b''
        self.channel.logs = SimpleNamespace(append=Mock())
        with patch.object(task20_channel.time, 'monotonic', side_effect=lambda: self.now[0]):
            with self.assertRaises(contracts.ContractError) as caught:
                self.channel.finish()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.channel.held.wait.assert_called_once()
        self.channel.logs.append.assert_not_called()
        self.assertIsNone(self.channel.observation)

    def test_finish_does_not_publish_when_observation_read_crosses_cutoff(self) -> None:
        def late_read():
            self.context.cancel(10.0)
            self.now[0] = 15.0
            return {'exitCodeUnsigned': 0}

        self.channel.child.stdin = SimpleNamespace(closed=True)
        self.channel.child.poll = lambda: 0
        self.channel.held = SimpleNamespace(wait=Mock(return_value=SimpleNamespace(read=late_read)))
        self.channel.observation, self.channel.threads, self.channel.pending = None, [], b''
        self.channel.logs = SimpleNamespace(append=Mock())
        with patch.object(task20_channel.time, 'monotonic', side_effect=lambda: self.now[0]):
            with self.assertRaises(contracts.ContractError) as caught:
                self.channel.finish()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.channel.logs.append.assert_not_called()
        self.assertIsNone(self.channel.observation)


@unittest.skipUnless(sys.platform == 'win32', 'requires the Windows retained-process handle')
class LiveReadPipeTests(_LiveReadFixture, unittest.TestCase):
    def test_real_private_pipe_discards_bytes_returning_after_cutoff(self) -> None:
        program = ('import sys;sys.stdin.buffer.read(1);'
                   'sys.stdout.buffer.write(b"late\\n");sys.stdout.buffer.flush()')
        child = subprocess.Popen([sys.executable, '-I', '-S', '-B', '-c', program],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        deadline = Deadline(time.monotonic() + 10, 0)
        cutoff = TighteningDeadline(deadline)
        exchange = None
        entered = threading.Event()
        original_read = os.read
        stdout_fd = child.stdout.fileno()

        def observed_read(fd, size):
            if fd == stdout_fd:
                entered.set()
            return original_read(fd, size)

        try:
            with self.assertRaises(contracts.ContractError) as caught:
                OwnedExchange(child, deadline, self.logs, 'control/private',
                              read_deadline=TighteningDeadline(Deadline(deadline.end + 1, 0)))
            self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
            with patch.object(task20_channel.os, 'read', side_effect=observed_read):
                exchange = OwnedExchange(child, deadline, self.logs, 'control/private', read_deadline=cutoff)
                self.assertTrue(entered.wait(3), 'original reader did not enter the pipe read')
                cutoff.shorten(Deadline(time.monotonic() - .1, 0))
                child.stdin.write(b'x')
                child.stdin.flush()
                child.wait(timeout=5)
                end = time.monotonic() + 3
                while not exchange.failures and time.monotonic() < end:
                    time.sleep(.01)
                self.assertTrue(exchange.failures)
                self.assertEqual(exchange.failures[0].code, 'BlockBudgetExceeded')
                self.assertEqual(SharedLogs(self.writer, 10_000).charged['manager'], 0)
                self.assertNotIn('control/private/stdout.raw', self.writer.paths)
                self.assertTrue(exchange.queue.empty())
                exchange.close(stop_deadline=Deadline(time.monotonic() + 2, 0))
                exchange = None
        finally:
            if child.poll() is None:
                child.terminate()
                child.wait(timeout=5)
            if exchange is not None:
                exchange.close(stop_deadline=Deadline(time.monotonic() + 2, 0))
            for stream in (child.stdin, child.stdout, child.stderr):
                if stream is not None and not stream.closed:
                    stream.close()


if __name__ == '__main__':
    unittest.main()
