"""Native journal writes stop at the original or shortened cancellation boundary."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.cfd import contracts, linux_job
from tools.cfd.task20_native_spool import NativeSpool, read_native_spool
from tools.cfd.task20_protocol import Deadline


class NativeJournalDeadlineTests(unittest.TestCase):
    def test_journal_open_crossing_deadline_leaves_empty_original(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'native.events.jsonl'
            expired = False
            real_open = Path.open

            def open_after_deadline(target, *args, **kwargs):
                nonlocal expired
                stream = real_open(target, *args, **kwargs)
                if target == path:
                    expired = True
                return stream

            def check():
                if expired:
                    raise contracts.ContractError('BlockBudgetExceeded', '', 'fixture open')

            with patch.object(Path, 'open', open_after_deadline), patch.object(os, 'fsync') as fsync:
                with self.assertRaises(contracts.ContractError):
                    with NativeSpool(path, 64, set(), check):
                        self.fail('journal open crossed the original deadline')
            self.assertEqual(path.read_bytes(), b'')
            fsync.assert_not_called()

    def test_journal_write_crossing_deadline_keeps_bytes_without_fsync(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'native.events.jsonl'
            expired = False
            charges = []

            class DelayedWrite:
                def __init__(self, stream):
                    self.stream = stream

                def close(self):
                    self.stream.close()

                def fileno(self):
                    return self.stream.fileno()

                def write(self, raw):
                    nonlocal expired
                    count = self.stream.write(raw)
                    expired = True
                    return count

            def check():
                if expired:
                    raise contracts.ContractError('BlockBudgetExceeded', '', 'fixture write')

            with NativeSpool(path, 64, set(), check) as spool:
                spool.stream = DelayedWrite(spool.stream)
                with patch.object(os, 'fsync') as fsync:
                    with self.assertRaises(contracts.ContractError):
                        linux_job._append_native_journal(spool, b'first\n', check, charges.append)
            self.assertEqual(path.read_bytes(), b'first\n')
            self.assertEqual(charges, [b'first\n'])
            fsync.assert_not_called()

    def test_journal_fsync_crossing_deadline_is_not_reported_successful(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'native.events.jsonl'
            expired = False
            real_fsync = os.fsync

            def sync_after_deadline(fd):
                nonlocal expired
                real_fsync(fd)
                expired = True

            def check():
                if expired:
                    raise contracts.ContractError('BlockBudgetExceeded', '', 'fixture fsync')

            with NativeSpool(path, 64, set(), check) as spool:
                with patch.object(os, 'fsync', side_effect=sync_after_deadline):
                    with self.assertRaises(contracts.ContractError):
                        linux_job._append_native_journal(spool, b'first\n', check, lambda _: None)
            self.assertEqual(path.read_bytes(), b'first\n')

    def test_journal_short_write_is_not_flushed_or_reported_successful(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'native.events.jsonl'

            class ShortWrite:
                def __init__(self, stream):
                    self.stream = stream

                def close(self):
                    self.stream.close()

                def fileno(self):
                    return self.stream.fileno()

                def write(self, raw):
                    return self.stream.write(raw[:2])

            with NativeSpool(path, 64, set(), lambda: None) as spool:
                spool.stream = ShortWrite(spool.stream)
                with patch.object(os, 'fsync') as fsync:
                    with self.assertRaisesRegex(OSError, 'Short native log write'):
                        linux_job._append_native_journal(spool, b'first\n', lambda: None, lambda _: None)
            self.assertEqual(path.read_bytes(), b'fi')
            fsync.assert_not_called()

    def test_timely_native_journal_appends_in_order(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'native.events.jsonl'
            with NativeSpool(path, 4, set(), lambda: None) as spool:
                linux_job._append_native_journal(spool, b'first\n', lambda: None, lambda _: None)
                linux_job._append_native_journal(spool, b'second\n', lambda: None, lambda _: None)
                segments = spool.finish(lambda: None)
            self.assertEqual(read_native_spool(segments, 4, lambda: None), b'first\nsecond\n')

    def test_journal_chunks_are_precharged_before_segmented_original_writes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'native.events.jsonl'
            raw = b'a' * 65537
            charges = []
            with NativeSpool(path, 32768, set(), lambda: None) as spool:
                def precharge(chunk):
                    written = sum(segment.size for segment in spool.segments) + spool.size
                    self.assertEqual(written, sum(len(item) for item in charges))
                    charges.append(chunk)
                linux_job._append_native_journal(spool, raw, lambda: None, precharge)
                segments = spool.finish(lambda: None)
            self.assertEqual([len(chunk) for chunk in charges], [65536, 1])
            self.assertEqual(read_native_spool(segments, 32768, lambda: None), raw)

    def test_failed_journal_precharge_does_not_write_or_sync_original(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'native.events.jsonl'
            def reject(_raw):
                raise contracts.ContractError('LogBudgetExceeded', '', 'fixture grant')
            with NativeSpool(path, 64, set(), lambda: None) as spool:
                with patch.object(os, 'fsync') as fsync:
                    with self.assertRaises(contracts.ContractError) as caught:
                        linux_job._append_native_journal(spool, b'first\n', lambda: None, reject)
            self.assertEqual(caught.exception.code, 'LogBudgetExceeded')
            self.assertEqual(path.read_bytes(), b'')
            fsync.assert_not_called()

    def test_deadline_after_journal_precharge_prevents_original_write(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'native.events.jsonl'
            expired = False
            charges = []

            def check():
                if expired:
                    raise contracts.ContractError('BlockBudgetExceeded', '', 'fixture after ACK')

            def precharge(raw):
                nonlocal expired
                charges.append(raw)
                expired = True

            with NativeSpool(path, 64, set(), check) as spool:
                with patch.object(os, 'fsync') as fsync:
                    with self.assertRaises(contracts.ContractError):
                        linux_job._append_native_journal(spool, b'first\n', check, precharge)
            self.assertEqual(charges, [b'first\n'])
            self.assertEqual(path.read_bytes(), b'')
            fsync.assert_not_called()

    def test_journal_cancellation_uses_shorter_bound_and_rejects_pending_boundary(self) -> None:
        clock = {'now': 7}
        session = SimpleNamespace(gate=SimpleNamespace(cancel_deadline=Deadline(8, 0)))
        lease = SimpleNamespace(cancel=True)
        with patch('tools.cfd.linux_job.time.monotonic', side_effect=lambda: clock['now']):
            linux_job._check_native_journal_deadline(10, session, lease)
            clock['now'] = 8
            with self.assertRaises(contracts.ContractError) as caught:
                linux_job._check_native_journal_deadline(10, session, lease)
            self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
            clock['now'] = 7
            session.gate.cancel_deadline = None
            with self.assertRaises(contracts.ContractError) as caught:
                linux_job._check_native_journal_deadline(10, session, lease)
            self.assertEqual(caught.exception.code, 'Cancelled')
            lease.cancel = False
            clock['now'] = 10
            with self.assertRaises(contracts.ContractError) as caught:
                linux_job._check_native_journal_deadline(10, session, lease)
            self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
