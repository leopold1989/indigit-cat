"""Claim retention cannot reopen or outlive the original action deadline."""
from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job, task20_writer
from tools.cfd.task20_protocol import Deadline


class _CloseDelay:
    def __init__(self, stream, now, active):
        self.stream, self.now, self.active = stream, now, active

    def __getattr__(self, name):
        return getattr(self.stream, name)

    def close(self):
        self.stream.close()
        if self.active[0]:
            self.now[0] = 10.0


class ClaimReleaseDeadlineTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='task20-claim-release-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.run_id, self.nonce = str(uuid.uuid4()), str(uuid.uuid4())
        self.owner = {'nonce': self.nonce}
        self.now, self.active = [5.0], [False]
        self.deadline = Deadline(10.0, 0)
        self.writer = None

    def attach(self, stream):
        self.writer = job.LogicalWriter(self.root / 'run', 500_000, 10_000, self.run_id, 0,
                                        self.nonce, service_handles={'service-control/active.claim': stream},
                                        deadline=self.deadline)
        return self.writer

    def claim(self):
        return job.claim(self.root, self.owner, writer_factory=self.attach, retain_charged=True,
                         release_check=lambda: self.deadline.remaining(job.time.monotonic()),
                         deadline=self.deadline)

    def assert_expired(self, operation):
        with self.assertRaises(contracts.ContractError) as caught:
            operation()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')

    def test_release_intent_flush_crossing_cutoff_does_not_create_target(self):
        flush = job.flush_file

        def late_flush(stream, **kwargs):
            flush(stream, **kwargs)
            if self.active[0]:
                self.now[0] = 10.0
                self.active[0] = False

        def operation():
            with self.claim():
                self.active[0] = True

        with patch.object(job.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(job, 'flush_file', side_effect=late_flush):
            self.assert_expired(operation)
        self.assertEqual((self.root / 'active.claim').read_bytes(), contracts.encoded(self.owner))
        self.assertFalse((self.root / 'run' / 'control' / 'claim-release-intent.json').exists())
        self.assertFalse((self.root / 'run' / 'service-control').exists())
        self.assertTrue(self.writer.poisoned)
        self.assertGreater(self.writer.pending, 0)

    def test_claim_close_crossing_cutoff_does_not_move_original(self):
        exclusive = task20_writer.exclusive_claim

        def delayed_claim(path):
            return _CloseDelay(exclusive(path), self.now, self.active)

        def operation():
            with self.claim():
                self.active[0] = True

        with patch.object(job.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(task20_writer, 'exclusive_claim', side_effect=delayed_claim):
            self.assert_expired(operation)
        self.assertEqual((self.root / 'active.claim').read_bytes(), contracts.encoded(self.owner))
        self.assertFalse((self.root / 'run' / 'service-control' / 'active.claim').exists())
        self.assertIn('control/claim-release-intent.json', self.writer.paths)
        self.assertNotIn('control/claim-release.json', self.writer.paths)

    def test_moved_claim_readback_crossing_cutoff_preserves_unknown_outcome(self):
        target = self.root / 'run' / 'service-control' / 'active.claim'
        lstat = Path.lstat

        def late_lstat(path):
            info = lstat(path)
            if path == target:
                self.now[0] = 10.0
            return info

        def operation():
            with self.claim():
                pass

        with patch.object(job.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(Path, 'lstat', late_lstat):
            with self.assertRaises(contracts.ContractError) as caught:
                operation()
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(caught.exception.__cause__.code, 'BlockBudgetExceeded')
        self.assertFalse((self.root / 'active.claim').exists())
        self.assertEqual(target.read_bytes(), contracts.encoded(self.owner))
        self.assertIn('control/claim-release-intent.json', self.writer.paths)
        self.assertNotIn('control/claim-release.json', self.writer.paths)

    def test_final_receipt_crossing_cutoff_is_not_reported_successful(self):
        write = job.LogicalWriter.write

        def late_receipt(writer, relative, raw, **kwargs):
            write(writer, relative, raw, **kwargs)
            if relative == 'control/claim-release.json':
                self.now[0] = 10.0

        def operation():
            with self.claim():
                pass

        with patch.object(job.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(job.LogicalWriter, 'write', new=late_receipt):
            with self.assertRaises(contracts.ContractError) as caught:
                operation()
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(caught.exception.__cause__.code, 'BlockBudgetExceeded')
        self.assertFalse((self.root / 'active.claim').exists())
        self.assertEqual((self.root / 'run' / 'service-control' / 'active.claim').read_bytes(),
                         contracts.encoded(self.owner))
        self.assertIn('control/claim-release.json', self.writer.paths)

    def test_timely_claim_release_preserves_original_inode_and_receipt(self):
        with patch.object(job.time, 'monotonic', side_effect=lambda: self.now[0]):
            with self.claim():
                info = (self.root / 'active.claim').stat()
        target = self.root / 'run' / 'service-control' / 'active.claim'
        moved = target.stat()
        self.assertEqual((moved.st_dev, moved.st_ino), (info.st_dev, info.st_ino))
        self.assertEqual(target.read_bytes(), contracts.encoded(self.owner))
        self.assertNotIn('service-control/active.claim', self.writer.service_handles)
        self.assertIn('control/claim-release-intent.json', self.writer.paths)
        self.assertIn('control/claim-release.json', self.writer.paths)
        self.assertFalse(self.writer.poisoned)


if __name__ == '__main__':
    unittest.main()
