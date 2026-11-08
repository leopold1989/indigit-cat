"""Host stderr precharge checks with a real journal and a fixture channel."""
from __future__ import annotations

from contextlib import nullcontext
import json
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job, task20_dispatch
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_helper_protocol import StderrLedger
from tools.cfd.task20_protocol import Deadline, Owner


class _FixtureComplete(Exception):
    pass


class StderrAckHostTests(unittest.TestCase):
    def exercise(self, mode: str) -> None:
        with tempfile.TemporaryDirectory(prefix='task20-stderr-host-') as directory:
            owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
            writer = job.LogicalWriter(Path(directory) / 'run', 1000000, 1000,
                                       owner.run_id, owner.generation, owner.nonce)
            logs = SharedLogs(writer, 200000)
            logs.allocate(4 if mode == 'over-budget' else 150000)
            started = time.monotonic()
            deadline = Deadline(started + 30, 5)
            budget = dict(job.MAXIMA, wall_s=30, solverWall_s=10, log_bytes=200000,
                          cumulativeWall_s=0, cumulativeSolverCalls=0)
            first = {'event': 'manager_log_precharge', **owner.frame(), 'sequence': 1,
                     'bytes': 5, 'sha256': contracts.digest(b'first')}
            second = {'event': 'manager_log_precharge', **owner.frame(), 'sequence': 2,
                      'bytes': 6, 'sha256': contracts.digest(b'second')}
            first_commit = {'event': 'manager_log_commit', **owner.frame(), 'sequence': 1,
                            'bytes': 5, 'sha256': contracts.digest(b'first'),
                            'segmentIndex': 0, 'device': 10, 'inode': 11, 'spoolBytes': 5}
            second_commit = {'event': 'manager_log_commit', **owner.frame(), 'sequence': 2,
                             'bytes': 6, 'sha256': contracts.digest(b'second'),
                             'segmentIndex': 0, 'device': 10, 'inode': 11, 'spoolBytes': 11}
            if mode == 'wrong-owner':
                first['nonce'] = str(uuid.uuid4())
            elif mode == 'missing-sequence':
                del first['sequence']
            elif mode == 'sequence-alias':
                first['sequence'] = 1.0
            elif mode == 'sequence-gap':
                first['sequence'] = 2
            elif mode == 'zero-bytes':
                first['bytes'] = 0
            elif mode == 'bytes-alias':
                first['bytes'] = 5.0
            elif mode == 'chunk-too-large':
                first['bytes'] = 32769
            elif mode == 'invalid-hash':
                first['sha256'] = 'BAD'
            elif mode == 'uppercase-hash':
                first['sha256'] = 'A' * 64
            elif mode == 'missing-hash':
                del first['sha256']
            elif mode == 'unexpected-field':
                first['unexpected'] = True
            elif mode == 'replay':
                second = dict(first)
            elif mode == 'commit-gap':
                first_commit['segmentIndex'] = 1
            elif mode == 'commit-wrong-size':
                first_commit['spoolBytes'] = 4
            elif mode == 'commit-wrong-hash':
                first_commit['sha256'] = 'b' * 64

            class FixtureChannel:
                def __init__(self) -> None:
                    self.sent = []
                    self.index = 0
                    self.current = None

                def send(self, frame, *, pulse=None, **_kwargs) -> None:
                    if pulse is not None:
                        pulse()
                    if frame['action'] in ('manager_log_precharge_ack', 'manager_log_commit_ack'):
                        rows = [json.loads(line) for line in (writer.root / logs.path).read_bytes().splitlines()]
                        self_outer.assertTrue(any(row['event'] == 'charge' and row['stream'] == 'manager'
                                                  and row['bytes'] == self.current['bytes'] for row in rows))
                        event_file = writer.root / 'control' / f'native-event-{self.index - 1}.json'
                        self_outer.assertEqual(contracts.strict_json(event_file.read_bytes()), self.current)
                    self.sent.append(frame)

                def receive(self, *, pulse=None):
                    if pulse is not None:
                        pulse()
                    self.index += 1
                    if self.index == 1:
                        return {'event': 'deadline_sample', **owner.frame(),
                                'sampleNonce': self.sent[0]['sampleNonce'], 'guestMonotonic_s': time.monotonic(),
                                'bootId': 'fixture-boot', 'timeNamespaceInode': 1234}
                    events = [first, first_commit, second, second_commit]
                    if mode == 'missing-commit':
                        events = [first, second]
                    elif mode == 'commit-replay':
                        events = [first, first_commit, first_commit]
                    if 2 <= self.index <= len(events) + 1:
                        self.current = events[self.index - 2]
                        return self.current
                    raise _FixtureComplete()

            self_outer = self
            channel = FixtureChannel()
            context = SimpleNamespace(
                value={'budget': budget}, binding={'lease_s': 1, 'stopSealReserve_s': 5},
                writer=writer, logs=logs, owner=owner, started=started, deadline=deadline, read_deadline=deadline,
                configuration=SimpleNamespace(manager_log_bytes=4 if mode == 'over-budget' else 150000,
                                              clock_error_s=0, file_bytes=65536),
                native_owner=None, native_clock=None, native_actors={}, root_binding_hash=None,
                native_finished=False, manager_started=False, solver_slots=0, solver_launches=0,
                cancel_endpoint=SimpleNamespace(poll=lambda: None), _cancel=threading.Event(),
                caller=SimpleNamespace(check_job=lambda: None), exchange=lambda *_args: channel)

            def check() -> None:
                cancelled_event = ('control/native-event-1.json' if mode == 'cancel-before-ack'
                                   else 'control/native-event-2.json')
                if mode in ('cancel-before-ack', 'cancel-before-commit-ack') and cancelled_event in writer.paths:
                    raise contracts.ContractError('Cancelled', '', 'fixture cancellation before stderr ack')

            context.check = check
            actual_write = writer.write

            def failing_write(relative, raw, **kwargs):
                fail_path = ('control/native-event-1.json' if mode == 'event-write-failure'
                             else 'control/native-event-2.json')
                if relative == fail_path:
                    raise OSError('fixture stderr event persistence failed')
                return actual_write(relative, raw, **kwargs)

            write_failure = (patch.object(writer, 'write', side_effect=failing_write)
                             if mode in ('event-write-failure', 'commit-event-write-failure') else nullcontext())
            with write_failure:
                if mode == 'success':
                    with self.assertRaises(_FixtureComplete):
                        task20_dispatch.run_started(context)
                elif mode in ('event-write-failure', 'commit-event-write-failure'):
                    with self.assertRaisesRegex(OSError, 'fixture stderr event persistence failed'):
                        task20_dispatch.run_started(context)
                else:
                    with self.assertRaises(contracts.ContractError) as caught:
                        task20_dispatch.run_started(context)
                    self.assertEqual(caught.exception.code,
                                     'Cancelled' if mode in ('cancel-before-ack', 'cancel-before-commit-ack')
                                     else 'LogBudgetExceeded' if mode == 'over-budget'
                                     else 'MissingField' if mode in ('missing-sequence', 'missing-hash')
                                     else 'UnknownField' if mode == 'unexpected-field'
                                     else 'OwnershipOrRecoveryUnknown')

            acks = [frame for frame in channel.sent if frame['action'] == 'manager_log_precharge_ack']
            if mode in ('success', 'replay', 'missing-commit', 'commit-replay', 'commit-gap',
                        'commit-wrong-size', 'commit-wrong-hash', 'commit-event-write-failure',
                        'cancel-before-commit-ack'):
                expected = [{'action': 'manager_log_precharge_ack', **owner.frame(),
                             'sequence': 1, 'bytes': 5, 'sha256': contracts.digest(b'first')}]
                if mode == 'success':
                    expected.append({'action': 'manager_log_precharge_ack', **owner.frame(),
                                     'sequence': 2, 'bytes': 6, 'sha256': contracts.digest(b'second')})
                self.assertEqual(acks, expected)
            else:
                self.assertEqual(acks, [])
            commits = [frame for frame in channel.sent if frame['action'] == 'manager_log_commit_ack']
            expected_commit = {'action': 'manager_log_commit_ack', **owner.frame(),
                               **{key: first_commit[key] for key in
                                  ('sequence', 'bytes', 'sha256', 'segmentIndex', 'device', 'inode', 'spoolBytes')}}
            if mode == 'success':
                expected_second = {'action': 'manager_log_commit_ack', **owner.frame(),
                                   **{key: second_commit[key] for key in
                                      ('sequence', 'bytes', 'sha256', 'segmentIndex', 'device', 'inode', 'spoolBytes')}}
                self.assertEqual(commits, [expected_commit, expected_second])
            elif mode in ('replay', 'commit-replay'):
                self.assertEqual(commits, [expected_commit])
            else:
                self.assertEqual(commits, [])
            if mode in ('event-write-failure', 'cancel-before-ack', 'replay',
                        'commit-event-write-failure', 'cancel-before-commit-ack'):
                rows = [json.loads(line) for line in (writer.root / logs.path).read_bytes().splitlines()]
                charges = [row['bytes'] for row in rows if row['event'] == 'charge' and row['stream'] == 'manager']
                expected_charges = [5, len(contracts.encoded(first))]
                if mode in ('replay', 'commit-event-write-failure', 'cancel-before-commit-ack'):
                    expected_charges.append(len(contracts.encoded(first_commit)))
                self.assertEqual(charges, expected_charges)

    def test_ack_follows_durable_charge_and_event_for_each_chunk(self) -> None:
        self.exercise('success')

    def test_rejects_stale_replayed_or_malformed_precharges(self) -> None:
        for mode in ('wrong-owner', 'missing-sequence', 'sequence-alias', 'sequence-gap',
                     'zero-bytes', 'bytes-alias', 'chunk-too-large', 'invalid-hash',
                     'uppercase-hash', 'missing-hash', 'unexpected-field', 'replay', 'over-budget'):
            with self.subTest(mode=mode):
                self.exercise(mode)

    def test_no_ack_after_event_write_failure_or_cancellation(self) -> None:
        for mode in ('event-write-failure', 'cancel-before-ack',
                     'commit-event-write-failure', 'cancel-before-commit-ack'):
            with self.subTest(mode=mode):
                self.exercise(mode)

    def test_uncommitted_replayed_or_mismatched_segments_never_advance(self) -> None:
        for mode in ('missing-commit', 'commit-replay', 'commit-gap',
                     'commit-wrong-size', 'commit-wrong-hash'):
            with self.subTest(mode=mode):
                self.exercise(mode)


class StderrLedgerTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix='task20-stderr-ledger-')
        self.addCleanup(temporary.cleanup)
        self.owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
        self.writer = job.LogicalWriter(Path(temporary.name) / 'run', 1000000, 1000,
                                        self.owner.run_id, self.owner.generation, self.owner.nonce)
        self.logs = SharedLogs(self.writer, 200000)
        self.logs.allocate(150000)
        self.deadline = Deadline(time.monotonic() + 30, 0)
        self.ledger = StderrLedger(self.owner, 4)

    def precharge(self, raw: bytes, sequence: int = 1) -> dict:
        return {'event': 'manager_log_precharge', **self.owner.frame(), 'sequence': sequence,
                'bytes': len(raw), 'sha256': contracts.digest(raw)}

    def commit(self, precharge: dict, **part) -> dict:
        return {'event': 'manager_log_commit', **self.owner.frame(),
                **{key: precharge[key] for key in ('sequence', 'bytes', 'sha256')}, **part}

    def test_segment_commits_require_original_order_and_nonreused_inode(self) -> None:
        precharge = self.precharge(b'123456789')
        self.ledger.precharge(precharge, self.logs, self.deadline)
        first = self.commit(precharge, segmentIndex=0, device=10, inode=11, spoolBytes=4)
        self.assertEqual(self.ledger.commit(first, self.deadline)['action'], 'manager_log_commit_ack')
        self.assertEqual(self.ledger.sequence, 0)
        for changes in ({'segmentIndex': 0, 'inode': 11, 'spoolBytes': 4},
                        {'segmentIndex': 2, 'inode': 12, 'spoolBytes': 4},
                        {'segmentIndex': 1, 'inode': 11, 'spoolBytes': 4},
                        {'segmentIndex': 1, 'inode': 12, 'spoolBytes': 3},
                        {'segmentIndex': 1, 'inode': True, 'spoolBytes': 4}):
            part = {'segmentIndex': 1, 'device': 10, 'inode': 12, 'spoolBytes': 4}
            part.update(changes)
            with self.subTest(part=part), self.assertRaises(contracts.ContractError):
                self.ledger.commit(self.commit(precharge, **part), self.deadline)
        second = self.commit(precharge, segmentIndex=1, device=10, inode=12, spoolBytes=4)
        third = self.commit(precharge, segmentIndex=2, device=10, inode=13, spoolBytes=1)
        self.ledger.commit(second, self.deadline)
        self.assertIsNotNone(self.ledger.pending)
        self.ledger.commit(third, self.deadline)
        self.ledger.require_complete()
        self.assertEqual(self.ledger.sequence, 1)
        self.assertEqual(self.logs.charged['manager'], 9)

        following = self.precharge(b'abc', sequence=2)
        self.ledger.precharge(following, self.logs, self.deadline)
        self.ledger.commit(self.commit(following, segmentIndex=2, device=10, inode=13, spoolBytes=4),
                           self.deadline)
        self.ledger.require_complete()
        self.assertEqual(self.logs.charged['manager'], 12)

    def test_commit_identity_replay_and_uncommitted_precharge_fail_closed(self) -> None:
        first = self.precharge(b'abc')
        with self.assertRaises(contracts.ContractError):
            self.ledger.commit(self.commit(first, segmentIndex=0, device=10, inode=11, spoolBytes=3),
                               self.deadline)
        self.ledger.precharge(first, self.logs, self.deadline)
        for changes in ({'sequence': True}, {'bytes': 3.0}, {'sha256': 'b' * 64},
                        {'nonce': str(uuid.uuid4())}):
            commit = self.commit(first, segmentIndex=0, device=10, inode=11, spoolBytes=3)
            commit.update(changes)
            with self.subTest(changes=changes), self.assertRaises(contracts.ContractError):
                self.ledger.commit(commit, self.deadline)
        with self.assertRaises(contracts.ContractError):
            self.ledger.require_complete()
        with self.assertRaises(contracts.ContractError):
            self.ledger.precharge(self.precharge(b'next', sequence=2), self.logs, self.deadline)
        commit = self.commit(first, segmentIndex=0, device=10, inode=11, spoolBytes=3)
        self.ledger.commit(commit, self.deadline)
        with self.assertRaises(contracts.ContractError):
            self.ledger.commit(commit, self.deadline)
        with self.assertRaises(contracts.ContractError):
            self.ledger.precharge(first, self.logs, self.deadline)
        self.assertEqual(self.logs.charged['manager'], 3)


if __name__ == '__main__':
    unittest.main()
