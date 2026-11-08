"""Deadline and control polling while inspecting an owned journal original."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job
from tools.cfd.task20_protocol import Deadline


class _Reader:
    def __init__(self, stream, reads, on_read):
        self.stream, self.reads, self.on_read = stream, reads, on_read

    def __getattr__(self, name):
        return getattr(self.stream, name)

    def read(self, size=-1):
        raw = self.stream.read(size)
        self.reads.append(size)
        self.on_read(raw)
        return raw


class InspectDeadlineTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='task20-inspect-deadline-')
        self.addCleanup(temporary.cleanup)
        self.writer = job.LogicalWriter(Path(temporary.name) / 'run', 500_000, 10_000,
                                        str(uuid.uuid4()), 0, str(uuid.uuid4()))
        self.now = [5.0]
        self.deadline = Deadline(10.0, 0)

    def check(self):
        return self.deadline.remaining(self.now[0])

    def assert_expired(self, operation):
        with self.assertRaises(contracts.ContractError) as caught:
            operation()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')

    def test_empty_original_open_crossing_cutoff_does_not_read(self):
        self.writer.write('empty.bin', b'')
        original_open = self.writer._open_file
        reads = []

        @contextmanager
        def late_open(path, **kwargs):
            with original_open(path, **kwargs) as stream:
                self.now[0] = 10.0
                yield _Reader(stream, reads, lambda _raw: None)

        with patch.object(self.writer, '_open_file', side_effect=late_open):
            self.assert_expired(lambda: self.writer.inspect_original('empty.bin', check=self.check))
        self.assertEqual(reads, [])

    def test_empty_original_eof_crossing_cutoff_cannot_succeed(self):
        self.writer.write('empty.bin', b'')
        original_open = self.writer._open_file
        reads = []

        @contextmanager
        def late_read(path, **kwargs):
            with original_open(path, **kwargs) as stream:
                yield _Reader(stream, reads, lambda _raw: self.now.__setitem__(0, 10.0))

        with patch.object(self.writer, '_open_file', side_effect=late_read):
            self.assert_expired(lambda: self.writer.inspect_original('empty.bin', check=self.check))
        self.assertEqual(reads, [32_768])

    def test_original_close_crossing_cutoff_cannot_succeed(self):
        self.writer.write('empty.bin', b'')
        original_open = self.writer._open_file

        @contextmanager
        def late_close(path, **kwargs):
            with original_open(path, **kwargs) as stream:
                yield stream
            self.now[0] = 10.0

        with patch.object(self.writer, '_open_file', side_effect=late_close):
            self.assert_expired(lambda: self.writer.inspect_original('empty.bin', check=self.check))

    def test_control_callback_is_never_called_while_writer_mutex_is_held(self):
        self.writer.write('data.bin', b'data')
        observations = []

        def check():
            available = self.writer.mutex.acquire(blocking=False)
            observations.append(available)
            if available:
                self.writer.mutex.release()
            return self.check()

        result = self.writer.inspect_original('data.bin', check=check)
        self.assertEqual((result.bytes, result.sha256), self.writer.paths['data.bin'])
        self.assertTrue(observations)
        self.assertTrue(all(observations))

    def test_control_callback_can_write_a_different_original_between_chunks(self):
        self.writer.write('data.bin', b'x' * 70_000)
        original_open = self.writer._open_file
        reads, written = [], []

        @contextmanager
        def observe_reads(path, **kwargs):
            with original_open(path, **kwargs) as stream:
                yield _Reader(stream, reads, lambda _raw: None)

        def write_other():
            if reads and not written:
                available = self.writer.mutex.acquire(blocking=False)
                self.assertTrue(available, 'callback must not hold the writer mutex')
                self.writer.mutex.release()
                self.writer.write('other.bin', b'other')
                written.append(True)
            return self.check()

        with patch.object(self.writer, '_open_file', side_effect=observe_reads):
            result = self.writer.inspect_original('data.bin', check=write_other)
        self.assertEqual((result.bytes, result.sha256), self.writer.paths['data.bin'])
        self.assertEqual(written, [True])
        self.assertEqual((self.writer.root / 'other.bin').read_bytes(), b'other')

    def test_explicit_deadline_stops_after_first_late_chunk(self):
        self.writer.write('data.bin', b'x' * 70_000)
        original_open = self.writer._open_file
        reads = []

        @contextmanager
        def late_read(path, **kwargs):
            with original_open(path, **kwargs) as stream:
                yield _Reader(stream, reads, lambda _raw: self.now.__setitem__(0, 10.0))

        with patch.object(job.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(self.writer, '_open_file', side_effect=late_read):
            self.assert_expired(lambda: self.writer.inspect_original('data.bin', deadline=self.deadline))
        self.assertEqual(reads, [32_768])

    def test_waiting_for_writer_polls_original_cutoff(self):
        self.writer.write('empty.bin', b'')
        started, finished = threading.Event(), threading.Event()
        outcomes = []
        self.writer.mutex.acquire()

        def inspect():
            started.set()
            try:
                self.writer.inspect_original('empty.bin', check=self.check)
            except BaseException as exc:
                outcomes.append(exc)
            finally:
                finished.set()

        thread = threading.Thread(target=inspect)
        try:
            thread.start()
            self.assertTrue(started.wait(1))
            self.now[0] = 10.0
            completed_before_release = finished.wait(.5)
        finally:
            self.writer.mutex.release()
            thread.join(2)
        self.assertFalse(thread.is_alive())
        self.assertTrue(completed_before_release)
        self.assertEqual(len(outcomes), 1)
        self.assertIsInstance(outcomes[0], contracts.ContractError)
        self.assertEqual(outcomes[0].code, 'BlockBudgetExceeded')

    def test_changed_writer_version_between_chunks_is_rejected(self):
        self.writer.write('data.bin', b'x' * 70_000)
        original_open = self.writer._open_file
        reads = []
        changed = []

        @contextmanager
        def observe_reads(path, **kwargs):
            with original_open(path, **kwargs) as stream:
                yield _Reader(stream, reads, lambda _raw: None)

        def change_after_first_read():
            if reads and not changed and self.writer.mutex.acquire(blocking=False):
                try:
                    length, sha = self.writer.paths['data.bin']
                    self.writer.paths['data.bin'] = (length + 1, sha)
                    changed.append(True)
                finally:
                    self.writer.mutex.release()
            return self.check()

        with patch.object(self.writer, '_open_file', side_effect=observe_reads):
            with self.assertRaises(job.ServiceFailure) as caught:
                self.writer.inspect_original('data.bin', check=change_after_first_read)
        self.assertEqual(caught.exception.code, 8)
        self.assertEqual(changed, [True])
        self.assertEqual(reads, [32_768])


if __name__ == '__main__':
    unittest.main()
