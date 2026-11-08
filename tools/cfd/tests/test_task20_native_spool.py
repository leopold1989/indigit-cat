"""Native stage segment identity, retention and parser reconstruction fixtures."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import replace
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.cfd import contracts, task20_native_spool
from tools.cfd.task20_native_spool import NativeSpool, read_native_spool


class NativeSpoolTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix='task20-native-spool-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def test_exact_boundaries_split_and_reassemble_without_renaming(self) -> None:
        identities: set[tuple[int, int]] = set()
        with NativeSpool(self.root / 'checkMesh.stdout', 4, identities, lambda: None) as stdout, \
                NativeSpool(self.root / 'checkMesh.stderr', 4, identities, lambda: None) as stderr:
            stdout.write(b'ab', lambda: None)
            stdout.write(b'cdefghijk', lambda: None)
            stderr.write(b'12345678', lambda: None)
            stdout_segments = stdout.finish(lambda: None)
            stderr_segments = stderr.finish(lambda: None)
        self.assertEqual([part.path.name for part in stdout_segments],
                         ['checkMesh.stdout', 'checkMesh.stdout.00000001', 'checkMesh.stdout.00000002'])
        self.assertEqual([part.size for part in stdout_segments], [4, 4, 3])
        self.assertEqual([part.size for part in stderr_segments], [4, 4])
        self.assertEqual(read_native_spool(stdout_segments, 4, lambda: None), b'abcdefghijk')
        self.assertEqual(read_native_spool(stderr_segments, 4, lambda: None), b'12345678')
        self.assertEqual(len(identities), 5)
        self.assertEqual({path.name for path in self.root.iterdir()},
                         {part.path.name for part in (*stdout_segments, *stderr_segments)})

    def test_empty_stream_has_one_original_empty_segment(self) -> None:
        with NativeSpool(self.root / 'empty', 4, set(), lambda: None) as spool:
            segments = spool.finish(lambda: None)
        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0].size, 0)
        self.assertEqual(read_native_spool(segments, 4, lambda: None), b'')

    def test_sync_retains_open_segment_for_later_journal_records(self) -> None:
        base = self.root / 'native.events.jsonl'
        with NativeSpool(base, 4, set(), lambda: None) as spool:
            spool.write(b'abc', lambda: None)
            with patch.object(os, 'fsync', wraps=os.fsync) as fsync:
                spool.sync(lambda: None)
            fsync.assert_called_once()
            self.assertIsNotNone(spool.stream)
            self.assertEqual(spool.segments, [])
            spool.write(b'def', lambda: None)
            segments = spool.finish(lambda: None)
        self.assertEqual(read_native_spool(segments, 4, lambda: None), b'abcdef')

    def test_collision_preserves_both_originals_and_does_not_replace_next_segment(self) -> None:
        base = self.root / 'stdout'
        collision = self.root / 'stdout.00000001'
        collision.write_bytes(b'foreign')
        with NativeSpool(base, 4, set(), lambda: None) as spool:
            with self.assertRaises(FileExistsError):
                spool.write(b'abcde', lambda: None)
        self.assertEqual(base.read_bytes(), b'abcd')
        self.assertEqual(collision.read_bytes(), b'foreign')

    def test_changed_bytes_or_replaced_inode_are_rejected(self) -> None:
        for mutation in ('same-inode', 'replacement'):
            with self.subTest(mutation=mutation):
                base = self.root / mutation
                with NativeSpool(base, 4, set(), lambda: None) as spool:
                    spool.write(b'abcdef', lambda: None)
                    segments = spool.finish(lambda: None)
                if mutation == 'same-inode':
                    with base.open('r+b') as stream:
                        stream.write(b'WXYZ')
                else:
                    displaced = self.root / 'displaced'
                    base.rename(displaced)
                    base.write_bytes(b'abcd')
                    self.assertEqual(displaced.read_bytes(), b'abcd')
                with self.assertRaises(contracts.ContractError) as caught:
                    read_native_spool(segments, 4, lambda: None)
                self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
                self.assertEqual(segments[1].path.read_bytes(), b'ef')

    def test_missing_or_out_of_order_metadata_is_rejected(self) -> None:
        with NativeSpool(self.root / 'stdout', 4, set(), lambda: None) as spool:
            spool.write(b'abcdef', lambda: None)
            segments = spool.finish(lambda: None)
        for invalid in ((), tuple(reversed(segments)),
                        (replace(segments[0], size=3), segments[1]),
                        (segments[0], replace(segments[1], inode=segments[0].inode,
                                              device=segments[0].device))):
            with self.subTest(invalid=invalid), self.assertRaises(contracts.ContractError):
                read_native_spool(invalid, 4, lambda: None)

    def test_expired_finalization_preserves_written_bytes_without_success(self) -> None:
        expired = False
        original_fsync = os.fsync

        def check() -> None:
            if expired:
                raise contracts.ContractError('BlockBudgetExceeded', '', 'fixture deadline during fsync')

        def fsync(fd):
            nonlocal expired
            original_fsync(fd)
            expired = True

        with NativeSpool(self.root / 'stdout', 4, set(), lambda: None) as spool:
            spool.write(b'abc', lambda: None)
            with patch.object(os, 'fsync', fsync):
                with self.assertRaises(contracts.ContractError):
                    spool.finish(check)
            self.assertEqual(spool.segments, [])
        self.assertEqual((self.root / 'stdout').read_bytes(), b'abc')

    def test_short_write_fails_and_keeps_partial_original(self) -> None:
        class ShortWriter:
            def __init__(self, stream) -> None:
                self.stream = stream

            def fileno(self):
                return self.stream.fileno()

            def write(self, raw):
                return self.stream.write(raw[:2])

            def close(self):
                self.stream.close()

        with NativeSpool(self.root / 'stdout', 4, set(), lambda: None) as spool:
            spool.stream = ShortWriter(spool.stream)
            with self.assertRaisesRegex(OSError, 'Short native log write'):
                spool.write(b'abcd', lambda: None)
        self.assertEqual((self.root / 'stdout').read_bytes(), b'ab')

    def test_deadline_during_next_segment_open_prevents_its_first_write(self) -> None:
        base = self.root / 'stdout'
        segment = self.root / 'stdout.00000001'
        expired = False
        original_open = Path.open

        def check() -> None:
            if expired:
                raise contracts.ContractError('BlockBudgetExceeded', '', 'fixture deadline during segment open')

        def open_after_deadline(path, *args, **kwargs):
            nonlocal expired
            stream = original_open(path, *args, **kwargs)
            if path == segment:
                expired = True
            return stream

        with NativeSpool(base, 4, set(), lambda: None) as spool:
            spool.write(b'abcd', check)
            with patch.object(Path, 'open', open_after_deadline):
                with self.assertRaises(contracts.ContractError) as caught:
                    spool.write(b'e', check)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertTrue(expired)
        self.assertEqual(base.read_bytes(), b'abcd')
        self.assertEqual(segment.read_bytes(), b'')

    def test_deadline_during_first_segment_open_closes_and_preserves_original(self) -> None:
        base = self.root / 'stdout'
        expired = False
        opened = []
        original_open = Path.open

        def check() -> None:
            if expired:
                raise contracts.ContractError('BlockBudgetExceeded', '', 'fixture deadline during first open')

        def open_after_deadline(path, *args, **kwargs):
            nonlocal expired
            stream = original_open(path, *args, **kwargs)
            if path == base:
                opened.append(stream)
                expired = True
            return stream

        with patch.object(Path, 'open', open_after_deadline):
            with self.assertRaises(contracts.ContractError) as caught:
                with NativeSpool(base, 4, set(), check):
                    self.fail('expired segment open cannot succeed')
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(len(opened), 1)
        self.assertTrue(opened[0].closed)
        self.assertEqual(base.read_bytes(), b'')

    def test_deadline_during_identity_fstat_prevents_lstat_and_write(self) -> None:
        base = self.root / 'stdout'
        expired = False
        late_stats = []
        original_fstat, original_lstat = os.fstat, Path.lstat

        def check() -> None:
            if expired:
                raise contracts.ContractError('BlockBudgetExceeded', '', 'fixture deadline during fstat')

        with NativeSpool(base, 4, set(), lambda: None) as spool:
            fd = spool.stream.fileno()

            def fstat(target):
                nonlocal expired
                result = original_fstat(target)
                if target == fd:
                    expired = True
                return result

            def lstat(path):
                if expired and path == base:
                    late_stats.append(path)
                return original_lstat(path)

            with patch.object(os, 'fstat', fstat), patch.object(Path, 'lstat', lstat):
                with self.assertRaises(contracts.ContractError) as caught:
                    spool.write(b'x', check)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(late_stats, [])
        self.assertEqual(base.read_bytes(), b'')

    def test_deadline_during_identity_lstat_prevents_final_fsync(self) -> None:
        base = self.root / 'stdout'
        expired = False
        original_lstat = Path.lstat

        def check() -> None:
            if expired:
                raise contracts.ContractError('BlockBudgetExceeded', '', 'fixture deadline during lstat')

        def lstat(path):
            nonlocal expired
            result = original_lstat(path)
            if path == base:
                expired = True
            return result

        with NativeSpool(base, 4, set(), lambda: None) as spool:
            spool.write(b'abc', lambda: None)
            with patch.object(Path, 'lstat', lstat), patch.object(os, 'fsync') as fsync:
                with self.assertRaises(contracts.ContractError) as caught:
                    spool.finish(check)
            fsync.assert_not_called()
            self.assertEqual(spool.segments, [])
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(base.read_bytes(), b'abc')

    def test_deadline_during_segment_read_prevents_stat_and_next_segment(self) -> None:
        base = self.root / 'stdout'
        with NativeSpool(base, 4, set(), lambda: None) as spool:
            spool.write(b'abcdef', lambda: None)
            segments = spool.finish(lambda: None)

        expired = False
        opened = []
        late_stats = []
        original_open, original_lstat = task20_native_spool.locked_open, Path.lstat

        def check() -> None:
            if expired:
                raise contracts.ContractError('BlockBudgetExceeded', '', 'fixture deadline during segment read')

        @contextmanager
        def delayed_open(path):
            opened.append(path)
            with original_open(path) as source:
                class Reader:
                    def fileno(self):
                        return source.fileno()

                    def read(self, size):
                        nonlocal expired
                        raw = source.read(size)
                        expired = True
                        return raw
                yield Reader()

        def lstat(path):
            if expired and path == base:
                late_stats.append(path)
            return original_lstat(path)

        with patch.object(task20_native_spool, 'locked_open', delayed_open), \
                patch.object(Path, 'lstat', lstat):
            with self.assertRaises(contracts.ContractError) as caught:
                read_native_spool(segments, 4, check)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(opened, [base])
        self.assertEqual(late_stats, [])
        self.assertEqual(base.read_bytes(), b'abcd')
        self.assertEqual(segments[1].path.read_bytes(), b'ef')

    def test_per_file_limit_requires_positive_integer(self) -> None:
        for limit in (0, -1, True, 1.0):
            with self.subTest(limit=limit), self.assertRaises(contracts.ContractError):
                NativeSpool(self.root / 'stdout', limit, set(), lambda: None)
        self.assertEqual(list(self.root.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
