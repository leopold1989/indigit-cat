"""Native log precharge ACK ordering and failure retention fixtures."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
import uuid

from tools.cfd import contracts, job
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_lease import NativeLease
from tools.cfd.task20_native_protocol import NativeLogLedger, native_log_ack
from tools.cfd.task20_protocol import Deadline, FdChannel, Owner, ReadyGate


class NativeLogLedgerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix='task20-native-ack-')
        self.addCleanup(self.temporary.cleanup)
        self.owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
        self.writer = job.LogicalWriter(Path(self.temporary.name) / 'run', 1000000, 1000,
                                        self.owner.run_id, self.owner.generation, self.owner.nonce)
        self.logs = SharedLogs(self.writer, 200000)
        self.logs.allocate(150000)
        self.deadline = Deadline(time.monotonic() + 10, 0)
        self.ledger = NativeLogLedger(self.owner)

    def event(self, **changes):
        return {'event': 'log_precharge', **self.owner.frame(), 'sequence': 1,
                'stream': 'blockMesh.stdout', 'bytes': 3, 'sha256': contracts.digest(b'abc'),
                **changes}

    def test_precharge_is_monotone_and_cannot_replay_or_overlap(self) -> None:
        event = self.event()
        ack = self.ledger.precharge(event, 'blockMesh', self.logs, self.deadline)
        self.assertEqual(ack, native_log_ack(self.owner, {
            key: event[key] for key in ('sequence', 'stream', 'bytes', 'sha256')}))
        self.assertEqual(SharedLogs(self.writer, 200000).charged['native'], 3)
        with self.assertRaises(contracts.ContractError):
            self.ledger.precharge(event, 'blockMesh', self.logs, self.deadline)
        self.ledger.complete()
        with self.assertRaises(contracts.ContractError):
            self.ledger.precharge(event, 'blockMesh', self.logs, self.deadline)
        self.assertEqual(self.ledger.sequence, 1)
        self.assertEqual(SharedLogs(self.writer, 200000).charged['native'], 3)

    def test_invalid_identity_is_rejected_before_charge(self) -> None:
        for changes in ({'sequence': 2}, {'sequence': True}, {'bytes': 3.0}, {'bytes': 0},
                        {'bytes': 65537}, {'stream': 'checkMesh.stdout'}, {'sha256': 'A' * 64},
                        {'nonce': str(uuid.uuid4())}):
            with self.subTest(changes=changes), self.assertRaises(contracts.ContractError):
                self.ledger.precharge(self.event(**changes), 'blockMesh', self.logs, self.deadline)
        self.assertEqual(SharedLogs(self.writer, 200000).charged['native'], 0)

    def test_failed_or_unacknowledged_transaction_cannot_be_reused(self) -> None:
        self.ledger.precharge(self.event(), 'blockMesh', self.logs, self.deadline)
        self.ledger.invalidate()
        with self.assertRaises(contracts.ContractError):
            self.ledger.precharge(self.event(sequence=2), 'blockMesh', self.logs, self.deadline)
        with self.assertRaises(contracts.ContractError):
            self.ledger.complete()
        self.assertEqual(self.ledger.pending['sequence'], 1)
        self.assertEqual(SharedLogs(self.writer, 200000).charged['native'], 3)

    def test_journal_and_stage_precharges_share_one_sequence_and_grant(self) -> None:
        journal = self.event(stream='native.events.jsonl')
        self.ledger.precharge(journal, '', self.logs, self.deadline)
        self.ledger.complete()
        stage = self.event(sequence=2)
        self.ledger.precharge(stage, 'blockMesh', self.logs, self.deadline)
        self.ledger.complete()
        self.assertEqual(self.ledger.sequence, 2)
        self.assertEqual(self.ledger.chunks['native.events.jsonl'], [(3, contracts.digest(b'abc'))])
        self.assertEqual(self.ledger.chunks['blockMesh.stdout'], [(3, contracts.digest(b'abc'))])
        self.assertEqual(SharedLogs(self.writer, 200000).charged['native'], 6)

    def test_journal_charge_cannot_borrow_manager_or_reopen_native_grant(self) -> None:
        journal = self.event(stream='native.events.jsonl', bytes=50_000)
        self.ledger.precharge(journal, '', self.logs, self.deadline)
        self.ledger.complete()
        with self.assertRaises(contracts.ContractError) as caught:
            self.ledger.precharge(self.event(sequence=2), 'blockMesh', self.logs, self.deadline)
        self.assertEqual(caught.exception.code, 'LogBudgetExceeded')
        recovered = SharedLogs(self.writer, 200000).charged
        self.assertEqual(recovered, {'manager': 0, 'native': 50_000})


@unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0,
                     'requires an ordinary non-root Linux pipe')
class NativeLeaseLogAckTests(unittest.TestCase):
    def lease(self, lease_s: float = 1.0):
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 1, str(uuid.uuid4()))
        deadline = Deadline(time.monotonic() + 8, 0)
        reader, writer = os.pipe()
        self.addCleanup(os.close, reader)
        self.addCleanup(os.close, writer)
        gate = ReadyGate(owner, deadline)
        gate.ready = True
        from types import SimpleNamespace
        session = SimpleNamespace(deadline=deadline, control=FdChannel(reader, 1, deadline), gate=gate)
        lease = NativeLease({'budget': {'cancelGrace_s': 2}}, {'lease_s': lease_s}, session)
        lease.start()
        self.addCleanup(lease.close)
        return lease, owner, writer

    def test_exact_ack_must_precede_each_new_original_write(self) -> None:
        lease, owner, writer = self.lease()
        events = []

        def record(event):
            events.append(event)
            identity = {key: event[key] for key in ('sequence', 'stream', 'bytes', 'sha256')}
            os.write(writer, contracts.encoded(native_log_ack(owner, identity)))

        lease.send_precharge = record
        lease.precharge_log('blockMesh.stdout', b'abc')
        lease.precharge_log('blockMesh.stderr', b'error')
        self.assertEqual([event['sequence'] for event in events], [1, 2])
        self.assertEqual(events[0]['sha256'], contracts.digest(b'abc'))
        self.assertEqual(events[1]['sha256'], contracts.digest(b'error'))
        self.assertEqual(lease.log_sequence, 2)
        self.assertIsNone(lease.log_pending)

    def test_journal_precharge_uses_direct_control_without_recursive_recording(self) -> None:
        lease, owner, writer = self.lease()
        events = []
        lease.record = lambda _: self.fail('log precharge must not recursively write the native journal')

        def send_precharge(event):
            events.append(event)
            identity = {key: event[key] for key in ('sequence', 'stream', 'bytes', 'sha256')}
            os.write(writer, contracts.encoded(native_log_ack(owner, identity)))

        lease.send_precharge = send_precharge
        lease.precharge_log('native.events.jsonl', b'first\n')
        lease.precharge_log('blockMesh.stdout', b'abc')
        self.assertEqual([event['sequence'] for event in events], [1, 2])
        self.assertEqual([event['stream'] for event in events], ['native.events.jsonl', 'blockMesh.stdout'])
        self.assertTrue(lease.log_usable)
        self.assertIsNone(lease.log_pending)

    def test_missing_journal_ack_preserves_empty_original_and_poisoned_lease(self) -> None:
        from tools.cfd import linux_job
        from tools.cfd.task20_native_spool import NativeSpool

        lease, _, _ = self.lease(lease_s=.2)
        events = []
        lease.send_precharge = events.append
        with tempfile.TemporaryDirectory(prefix='task20-journal-no-ack-') as directory:
            path = Path(directory) / 'native.events.jsonl'
            with NativeSpool(path, 64, set(), lambda: None) as spool:
                with self.assertRaises(contracts.ContractError) as caught:
                    linux_job._append_native_journal(
                        spool, b'first\n', lambda: None,
                        lambda raw: lease.precharge_log('native.events.jsonl', raw))
            self.assertEqual(path.read_bytes(), b'')
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual([event['stream'] for event in events], ['native.events.jsonl'])
        self.assertFalse(lease.log_usable)
        self.assertIsNotNone(lease.log_pending)
        self.assertEqual(lease.log_sequence, 0)

    def test_mismatched_ack_or_duplicate_cannot_open_another_precharge(self) -> None:
        for field in ('sequence', 'bytes', 'stream', 'sha256', 'nonce'):
            with self.subTest(field=field):
                lease, owner, writer = self.lease()
                events = []

                def record(event):
                    events.append(event)
                    identity = {key: event[key] for key in ('sequence', 'stream', 'bytes', 'sha256')}
                    ack = native_log_ack(owner, identity)
                    ack[field] = (2 if field in ('sequence', 'bytes') else
                                  'checkMesh.stdout' if field == 'stream' else
                                  '0' * 64 if field == 'sha256' else str(uuid.uuid4()))
                    os.write(writer, contracts.encoded(ack))

                lease.send_precharge = record
                with self.assertRaises(contracts.ContractError) as caught:
                    lease.precharge_log('blockMesh.stdout', b'abc')
                self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
                self.assertFalse(lease.log_usable)
                self.assertIsNotNone(lease.log_pending)
                with self.assertRaises(contracts.ContractError):
                    lease.precharge_log('blockMesh.stdout', b'def')
                self.assertEqual(len(events), 1)
                lease.close()

    def test_replayed_ack_is_rejected_after_first_precharge(self) -> None:
        lease, owner, writer = self.lease()
        frames = []

        def record(event):
            identity = {key: event[key] for key in ('sequence', 'stream', 'bytes', 'sha256')}
            frames.append(native_log_ack(owner, identity))
            os.write(writer, contracts.encoded(frames[-1]))

        lease.send_precharge = record
        lease.precharge_log('blockMesh.stdout', b'abc')
        os.write(writer, contracts.encoded(frames[0]))
        lease.thread.join(timeout=3)
        self.assertFalse(lease.thread.is_alive())
        self.assertIsNotNone(lease.failure)
        with self.assertRaises(contracts.ContractError):
            lease.precharge_log('blockMesh.stdout', b'def')

    def test_cancellation_retains_unconfirmed_precharge(self) -> None:
        lease, owner, writer = self.lease()
        events = []

        def record(event):
            events.append(event)
            os.write(writer, contracts.encoded({'action': 'cancel_deadline', **owner.frame(),
                                                'guestDeadline_s': time.monotonic() + 1}))
            os.write(writer, contracts.encoded({'action': 'cancel', **owner.frame()}))

        lease.send_precharge = record
        with self.assertRaises(contracts.ContractError) as caught:
            lease.precharge_log('blockMesh.stdout', b'abc')
        self.assertEqual(caught.exception.code, 'Cancelled')
        self.assertFalse(lease.log_usable)
        self.assertIsNotNone(lease.log_pending)
        self.assertEqual(len(events), 1)

    def test_lease_renewals_cannot_extend_original_ack_wait(self) -> None:
        lease, owner, writer = self.lease(lease_s=.4)
        ready, stop = threading.Event(), threading.Event()
        lease.send_precharge = lambda _: ready.set()
        renewals = []

        def renew():
            if ready.wait(2):
                while not stop.wait(.08):
                    os.write(writer, contracts.encoded({'action': 'lease', **owner.frame()}))
                    renewals.append(time.monotonic())

        thread = threading.Thread(target=renew)
        thread.start()
        start = time.monotonic()
        try:
            with self.assertRaises(contracts.ContractError) as caught:
                lease.precharge_log('blockMesh.stdout', b'abc')
        finally:
            stop.set()
            thread.join(timeout=3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertGreaterEqual(len(renewals), 2)
        self.assertLess(time.monotonic() - start, 1.2)
        self.assertFalse(lease.log_usable)


if __name__ == '__main__':
    unittest.main()
