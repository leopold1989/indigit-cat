"""Real filesystem regressions for the Windows logical writer; no CFD execution."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import BinaryIO, Callable
import unittest
from unittest.mock import patch

from tools.cfd import job
from tools.cfd.tests.test_job_contract import preserved_root


class WriterSecurityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = preserved_root(self._testMethodName)
        self.writer = job.LogicalWriter(self.root / 'spool', 100000, 1000, 'run', 0, 'nonce')
        self.writer.write('data.raw', b'prefix')

    def observe(self, path: Path, error: Exception | None) -> None:
        record = {'outsidePath': str(path), 'outsideBytesHex': path.read_bytes().hex(),
                  'outsideLinks': path.stat().st_nlink, 'failure': str(error),
                  'failureType': type(error).__name__ if error else None,
                  'failureCode': getattr(error,'code',None), 'winerror': getattr(error,'winerror',None),
                  'poisoned': self.writer.poisoned, 'pending': self.writer.pending}
        (self.root / 'observation.json').write_text(json.dumps(record, indent=2), encoding='utf-8')

    def rejected_unchanged(self, outside: Path, original: bytes, action: Callable[[], None | job.LogicalWriter]) -> None:
        error = None
        try:
            action()
        except (job.ServiceFailure, OSError) as exc:
            error = exc
        self.observe(outside, error)
        self.assertEqual(outside.read_bytes(), original, 'outside bytes changed before rejection')
        self.assertIsNotNone(error, 'unsafe writer operation was accepted')

    def test_append_hardlink_cannot_mutate_outside_file(self) -> None:
        outside = self.root / 'outside.raw'
        outside.write_bytes(b'prefix')
        target = self.writer.root / 'data.raw'
        target.unlink()
        os.link(outside, target)
        self.rejected_unchanged(outside, b'prefix', lambda: self.writer.write('data.raw', b'-escape', append=True))

    def test_journal_hardlink_cannot_mutate_outside_file(self) -> None:
        journal = self.writer.root / 'journal.jsonl'
        outside = self.root / 'outside-journal.jsonl'
        original = journal.read_bytes()
        journal.replace(outside)
        os.link(outside, journal)
        self.rejected_unchanged(outside, original, lambda: self.writer.write('new.raw', b'escape'))

    def test_same_length_identity_replacement_is_rejected(self) -> None:
        target = self.writer.root / 'data.raw'
        outside = self.root / 'original.raw'
        target.replace(outside)
        target.write_bytes(b'prefix')
        self.rejected_unchanged(target, b'prefix', lambda: self.writer.write('data.raw', b'-escape', append=True))

    def test_legitimate_append_nested_create_and_reopen(self) -> None:
        self.writer.write('data.raw', b'-valid', append=True)
        self.writer.write('nested/data.raw', b'new')
        reopened = job.LogicalWriter(self.writer.root, 100000, 1000, 'run', 0, 'nonce', create=False)
        reopened.write('data.raw', b'-reopened', append=True)
        self.assertEqual((self.writer.root/'data.raw').read_bytes(), b'prefix-valid-reopened')
        self.assertFalse(reopened.poisoned)
        self.assertEqual(reopened.pending, 0)
        self.assertEqual(reopened.committed, reopened.usage()['logicalLive_bytes'])

    def symlink_or_blocked(self, target: Path, outside: Path, directory: bool = False) -> None:
        try:
            target.symlink_to(outside, target_is_directory=directory)
        except OSError as exc:
            if exc.winerror != 1314:
                raise
            (self.root/'blocked.json').write_text(json.dumps({'status':'blocked','winerror':exc.winerror,'reason':str(exc)}),encoding='utf-8')
            self.skipTest('BLOCKED: Windows symbolic-link privilege unavailable (1314)')

    def test_append_symlink_cannot_mutate_outside_file(self) -> None:
        outside = self.root/'outside.raw'; outside.write_bytes(b'prefix')
        target = self.writer.root/'data.raw'; target.unlink()
        self.symlink_or_blocked(target, outside)
        self.rejected_unchanged(outside,b'prefix',lambda:self.writer.write('data.raw',b'-escape',append=True))

    def test_parent_symlink_cannot_create_outside_file(self) -> None:
        outside = self.root/'outside'; outside.mkdir()
        self.symlink_or_blocked(self.writer.root/'alias',outside,True)
        error = None
        try:
            self.writer.write('alias/escaped.raw',b'escape')
        except (job.ServiceFailure,OSError) as exc:
            error = exc
        (self.root/'observation.json').write_text(json.dumps({'failure':str(error),'outsideFiles':[p.name for p in outside.iterdir()]}),encoding='utf-8')
        self.assertEqual(list(outside.iterdir()),[])
        self.assertIsNotNone(error)

    @unittest.skipUnless(os.name == 'nt', 'Windows sharing semantics')
    def test_reservation_flush_race_replacement_is_blocked_by_handle(self) -> None:
        target = self.writer.root/'data.raw'
        moved = self.root/'original.raw'
        real_flush = job.flush_file
        raced = False
        denied = []
        def replace_after_reservation(stream: BinaryIO) -> None:
            nonlocal raced
            real_flush(stream)
            if not raced:
                raced = True
                try:
                    target.replace(moved)
                except OSError as exc:
                    denied.append(exc.winerror)
                else:
                    target.write_bytes(b'prefix')
        with patch('tools.cfd.job.flush_file',side_effect=replace_after_reservation):
            self.writer.write('data.raw',b'-valid',append=True)
        (self.root/'race.json').write_text(json.dumps({'raced':raced,'denied':denied,'moved':moved.exists()}),encoding='utf-8')
        self.assertTrue(raced)
        self.assertEqual(denied,[32])
        self.assertFalse(moved.exists())
        self.assertEqual(target.read_bytes(),b'prefix-valid')
        target.replace(moved)  # The operation's handle has now been released.

    def test_journal_same_length_identity_replacement_is_rejected(self) -> None:
        journal = self.writer.root/'journal.jsonl'
        original = journal.read_bytes()
        journal.replace(self.root/'old-journal.jsonl')
        journal.write_bytes(original)
        self.rejected_unchanged(journal,original,lambda:self.writer.write('new.raw',b'escape'))

    def test_reopened_append_retains_committed_file_identity(self) -> None:
        reopened = job.LogicalWriter(self.writer.root,100000,1000,'run',0,'nonce',create=False)
        target = self.writer.root/'data.raw'
        target.replace(self.root/'old-data.raw')
        target.write_bytes(b'prefix')
        self.rejected_unchanged(target,b'prefix',lambda:reopened.write('data.raw',b'-escape',append=True))

    def test_create_race_hardlink_is_never_opened_or_truncated(self) -> None:
        outside = self.root/'outside.raw'; outside.write_bytes(b'protected')
        target = self.writer.root/'new.raw'
        real_flush = job.flush_file
        raced = False
        def insert_after_reservation(stream: BinaryIO) -> None:
            nonlocal raced
            real_flush(stream)
            if not raced:
                raced = True
                os.link(outside,target)
        with patch('tools.cfd.job.flush_file',side_effect=insert_after_reservation):
            self.rejected_unchanged(outside,b'protected',lambda:self.writer.write('new.raw',b'escape'))
        self.assertTrue(raced)
        self.assertTrue(self.writer.poisoned)
        self.assertGreater(self.writer.pending,0)

    def test_root_identity_replacement_is_rejected_before_journal_write(self) -> None:
        moved = self.root/'old-spool'
        self.writer.root.replace(moved)
        self.writer.root.mkdir()
        original = (moved/'journal.jsonl').read_bytes()
        journal = self.writer.root/'journal.jsonl'; journal.write_bytes(original)
        self.rejected_unchanged(journal,original,lambda:self.writer.write('new.raw',b'escape'))
        self.assertFalse((self.writer.root/'new.raw').exists())

    def test_bootstrap_collision_never_truncates_external_hardlink(self) -> None:
        outside = self.root/'outside.raw'; outside.write_bytes(b'protected')
        new_root = self.root/'bootstrap'
        real_mkdir = Path.mkdir
        def inject_after_mkdir(path: Path, mode: int = 0o777, parents: bool = False, exist_ok: bool = False) -> None:
            result = real_mkdir(path,mode=mode,parents=parents,exist_ok=exist_ok)
            if path == new_root:
                os.link(outside,new_root/'journal.jsonl')
            return result
        with patch.object(Path,'mkdir',inject_after_mkdir):
            self.rejected_unchanged(outside,b'protected',lambda:job.LogicalWriter(new_root,100000,1000,'run',0,'nonce'))

    def test_journal_symlink_cannot_mutate_outside_file(self) -> None:
        journal = self.writer.root/'journal.jsonl'
        original = journal.read_bytes()
        outside = self.root/'outside-journal.jsonl'; journal.replace(outside)
        self.symlink_or_blocked(journal,outside)
        self.rejected_unchanged(outside,original,lambda:self.writer.write('new.raw',b'escape'))

    @unittest.skipUnless(os.name == 'nt', 'Windows sharing semantics')
    def test_ancestor_and_journal_replacement_are_blocked_during_transaction(self) -> None:
        real_flush = job.flush_file
        denied = []
        def attempt_replacements(stream: BinaryIO) -> None:
            real_flush(stream)
            if not denied:
                for path in (self.writer.root,self.writer.root/'journal.jsonl'):
                    try:
                        path.replace(self.root/(path.name+'-moved'))
                    except OSError as exc:
                        denied.append(exc.winerror)
        with patch('tools.cfd.job.flush_file',side_effect=attempt_replacements):
            self.writer.write('new.raw',b'valid')
        (self.root/'race.json').write_text(json.dumps({'denied':denied}),encoding='utf-8')
        self.assertEqual(len(denied),2)
        self.assertIn(denied[0],(5,32))  # Windows reports directory denial as access denied or sharing violation.
        self.assertEqual(denied[1],32)
        self.assertEqual((self.writer.root/'new.raw').read_bytes(),b'valid')

    def test_rejection_closes_handles_and_allows_legitimate_no_replace_publication(self) -> None:
        outside = self.root/'outside.raw'; outside.write_bytes(b'prefix')
        target = self.writer.root/'data.raw'; target.unlink(); os.link(outside,target)
        self.rejected_unchanged(outside,b'prefix',lambda:self.writer.write('data.raw',b'escape',append=True))
        target.unlink()
        moved = self.root/'published'
        job.rename_no_replace(self.writer.root,moved)
        self.assertTrue((moved/'journal.jsonl').is_file())
        self.assertEqual(outside.read_bytes(),b'prefix')

    @unittest.skipUnless(os.name == 'nt', 'Windows sharing semantics')
    def test_hardlink_added_after_reservation_is_rejected_before_data_write(self) -> None:
        target = self.writer.root/'data.raw'
        outside = self.root/'outside.raw'
        real_flush = job.flush_file
        attempted = False
        def link_after_reservation(stream: BinaryIO) -> None:
            nonlocal attempted
            real_flush(stream)
            if not attempted:
                attempted = True
                os.link(target,outside)
        with patch('tools.cfd.job.flush_file',side_effect=link_after_reservation):
            self.rejected_unchanged(outside,b'prefix',lambda:self.writer.write('data.raw',b'-escape',append=True))
        self.assertTrue(attempted)
        self.assertTrue(self.writer.poisoned)
        self.assertGreater(self.writer.pending,0)
        self.assertEqual(target.read_bytes(),b'prefix')

    @unittest.skipUnless(os.name == 'nt', 'Windows hardlink semantics')
    def test_journal_hardlink_added_after_data_write_is_rejected_before_commit(self) -> None:
        outside = self.root/'outside-journal.jsonl'
        journal = self.writer.root/'journal.jsonl'
        real_flush = job.flush_file
        original = []
        calls = 0
        # The exclusive journal cannot be read while held. Capture its bytes
        # through the operation's actual descriptor instead.
        def capture_after_target_flush(stream: BinaryIO) -> None:
            nonlocal calls
            real_flush(stream)
            calls += 1
            if calls == 1:
                if stream.readable():
                    offset = stream.tell()
                    stream.seek(0); original.append(stream.read()); stream.seek(offset)
                else:
                    original.append(journal.read_bytes())
            if calls == 2:
                os.link(journal,outside)
        with patch('tools.cfd.job.flush_file',side_effect=capture_after_target_flush):
            error = None
            try:
                self.writer.write('data.raw',b'-valid',append=True)
            except job.ServiceFailure as exc:
                error = exc
        self.observe(outside,error)
        self.assertIsNotNone(error)
        self.assertEqual(outside.read_bytes(),original[0])
        self.assertTrue(self.writer.poisoned)

    def test_reopen_identity_failure_closes_journal_even_with_traceback_retained(self) -> None:
        caught = None
        try:
            job.LogicalWriter(self.writer.root,100000,1000,'wrong-run',0,'nonce',create=False)
        except job.ServiceFailure as exc:
            caught = exc
        self.assertIsNotNone(caught)
        self.assertIsNotNone(caught.__traceback__)
        journal = self.writer.root/'journal.jsonl'
        journal.replace(self.root/'released-journal.jsonl')
        self.assertFalse(journal.exists())

    @unittest.skipUnless(os.name == 'nt', 'Windows native handle ownership')
    def test_native_handle_transfer_failure_does_not_leak_handles(self) -> None:
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.GetProcessHandleCount.argtypes = (wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD))
        def handle_count() -> int:
            count = wintypes.DWORD()
            if not kernel.GetProcessHandleCount(kernel.GetCurrentProcess(),ctypes.byref(count)):
                raise ctypes.WinError(ctypes.get_last_error())
            return count.value
        before = handle_count()
        with patch('msvcrt.open_osfhandle',side_effect=OSError(24,'injected CRT transfer failure')):
            with self.assertRaises(OSError):
                self.writer.write('data.raw',b'escape',append=True)
        after = handle_count()
        (self.root/'handles.json').write_text(json.dumps({'before':before,'after':after}),encoding='utf-8')
        self.assertEqual(before,after)
        (self.writer.root/'data.raw').replace(self.root/'released-data.raw')

    def test_fdopen_failure_releases_transferred_descriptor(self) -> None:
        with patch('tools.cfd.job.os.fdopen',side_effect=OSError(24,'injected stream construction failure')):
            with self.assertRaises(OSError):
                self.writer.write('data.raw',b'escape',append=True)
        (self.writer.root/'data.raw').replace(self.root/'released-data.raw')

    def test_bootstrap_flush_failure_releases_journal_and_ancestors(self) -> None:
        new_root = self.root/'bootstrap'
        caught = None
        with patch('tools.cfd.job.flush_file',side_effect=OSError(28,'injected bootstrap flush failure')):
            try:
                job.LogicalWriter(new_root,100000,1000,'run',0,'nonce')
            except OSError as exc:
                caught = exc
        self.assertIsNotNone(caught)
        new_root.replace(self.root/'released-bootstrap')


if __name__ == '__main__':
    unittest.main()
