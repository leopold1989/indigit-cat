"""Original deadline and identity checks during logical-writer recovery."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job
from tools.cfd.task20_protocol import Deadline, TighteningDeadline


class _Reader:
    def __init__(self, stream, now, reads):
        self.stream, self.now, self.reads = stream, now, reads

    def __getattr__(self, name):
        return getattr(self.stream, name)

    def read(self, size=-1):
        self.reads.append(size)
        raw = self.stream.read(size)
        self.now[0] = 10.0
        return raw


class ReopenDeadlineTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='task20-reopen-deadline-')
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.run_id, self.nonce = str(uuid.uuid4()), str(uuid.uuid4())
        self.writer = job.LogicalWriter(self.base / 'run', 2_000_000, 10_000,
                                        self.run_id, 0, self.nonce)
        self.now = [5.0]
        self.deadline = Deadline(10.0, 0)

    def reopen(self, **kwargs):
        return job.LogicalWriter(self.writer.root, 2_000_000, 10_000, self.run_id, 0,
                                 self.nonce, create=False, deadline=self.deadline, **kwargs)

    def assert_expired(self, operation):
        with self.assertRaises(contracts.ContractError) as caught:
            operation()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')

    def test_journal_replay_stops_after_header_parse_crosses_deadline(self):
        self.writer.write('first.bin', b'first')
        self.writer.write('second.bin', b'second')
        parse = job.strict_json
        parsed = []

        def late_parse(raw):
            value = parse(raw)
            parsed.append(raw)
            self.now[0] = 10.0
            return value

        with patch.object(job.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(job, 'strict_json', side_effect=late_parse):
            self.assert_expired(self.reopen)
        self.assertEqual(len(parsed), 1)
        journal = self.writer.root / 'journal.jsonl'
        moved = self.base / 'released-journal.jsonl'
        journal.replace(moved)
        moved.replace(journal)

    def test_artifact_replay_stops_after_first_late_chunk(self):
        self.writer.write('data.bin', b'x' * 200_000)
        target = self.writer.root / 'data.bin'
        opened = contracts.locked_open
        reads = []

        @contextmanager
        def late_open(path):
            with opened(path) as stream:
                yield _Reader(stream, self.now, reads) if path == target else stream

        with patch.object(job.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(contracts, 'locked_open', side_effect=late_open):
            self.assert_expired(self.reopen)
        self.assertEqual(reads, [65_536])
        self.assertEqual(target.stat().st_size, 200_000)

    def test_artifact_replay_observes_a_shortened_original_deadline(self):
        self.writer.write('data.bin', b'x' * 200_000)
        target = self.writer.root / 'data.bin'
        opened = contracts.locked_open
        reads = []
        self.deadline = TighteningDeadline(Deadline(100.0, 0))

        class ShorteningReader(_Reader):
            def read(inner, size=-1):
                raw = super().read(size)
                self.deadline.shorten(Deadline(10.0, 0))
                return raw

        @contextmanager
        def late_open(path):
            with opened(path) as stream:
                yield ShorteningReader(stream, self.now, reads) if path == target else stream

        with patch.object(job.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(contracts, 'locked_open', side_effect=late_open):
            self.assert_expired(self.reopen)
        self.assertEqual(reads, [65_536])

    def test_empty_artifact_open_crossing_deadline_does_not_start_read(self):
        self.writer.write('empty.bin', b'')
        target = self.writer.root / 'empty.bin'
        opened = contracts.locked_open
        reads = []

        @contextmanager
        def late_open(path):
            with opened(path) as stream:
                if path == target:
                    self.now[0] = 10.0
                    yield _Reader(stream, self.now, reads)
                else:
                    yield stream

        with patch.object(job.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(contracts, 'locked_open', side_effect=late_open):
            self.assert_expired(self.reopen)
        self.assertEqual(reads, [])

    def test_empty_artifact_close_crossing_deadline_does_not_scan_directory(self):
        self.writer.write('empty.bin', b'')
        target = self.writer.root / 'empty.bin'
        opened = contracts.locked_open

        @contextmanager
        def late_close(path):
            with opened(path) as stream:
                yield stream
                if path == target:
                    self.now[0] = 10.0

        with patch.object(job.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(contracts, 'locked_open', side_effect=late_close), \
                patch.object(Path, 'rglob', side_effect=AssertionError('late directory scan')):
            self.assert_expired(self.reopen)

    def test_publication_replay_stops_after_first_late_event(self):
        intent = {'opId': 'one', 'outcome': 'intent', 'source': 'before', 'target': 'after'}
        committed = dict(intent, outcome='committed')
        self.writer.write('control/publications.jsonl', contracts.encoded(intent) + contracts.encoded(committed))
        parse = job.strict_json
        events = []

        def late_parse(raw):
            value = parse(raw)
            if 'source' in value and value.get('outcome') in ('intent', 'committed'):
                events.append(value['outcome'])
                self.now[0] = 10.0
            return value

        with patch.object(job.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(job, 'strict_json', side_effect=late_parse):
            self.assert_expired(self.reopen)
        self.assertEqual(events, ['intent'])

    def test_changed_publication_bytes_are_rejected_before_interpretation(self):
        intent = {'opId': 'one', 'outcome': 'intent', 'source': 'before', 'target': 'after'}
        committed = dict(intent, outcome='committed')
        raw = contracts.encoded(intent) + contracts.encoded(committed)
        self.writer.write('control/publications.jsonl', raw)
        (self.writer.root / 'control' / 'publications.jsonl').write_bytes(raw.replace(b'before', b'b3fore'))
        parse = job.strict_json
        events = []

        def observe_parse(data):
            value = parse(data)
            if 'source' in value:
                events.append(value)
            return value

        with patch.object(job.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(job, 'strict_json', side_effect=observe_parse):
            with self.assertRaises(job.ServiceFailure) as caught:
                self.reopen()
        self.assertEqual(caught.exception.code, 8)
        self.assertEqual(events, [])

    def test_directory_enumeration_stops_after_first_late_entry(self):
        self.writer.write('first.bin', b'first')
        self.writer.write('second.bin', b'second')
        original = Path.rglob
        visited = []

        def late_rglob(path, pattern):
            for entry in original(path, pattern):
                visited.append(entry)
                self.now[0] = 10.0
                yield entry

        with patch.object(job.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(Path, 'rglob', late_rglob):
            self.assert_expired(self.reopen)
        self.assertEqual(len(visited), 1)

    def test_held_service_original_is_read_in_deadline_bounded_chunks(self):
        relative = 'service-control/active.claim'
        handle = (self.base / 'claim').open('w+b', buffering=0)
        self.addCleanup(handle.close)
        self.writer.service_handles[relative] = handle
        self.writer.write(relative, b'x' * 200_000)
        reads = []
        wrapped = _Reader(handle, self.now, reads)

        with patch.object(job.time, 'monotonic', side_effect=lambda: self.now[0]):
            self.assert_expired(lambda: self.reopen(service_handles={relative: wrapped}))
        self.assertEqual(reads, [65_536])
        self.assertFalse(handle.closed)

    def test_reopen_rejects_replaced_committed_inode_even_if_bytes_match(self):
        self.writer.write('data.bin', b'original')
        target = self.writer.root / 'data.bin'
        target.replace(self.base / 'original.bin')
        target.write_bytes(b'original')
        with patch.object(job.time, 'monotonic', side_effect=lambda: self.now[0]):
            with self.assertRaises((job.ServiceFailure, contracts.ContractError)) as caught:
                self.reopen()
        if isinstance(caught.exception, contracts.ContractError):
            self.assertEqual(caught.exception.code, 'IdentityMismatch')
        else:
            self.assertEqual(caught.exception.code, 8)
        self.assertEqual(target.read_bytes(), b'original')

    def test_reopen_with_original_deadline_preserves_committed_state(self):
        self.writer.write('first.bin', b'first')
        self.writer.write('second.bin', b'second')
        with patch.object(job.time, 'monotonic', side_effect=lambda: self.now[0]):
            reopened = self.reopen()
        self.assertEqual(reopened.paths, self.writer.paths)
        self.assertEqual(reopened.file_ids, self.writer.file_ids)
        self.assertEqual(reopened.committed, self.writer.committed)
        self.assertFalse(reopened.poisoned)


if __name__ == '__main__':
    unittest.main()
