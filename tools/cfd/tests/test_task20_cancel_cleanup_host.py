"""Cancellation cleanup accounting without production runtime authority."""
from __future__ import annotations

import base64
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import uuid

from tools.cfd import contracts, job, task20_context, task20_dispatch
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_channel import OwnedExchange
from tools.cfd.task20_helper_protocol import HelperLedger, UNIT_IDENTITY_FIELDS
from tools.cfd.task20_protocol import Deadline, Owner, TighteningDeadline


class HostFixture:
    def __init__(self, case: unittest.TestCase, *, cancel_during_event: bool = False,
                 grace: float = 4) -> None:
        self.case = case
        temporary = tempfile.TemporaryDirectory(prefix='task20-cancel-cleanup-')
        case.addCleanup(temporary.cleanup)
        self.owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
        self.started = time.monotonic()
        self.deadline = Deadline(self.started + 20, 4)
        self.grace = grace
        self.cutoff = None
        self.reader_deadline = TighteningDeadline(self.deadline)
        self.writer = job.LogicalWriter(Path(temporary.name) / 'run', 2_000_000, 10_000,
                                        self.owner.run_id, self.owner.generation, self.owner.nonce)
        self.logs = SharedLogs(self.writer, 200_000)
        self.logs.allocate(150_000)
        self.cancelled = threading.Event()
        self.cancel_during_event = cancel_during_event
        self.cleanup_checks = 0
        self.fail_action = None
        self.attempted: list[dict] = []
        self.sent: list[dict] = []
        self.delivered: list[dict] = []
        self.normal: list[dict] = []
        self.cleanup: list[object] = []
        self.sampled = False
        self.event_paths: list[str] = []
        budget = dict(job.MAXIMA, wall_s=20, solverWall_s=10, log_bytes=200_000,
                      cancelGrace_s=4, cumulativeWall_s=0, cumulativeSolverCalls=0)
        self.context = SimpleNamespace(
            value={'budget': budget}, binding={'lease_s': 1, 'stopSealReserve_s': 4},
            writer=self.writer, logs=self.logs, owner=self.owner, started=self.started,
            deadline=self.deadline, read_deadline=self.reader_deadline, cancel_deadline=None,
            configuration=SimpleNamespace(manager_log_bytes=150_000, clock_error_s=0,
                                          manager_helper=SimpleNamespace(sha256='a' * 64),
                                          file_bytes=65536),
            native_owner=None, native_clock=None, native_actors={}, root_binding_hash=None,
            native_finished=False, manager_started=False, solver_slots=0, solver_launches=0,
            _cancel=self.cancelled, caller=SimpleNamespace(check_job=lambda: None),
            cancel_endpoint=SimpleNamespace(poll=self.poll_cancel),
            check=self.check, check_cancel_cleanup=self.check_cleanup,
            exchange=lambda *_args: self)

    def poll_cancel(self) -> None:
        if not self.cancel_during_event or self.logs.charged['manager'] > 0:
            if not self.cancelled.is_set():
                self.cutoff = Deadline(min(self.deadline.end, time.monotonic() + self.grace), 0)
                self.context.cancel_deadline = self.cutoff
                self.reader_deadline.shorten(self.cutoff)
                self.cancelled.set()

    def check(self) -> None:
        self.deadline.remaining(time.monotonic())
        if self.cancelled.is_set():
            raise contracts.ContractError('Cancelled', '', 'fixture cancellation')

    def check_cleanup(self) -> None:
        self.case.assertTrue(self.cancelled.is_set())
        self.cleanup_checks += 1
        self.reader_deadline.remaining(time.monotonic())

    def send(self, frame: dict, *, pulse=None, stop_deadline=None, deadline=None) -> None:
        if pulse is not None:
            pulse()
        action = frame['action']
        self.attempted.append(dict(frame))
        if action in ('cancel_deadline', 'cancel', 'manager_cleanup_begin_ack',
                      'manager_log_precharge_ack', 'manager_log_commit_ack',
                      'manager_helper_precharge_ack', 'manager_helper_commit_ack'):
            self.case.assertIs(deadline, self.cutoff)
            self.case.assertIs(stop_deadline(), self.cutoff)
        if action.endswith('_ack'):
            index = len(self.event_paths)
            path = f'control/native-event-{index}.json'
            self.case.assertEqual(contracts.strict_json((self.writer.root / path).read_bytes()),
                                  self.delivered[-1])
        if action == self.fail_action:
            raise OSError('fixture control delivery failure')
        self.sent.append(dict(frame))
        if pulse is not None:
            pulse()

    def receive(self, *, pulse=None) -> dict:
        if pulse is not None:
            pulse()
        if not self.sampled:
            self.sampled = True
            return {'event': 'deadline_sample', **self.owner.frame(),
                    'sampleNonce': self.sent[0]['sampleNonce'], 'guestMonotonic_s': time.monotonic(),
                    'bootId': 'fixture-boot', 'timeNamespaceInode': 1234}
        source = self.normal if self.normal else self.cleanup
        if not source:
            raise contracts.ContractError('OwnershipOrRecoveryUnknown', '', 'fixture EOF')
        item = source.pop(0)
        if item == 'begin':
            sent_deadline = next(frame['guestDeadline_s'] for frame in self.sent
                                 if frame['action'] == 'cancel_deadline')
            item = {'event': 'manager_cleanup_begin', **self.owner.frame(), 'guestDeadline_s': sent_deadline}
        elif callable(item):
            item = item(self)
        frame = contracts.strict_json(contracts.encoded(item))
        self.delivered.append(frame)
        if frame.get('event') != 'error':
            self.event_paths.append(f'control/native-event-{len(self.event_paths) + 1}.json')
        return frame

    def precharge(self, sequence: int, stream: str, raw: bytes) -> dict:
        return {'event': 'manager_helper_precharge', **self.owner.frame(), 'sequence': sequence,
                'stream': stream, 'bytes': len(raw), 'sha256': contracts.digest(raw),
                'data': [base64.b64encode(raw).decode('ascii')]}

    def commit(self, frame: dict, *, inode: int, size: int) -> dict:
        return {'event': 'manager_helper_commit', **self.owner.frame(),
                **{key: frame[key] for key in ('sequence', 'stream', 'bytes', 'sha256')},
                'segmentIndex': 0, 'device': 10, 'inode': inode, 'spoolBytes': size}

    def helper_frames(self) -> tuple[list[dict], int]:
        ledger = HelperLedger(self.owner, 'a' * 64, 'fixture-boot', 65536)
        argv = ['/usr/bin/systemctl', 'show', ledger.unit,
                *('--property=' + field for field in UNIT_IDENTITY_FIELDS)]
        birth = {'event': 'created', 'argv': argv, 'pid': 321, 'startTicks': 654,
                 'bootId': 'fixture-boot', 'cgroupPath': ledger.manager_group,
                 'cgroupInode': 987, 'programSha256': 'a' * 64}
        receipt = {'kind': 'linux-wait4-direct-child', 'pid': 321, 'startTicks': 654,
                   'bootId': 'fixture-boot', 'uid': 0, 'parentPid': 123,
                   'cgroupPath': ledger.manager_group, 'cgroupInode': 987,
                   'cgroupScope': 'sampled-at-bind', 'executableSha256': 'a' * 64,
                   'executableScope': 'sampled-at-bind', 'exit': 0, 'user_s': .1,
                   'system_s': .2, 'total_s': .1 + .2,
                   'cpuScope': 'child-and-waited-descendants'}
        exited = {'event': 'exited', 'argv': argv, 'pid': 321, 'startTicks': 654,
                  'bootId': 'fixture-boot', 'exit': 0, 'wait4': receipt}
        birth_raw, output, exit_raw = contracts.encoded(birth), b'stopped\n', contracts.encoded(exited)
        first = self.precharge(1, 'events', birth_raw)
        second = self.precharge(2, 'stdout', output)
        third = self.precharge(3, 'events', exit_raw)
        return [first, self.commit(first, inode=11, size=len(birth_raw)),
                second, self.commit(second, inode=12, size=len(output)),
                third, self.commit(third, inode=11, size=len(birth_raw) + len(exit_raw))], \
            len(birth_raw) + len(output) + len(exit_raw)


class CleanupHostTests(unittest.TestCase):
    def test_cleanup_frames_are_charged_and_persisted_before_each_ack(self) -> None:
        fixture = HostFixture(self)
        helper, raw_count = fixture.helper_frames()
        stderr = {'event': 'manager_log_precharge', **fixture.owner.frame(), 'sequence': 1,
                  'bytes': 5, 'sha256': contracts.digest(b'error')}
        stderr_commit = {'event': 'manager_log_commit', **fixture.owner.frame(), 'sequence': 1,
                         'bytes': 5, 'sha256': contracts.digest(b'error'),
                         'segmentIndex': 0, 'device': 10, 'inode': 13, 'spoolBytes': 5}
        fixture.cleanup = ['begin', stderr, stderr_commit, *helper, {'event': 'error', 'code': 'Cancelled'}]
        with patch.object(task20_dispatch.time, 'monotonic', return_value=time.monotonic()):
            with self.assertRaises(contracts.ContractError) as caught:
                task20_dispatch.run_started(fixture.context)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertIn('cleanup remain unproved', caught.exception.reason)
        self.assertGreater(fixture.cleanup_checks, 4)
        actions = [frame['action'] for frame in fixture.sent]
        self.assertEqual(actions[:4], ['deadline_sample_request', 'deadline_grant', 'cancel_deadline', 'cancel'])
        self.assertEqual(actions[4:], ['manager_log_precharge_ack', 'manager_log_commit_ack',
                                       'manager_helper_precharge_ack',
                                       'manager_helper_commit_ack', 'manager_helper_precharge_ack',
                                       'manager_helper_commit_ack', 'manager_helper_precharge_ack',
                                       'manager_helper_commit_ack'])
        copies = [frame for frame in fixture.delivered if frame.get('event') != 'error']
        expected_charge = raw_count + 5 + sum(len(contracts.encoded(frame)) for frame in copies)
        self.assertEqual(SharedLogs(fixture.writer, 200_000).charged['manager'], expected_charge)
        self.assertEqual(len(fixture.event_paths), 9)

    def test_rejects_missing_stale_or_replayed_cleanup_marker(self) -> None:
        def altered(change):
            def make(fixture):
                guest_end = next(frame['guestDeadline_s'] for frame in fixture.sent
                                 if frame['action'] == 'cancel_deadline')
                return dict({'event': 'manager_cleanup_begin', **fixture.owner.frame(),
                             'guestDeadline_s': guest_end}, **change(guest_end))
            return make

        cases = (
            [{'event': 'ownership_ready'}],
            [altered(lambda _: {'nonce': str(uuid.uuid4())})],
            [altered(lambda end: {'guestDeadline_s': end + 1})],
            [altered(lambda _: {'guestDeadline_s': True})],
            ['begin', 'begin'],
            ['begin', {'event': 'finished'}],
        )
        for frames in cases:
            with self.subTest(frames=frames):
                fixture = HostFixture(self)
                fixture.cleanup = list(frames)
                with self.assertRaises(contracts.ContractError) as caught:
                    task20_dispatch.run_started(fixture.context)
                self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
                self.assertFalse(any(frame['action'].endswith('_ack') for frame in fixture.sent))

    def test_unknown_pre_cancel_frame_is_not_acknowledged_as_cleanup(self) -> None:
        fixture = HostFixture(self)
        helper, _ = fixture.helper_frames()
        fixture.cleanup = [helper[0], 'begin']
        with self.assertRaises(contracts.ContractError) as caught:
            task20_dispatch.run_started(fixture.context)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(fixture.logs.charged['manager'], 0)
        self.assertFalse(any(frame['action'].endswith('_ack') for frame in fixture.sent))

    def test_cancellation_inside_event_preserves_precharge_without_sending_new_frames(self) -> None:
        fixture = HostFixture(self, cancel_during_event=True)
        fixture.normal = [{'event': 'manager_log_precharge', **fixture.owner.frame(), 'sequence': 1,
                           'bytes': 5, 'sha256': contracts.digest(b'error')}]
        with self.assertRaises(contracts.ContractError) as caught:
            task20_dispatch.run_started(fixture.context)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual([frame['action'] for frame in fixture.sent],
                         ['deadline_sample_request', 'deadline_grant'])
        self.assertEqual(SharedLogs(fixture.writer, 200_000).charged['manager'], 5)
        self.assertNotIn('control/native-event-1.json', fixture.writer.paths)

    def test_cancellation_with_uncommitted_spool_precharge_never_starts_cleanup(self) -> None:
        for kind in ('stderr', 'helper'):
            with self.subTest(kind=kind):
                fixture = HostFixture(self)
                if kind == 'stderr':
                    frame = {'event': 'manager_log_precharge', **fixture.owner.frame(), 'sequence': 1,
                             'bytes': 5, 'sha256': contracts.digest(b'error')}
                    ack = 'manager_log_precharge_ack'
                else:
                    frame = fixture.helper_frames()[0][0]
                    ack = 'manager_helper_precharge_ack'
                fixture.normal = [frame]

                def cancel_after_ack():
                    if any(item['action'] == ack for item in fixture.sent) and not fixture.cancelled.is_set():
                        fixture.cutoff = Deadline(time.monotonic() + 2, 0)
                        fixture.context.cancel_deadline = fixture.cutoff
                        fixture.reader_deadline.shorten(fixture.cutoff)
                        fixture.cancelled.set()

                fixture.context.cancel_endpoint.poll = cancel_after_ack
                with self.assertRaises(contracts.ContractError) as caught:
                    task20_dispatch.run_started(fixture.context)
                self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
                self.assertIn('unconfirmed manager spool transaction', caught.exception.reason)
                self.assertIn('control/native-event-1.json', fixture.writer.paths)
                cancellation = [item for item in fixture.sent if item['action'] in ('cancel_deadline', 'cancel')]
                self.assertEqual([item['action'] for item in cancellation],
                                 ['cancel_deadline'] if kind == 'stderr' else [])
                if kind == 'stderr':
                    self.assertLessEqual(cancellation[0]['guestDeadline_s'], fixture.cutoff.end)
                self.assertEqual(sum(item['action'] == 'manager_helper_precharge_ack' for item in fixture.sent),
                                 1 if kind == 'helper' else 0)
                self.assertGreaterEqual(SharedLogs(fixture.writer, 200_000).charged['manager'], frame['bytes'])

    def test_uncommitted_stderr_deadline_delivery_failure_is_not_retried(self) -> None:
        fixture = HostFixture(self)
        frame = {'event': 'manager_log_precharge', **fixture.owner.frame(), 'sequence': 1,
                 'bytes': 5, 'sha256': contracts.digest(b'error')}
        fixture.normal = [frame]
        fixture.fail_action = 'cancel_deadline'

        def cancel_after_ack():
            if any(item['action'] == 'manager_log_precharge_ack' for item in fixture.sent) and not fixture.cancelled.is_set():
                fixture.cutoff = Deadline(time.monotonic() + 2, 0)
                fixture.context.cancel_deadline = fixture.cutoff
                fixture.reader_deadline.shorten(fixture.cutoff)
                fixture.cancelled.set()

        fixture.context.cancel_endpoint.poll = cancel_after_ack
        with self.assertRaises(contracts.ContractError) as caught:
            task20_dispatch.run_started(fixture.context)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertIsInstance(caught.exception.__cause__, OSError)
        self.assertEqual(sum(item['action'] == 'cancel_deadline' for item in fixture.attempted), 1)
        self.assertFalse(any(item['action'] in ('cancel_deadline', 'cancel') for item in fixture.sent))
        self.assertIn('control/native-event-1.json', fixture.writer.paths)
        self.assertGreaterEqual(SharedLogs(fixture.writer, 200_000).charged['manager'], frame['bytes'])

    def test_uncommitted_stderr_does_not_send_notice_with_unresolved_or_active_helper(self) -> None:
        for state in ('pending', 'active'):
            with self.subTest(state=state):
                fixture = HostFixture(self)
                helper, _ = fixture.helper_frames()
                stderr = {'event': 'manager_log_precharge', **fixture.owner.frame(), 'sequence': 1,
                          'bytes': 5, 'sha256': contracts.digest(b'error')}
                fixture.normal = helper[:1 if state == 'pending' else 2] + [stderr]

                def cancel_after_ack():
                    if (any(item['action'] == 'manager_log_precharge_ack' for item in fixture.sent)
                            and not fixture.cancelled.is_set()):
                        fixture.cutoff = Deadline(time.monotonic() + 2, 0)
                        fixture.context.cancel_deadline = fixture.cutoff
                        fixture.reader_deadline.shorten(fixture.cutoff)
                        fixture.cancelled.set()

                fixture.context.cancel_endpoint.poll = cancel_after_ack
                with self.assertRaises(contracts.ContractError) as caught:
                    task20_dispatch.run_started(fixture.context)
                self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
                self.assertFalse(any(item['action'] in ('cancel_deadline', 'cancel') for item in fixture.sent))
                self.assertGreaterEqual(SharedLogs(fixture.writer, 200_000).charged['manager'],
                                        helper[0]['bytes'] + stderr['bytes'])

    def test_suspended_stderr_allows_only_accounted_helper_cleanup(self) -> None:
        fixture = HostFixture(self)
        helper, raw_count = fixture.helper_frames()
        stderr = {'event': 'manager_log_precharge', **fixture.owner.frame(), 'sequence': 1,
                  'bytes': 5, 'sha256': contracts.digest(b'error')}
        identity = {key: stderr[key] for key in ('sequence', 'bytes', 'sha256')}
        fixture.normal = [stderr]

        def cancel_after_ack():
            if (any(item['action'] == 'manager_log_precharge_ack' for item in fixture.sent)
                    and not fixture.cancelled.is_set()):
                fixture.cutoff = Deadline(time.monotonic() + 4, 0)
                fixture.context.cancel_deadline = fixture.cutoff
                fixture.reader_deadline.shorten(fixture.cutoff)
                fixture.cancelled.set()

        def begin(current):
            guest_end = next(frame['guestDeadline_s'] for frame in current.sent
                             if frame['action'] == 'cancel_deadline')
            return {'event': 'manager_cleanup_begin', **current.owner.frame(),
                    'guestDeadline_s': guest_end, 'stderrPrecharge': identity}

        fixture.context.cancel_endpoint.poll = cancel_after_ack
        fixture.cleanup = [begin, *helper, {'event': 'error', 'code': 'Cancelled'}]
        with patch.object(task20_dispatch.time, 'monotonic', return_value=time.monotonic()):
            with self.assertRaises(contracts.ContractError) as caught:
                task20_dispatch.run_started(fixture.context)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertIn('cleanup remain unproved', caught.exception.reason)
        actions = [frame['action'] for frame in fixture.sent]
        self.assertEqual(actions[:4], ['deadline_sample_request', 'deadline_grant',
                                       'manager_log_precharge_ack', 'cancel_deadline'])
        self.assertNotIn('cancel', actions)
        self.assertEqual(actions[4:], ['manager_cleanup_begin_ack',
                                       'manager_helper_precharge_ack', 'manager_helper_commit_ack',
                                       'manager_helper_precharge_ack', 'manager_helper_commit_ack',
                                       'manager_helper_precharge_ack', 'manager_helper_commit_ack'])
        marker, marker_ack = fixture.delivered[1], fixture.sent[4]
        self.assertEqual(marker_ack, {'action': 'manager_cleanup_begin_ack', **fixture.owner.frame(),
                                      'guestDeadline_s': marker['guestDeadline_s'],
                                      'stderrPrecharge': identity})
        events = [frame for frame in fixture.delivered if frame.get('event') != 'error']
        expected = 5 + raw_count + sum(len(contracts.encoded(frame)) for frame in events)
        self.assertEqual(SharedLogs(fixture.writer, 200_000).charged['manager'], expected)
        self.assertFalse(any(frame.get('event') == 'manager_log_commit' for frame in events))

    def test_suspended_stderr_rejects_mismatched_marker_or_new_stderr(self) -> None:
        for mode in ('missing', 'wrong-sequence', 'boolean-sequence', 'wrong-bytes', 'wrong-hash',
                     'extra-field', 'new-stderr', 'stderr-commit'):
            with self.subTest(mode=mode):
                fixture = HostFixture(self)
                helper, _ = fixture.helper_frames()
                stderr = {'event': 'manager_log_precharge', **fixture.owner.frame(), 'sequence': 1,
                          'bytes': 5, 'sha256': contracts.digest(b'error')}
                identity = {key: stderr[key] for key in ('sequence', 'bytes', 'sha256')}
                fixture.normal = [stderr]

                def cancel_after_ack():
                    if (any(item['action'] == 'manager_log_precharge_ack' for item in fixture.sent)
                            and not fixture.cancelled.is_set()):
                        fixture.cutoff = Deadline(time.monotonic() + 4, 0)
                        fixture.context.cancel_deadline = fixture.cutoff
                        fixture.reader_deadline.shorten(fixture.cutoff)
                        fixture.cancelled.set()

                def begin(current):
                    guest_end = next(frame['guestDeadline_s'] for frame in current.sent
                                     if frame['action'] == 'cancel_deadline')
                    marker = {'event': 'manager_cleanup_begin', **current.owner.frame(),
                              'guestDeadline_s': guest_end, 'stderrPrecharge': dict(identity)}
                    if mode == 'missing':
                        del marker['stderrPrecharge']
                    elif mode == 'wrong-sequence':
                        marker['stderrPrecharge']['sequence'] = 2
                    elif mode == 'boolean-sequence':
                        marker['stderrPrecharge']['sequence'] = True
                    elif mode == 'wrong-bytes':
                        marker['stderrPrecharge']['bytes'] = 6
                    elif mode == 'wrong-hash':
                        marker['stderrPrecharge']['sha256'] = 'a' * 64
                    elif mode == 'extra-field':
                        marker['stderrPrecharge']['extra'] = True
                    return marker

                fixture.context.cancel_endpoint.poll = cancel_after_ack
                unexpected = ({'event': 'manager_log_precharge', **fixture.owner.frame(),
                               'sequence': 2, 'bytes': 1, 'sha256': contracts.digest(b'x')}
                              if mode == 'new-stderr' else
                              {'event': 'manager_log_commit', **fixture.owner.frame(), **identity,
                               'segmentIndex': 0, 'device': 10, 'inode': 11, 'spoolBytes': 5})
                fixture.cleanup = ([begin, unexpected, *helper] if mode in ('new-stderr', 'stderr-commit')
                                   else [begin, *helper])
                with self.assertRaises(contracts.ContractError) as caught:
                    task20_dispatch.run_started(fixture.context)
                self.assertIn(caught.exception.code, ('OwnershipOrRecoveryUnknown', 'MissingField', 'UnknownField'))
                self.assertGreaterEqual(len(fixture.delivered), 2)
                self.assertEqual(fixture.delivered[1]['event'], 'manager_cleanup_begin')
                if mode in ('new-stderr', 'stderr-commit'):
                    self.assertIn('control/native-event-2.json', fixture.writer.paths)
                    self.assertEqual(sum(item['action'] == 'manager_cleanup_begin_ack'
                                         for item in fixture.sent), 1)
                    self.assertEqual(fixture.delivered[2], unexpected)
                else:
                    self.assertNotIn('control/native-event-2.json', fixture.writer.paths)
                    self.assertFalse(any(item['action'] == 'manager_cleanup_begin_ack'
                                         for item in fixture.sent))
                self.assertFalse(any(item['action'].startswith('manager_helper_') for item in fixture.sent))
                self.assertFalse(any(item['action'] == 'manager_log_commit_ack' for item in fixture.sent))
                self.assertGreaterEqual(SharedLogs(fixture.writer, 200_000).charged['manager'], 5)

    def test_suspended_stderr_rejects_queued_commit_before_cleanup_marker(self) -> None:
        fixture = HostFixture(self)
        stderr = {'event': 'manager_log_precharge', **fixture.owner.frame(), 'sequence': 1,
                  'bytes': 5, 'sha256': contracts.digest(b'error')}
        commit = {'event': 'manager_log_commit', **fixture.owner.frame(),
                  **{key: stderr[key] for key in ('sequence', 'bytes', 'sha256')},
                  'segmentIndex': 0, 'device': 10, 'inode': 11, 'spoolBytes': 5}
        fixture.normal = [stderr]

        def cancel_after_ack():
            if (any(item['action'] == 'manager_log_precharge_ack' for item in fixture.sent)
                    and not fixture.cancelled.is_set()):
                fixture.cutoff = Deadline(time.monotonic() + 4, 0)
                fixture.context.cancel_deadline = fixture.cutoff
                fixture.reader_deadline.shorten(fixture.cutoff)
                fixture.cancelled.set()

        fixture.context.cancel_endpoint.poll = cancel_after_ack
        fixture.cleanup = [commit, 'begin']
        with self.assertRaises(contracts.ContractError) as caught:
            task20_dispatch.run_started(fixture.context)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(fixture.delivered[1], commit)
        self.assertFalse(any(item['action'] in ('manager_cleanup_begin_ack', 'manager_log_commit_ack')
                             for item in fixture.sent))
        self.assertNotIn('control/native-event-2.json', fixture.writer.paths)
        self.assertGreaterEqual(SharedLogs(fixture.writer, 200_000).charged['manager'], 5)

    def test_suspended_stderr_failed_cleanup_ack_is_not_retried(self) -> None:
        fixture = HostFixture(self)
        stderr = {'event': 'manager_log_precharge', **fixture.owner.frame(), 'sequence': 1,
                  'bytes': 5, 'sha256': contracts.digest(b'error')}
        identity = {key: stderr[key] for key in ('sequence', 'bytes', 'sha256')}
        fixture.normal = [stderr]
        fixture.fail_action = 'manager_cleanup_begin_ack'

        def cancel_after_ack():
            if (any(item['action'] == 'manager_log_precharge_ack' for item in fixture.sent)
                    and not fixture.cancelled.is_set()):
                fixture.cutoff = Deadline(time.monotonic() + 4, 0)
                fixture.context.cancel_deadline = fixture.cutoff
                fixture.reader_deadline.shorten(fixture.cutoff)
                fixture.cancelled.set()

        def begin(current):
            guest_end = next(frame['guestDeadline_s'] for frame in current.sent
                             if frame['action'] == 'cancel_deadline')
            return {'event': 'manager_cleanup_begin', **current.owner.frame(),
                    'guestDeadline_s': guest_end, 'stderrPrecharge': identity}

        fixture.context.cancel_endpoint.poll = cancel_after_ack
        fixture.cleanup = [begin, *fixture.helper_frames()[0]]
        with self.assertRaises(contracts.ContractError) as caught:
            task20_dispatch.run_started(fixture.context)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertIsInstance(caught.exception.__cause__, OSError)
        self.assertEqual(sum(item['action'] == 'manager_cleanup_begin_ack'
                             for item in fixture.attempted), 1)
        self.assertFalse(any(item['action'] == 'manager_cleanup_begin_ack' for item in fixture.sent))
        self.assertIn('control/native-event-2.json', fixture.writer.paths)
        self.assertFalse(any(item['action'].startswith('manager_helper_') for item in fixture.sent))

    def test_partially_committed_stderr_remains_charged_at_cleanup_handoff(self) -> None:
        fixture = HostFixture(self)
        fixture.context.configuration.file_bytes = 3
        stderr = {'event': 'manager_log_precharge', **fixture.owner.frame(), 'sequence': 1,
                  'bytes': 5, 'sha256': contracts.digest(b'error')}
        identity = {key: stderr[key] for key in ('sequence', 'bytes', 'sha256')}
        commit = {'event': 'manager_log_commit', **fixture.owner.frame(), **identity,
                  'segmentIndex': 0, 'device': 10, 'inode': 11, 'spoolBytes': 3}
        fixture.normal = [stderr, commit]

        def cancel_after_partial_commit():
            if (any(item['action'] == 'manager_log_commit_ack' for item in fixture.sent)
                    and not fixture.cancelled.is_set()):
                fixture.cutoff = Deadline(time.monotonic() + 4, 0)
                fixture.context.cancel_deadline = fixture.cutoff
                fixture.reader_deadline.shorten(fixture.cutoff)
                fixture.cancelled.set()

        def begin(current):
            guest_end = next(frame['guestDeadline_s'] for frame in current.sent
                             if frame['action'] == 'cancel_deadline')
            return {'event': 'manager_cleanup_begin', **current.owner.frame(),
                    'guestDeadline_s': guest_end, 'stderrPrecharge': identity}

        fixture.context.cancel_endpoint.poll = cancel_after_partial_commit
        fixture.cleanup = [begin, {'event': 'error', 'code': 'Cancelled'}]
        with self.assertRaises(contracts.ContractError) as caught:
            task20_dispatch.run_started(fixture.context)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertIn('cleanup remain unproved', caught.exception.reason)
        self.assertEqual(sum(item['action'] == 'manager_cleanup_begin_ack' for item in fixture.sent), 1)
        self.assertEqual(sum(item['action'] == 'manager_log_commit_ack' for item in fixture.sent), 1)
        events = [frame for frame in fixture.delivered if frame.get('event') != 'error']
        self.assertEqual(SharedLogs(fixture.writer, 200_000).charged['manager'],
                         5 + sum(len(contracts.encoded(frame)) for frame in events))

    def test_suspended_marker_persisted_after_cutoff_is_not_acknowledged(self) -> None:
        fixture = HostFixture(self)
        stderr = {'event': 'manager_log_precharge', **fixture.owner.frame(), 'sequence': 1,
                  'bytes': 5, 'sha256': contracts.digest(b'error')}
        identity = {key: stderr[key] for key in ('sequence', 'bytes', 'sha256')}
        fixture.normal = [stderr]

        def cancel_after_ack():
            if (any(item['action'] == 'manager_log_precharge_ack' for item in fixture.sent)
                    and not fixture.cancelled.is_set()):
                fixture.cutoff = Deadline(time.monotonic() + 4, 0)
                fixture.context.cancel_deadline = fixture.cutoff
                fixture.reader_deadline.shorten(fixture.cutoff)
                fixture.cancelled.set()

        def begin(current):
            guest_end = next(frame['guestDeadline_s'] for frame in current.sent
                             if frame['action'] == 'cancel_deadline')
            return {'event': 'manager_cleanup_begin', **current.owner.frame(),
                    'guestDeadline_s': guest_end, 'stderrPrecharge': identity}

        fixture.context.cancel_endpoint.poll = cancel_after_ack
        fixture.cleanup = [begin, *fixture.helper_frames()[0]]
        original_write, original_clock, shift = fixture.writer.write, time.monotonic, [0.0]

        def delayed_write(path, raw, **kwargs):
            original_write(path, raw, **kwargs)
            if path == 'control/native-event-2.json':
                shift[0] = 5.0

        with patch.object(fixture.writer, 'write', side_effect=delayed_write), \
                patch.object(task20_dispatch.time, 'monotonic', side_effect=lambda: original_clock() + shift[0]):
            with self.assertRaises(contracts.ContractError) as caught:
                task20_dispatch.run_started(fixture.context)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertIn('control/native-event-2.json', fixture.writer.paths)
        self.assertFalse(any(item['action'] == 'manager_cleanup_begin_ack' for item in fixture.sent))
        self.assertFalse(any(item['action'].startswith('manager_helper_') for item in fixture.sent))
        self.assertGreaterEqual(SharedLogs(fixture.writer, 200_000).charged['manager'], 5)

    def test_one_queued_stderr_precharge_is_charged_before_cleanup_handoff(self) -> None:
        fixture = HostFixture(self)
        helper, raw_count = fixture.helper_frames()
        stderr = {'event': 'manager_log_precharge', **fixture.owner.frame(), 'sequence': 1,
                  'bytes': 5, 'sha256': contracts.digest(b'error')}
        identity = {key: stderr[key] for key in ('sequence', 'bytes', 'sha256')}

        def begin(current):
            guest_end = next(frame['guestDeadline_s'] for frame in current.sent
                             if frame['action'] == 'cancel_deadline')
            return {'event': 'manager_cleanup_begin', **current.owner.frame(),
                    'guestDeadline_s': guest_end, 'stderrPrecharge': identity}

        fixture.cleanup = [stderr, begin, *helper, {'event': 'error', 'code': 'Cancelled'}]
        with patch.object(task20_dispatch.time, 'monotonic', return_value=time.monotonic()):
            with self.assertRaises(contracts.ContractError) as caught:
                task20_dispatch.run_started(fixture.context)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertIn('cleanup remain unproved', caught.exception.reason)
        actions = [frame['action'] for frame in fixture.sent]
        self.assertEqual(actions[:6], ['deadline_sample_request', 'deadline_grant', 'cancel_deadline', 'cancel',
                                       'manager_log_precharge_ack', 'manager_cleanup_begin_ack'])
        self.assertEqual(len([action for action in actions if action.startswith('manager_helper_')]), 6)
        events = [frame for frame in fixture.delivered if frame.get('event') != 'error']
        expected = 5 + raw_count + sum(len(contracts.encoded(frame)) for frame in events)
        self.assertEqual(SharedLogs(fixture.writer, 200_000).charged['manager'], expected)
        self.assertFalse(any(frame.get('event') == 'manager_log_commit' for frame in events))

    def test_queued_stderr_rejects_replay_or_active_helper(self) -> None:
        for mode in ('wrong-sequence', 'wrong-owner', 'second-precharge', 'active-helper'):
            with self.subTest(mode=mode):
                fixture = HostFixture(self)
                stderr = {'event': 'manager_log_precharge', **fixture.owner.frame(), 'sequence': 1,
                          'bytes': 5, 'sha256': contracts.digest(b'error')}
                if mode == 'wrong-sequence':
                    stderr['sequence'] = 2
                elif mode == 'wrong-owner':
                    stderr['nonce'] = str(uuid.uuid4())
                if mode == 'active-helper':
                    helper = fixture.helper_frames()[0]
                    fixture.normal = helper[:2]

                    def cancel_after_birth():
                        if (any(item['action'] == 'manager_helper_commit_ack' for item in fixture.sent)
                                and not fixture.cancelled.is_set()):
                            fixture.cutoff = Deadline(time.monotonic() + 4, 0)
                            fixture.context.cancel_deadline = fixture.cutoff
                            fixture.reader_deadline.shorten(fixture.cutoff)
                            fixture.cancelled.set()

                    fixture.context.cancel_endpoint.poll = cancel_after_birth
                fixture.cleanup = [stderr, stderr] if mode == 'second-precharge' else [stderr]
                with self.assertRaises(contracts.ContractError) as caught:
                    task20_dispatch.run_started(fixture.context)
                self.assertIn(caught.exception.code, ('OwnershipOrRecoveryUnknown', 'MissingField', 'UnknownField'))
                acknowledgements = [item for item in fixture.sent if item['action'] == 'manager_log_precharge_ack']
                self.assertEqual(len(acknowledgements), 1 if mode == 'second-precharge' else 0)
                self.assertFalse(any(item['action'] == 'manager_cleanup_begin_ack' for item in fixture.sent))
                if mode == 'second-precharge':
                    self.assertGreaterEqual(SharedLogs(fixture.writer, 200_000).charged['manager'], 5)

    @unittest.skipUnless(os.name == 'nt', 'Original host transport uses Windows retained handles')
    def test_uncommitted_stderr_notice_reaches_owned_windows_child(self) -> None:
        fixture = HostFixture(self)
        program = r'''
import hashlib, json, sys, time
owner = json.loads(sys.argv[1])
def receive():
    return json.loads(sys.stdin.buffer.readline())
def send(frame):
    sys.stdout.write(json.dumps(frame, separators=(',', ':')) + '\n')
    sys.stdout.flush()
sample = receive()
send({'event':'deadline_sample', **owner, 'sampleNonce':sample['sampleNonce'],
      'guestMonotonic_s':time.monotonic(), 'bootId':'fixture-boot', 'timeNamespaceInode':1234})
if receive()['action'] != 'deadline_grant':
    sys.exit(71)
send({'event':'manager_log_precharge', **owner, 'sequence':1, 'bytes':5,
      'sha256':hashlib.sha256(b'error').hexdigest()})
if receive()['action'] != 'manager_log_precharge_ack':
    sys.exit(72)
notice = receive()
send({'event':'fixture_deadline_received', 'frame':notice})
'''
        child = subprocess.Popen(
            [sys.executable, '-X', 'utf8', '-u', '-c', program,
             contracts.encoded(fixture.owner.frame()).decode('utf-8')],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, close_fds=True)
        channel = None
        try:
            channel = OwnedExchange(child, fixture.deadline, fixture.logs, 'control/notice-child',
                                    read_deadline=fixture.reader_deadline)
            fixture.context.exchange = lambda *_args: channel
            ack_sent = threading.Event()
            original_send = channel.send

            def track_send(frame, **kwargs):
                original_send(frame, **kwargs)
                if frame['action'] == 'manager_log_precharge_ack':
                    ack_sent.set()

            def cancel_after_ack():
                if ack_sent.is_set() and not fixture.cancelled.is_set():
                    fixture.cutoff = Deadline(min(fixture.deadline.end, time.monotonic() + 4), 0)
                    fixture.context.cancel_deadline = fixture.cutoff
                    fixture.reader_deadline.shorten(fixture.cutoff)
                    fixture.cancelled.set()

            fixture.context.cancel_endpoint.poll = cancel_after_ack
            with patch.object(channel, 'send', side_effect=track_send):
                with self.assertRaises(contracts.ContractError) as caught:
                    task20_dispatch.run_started(fixture.context)
            self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
            self.assertIn('unacknowledged pre-cancellation event', caught.exception.reason)
            recorded = (fixture.writer.root / 'control' / 'notice-child' / 'stdout.raw').read_bytes().splitlines()
            notices = [contracts.strict_json(raw) for raw in recorded
                       if contracts.strict_json(raw).get('event') == 'fixture_deadline_received']
            self.assertEqual(len(notices), 1)
            notice = notices[0]
            self.assertEqual(notice['event'], 'fixture_deadline_received')
            self.assertEqual(notice['frame']['action'], 'cancel_deadline')
            fixture.owner.require(notice['frame'])
            self.assertLessEqual(notice['frame']['guestDeadline_s'], fixture.cutoff.end)
            self.assertIn('control/native-event-1.json', fixture.writer.paths)
            self.assertNotIn('control/native-event-2.json', fixture.writer.paths)
            self.assertGreaterEqual(SharedLogs(fixture.writer, 200_000).charged['manager'], 5)
        finally:
            if child.poll() is None:
                child.terminate()
            child.wait(timeout=5)
            if channel is not None:
                channel.close(stop_deadline=fixture.cutoff)

    def test_failed_helper_ack_is_not_retried_or_refunded(self) -> None:
        fixture = HostFixture(self)
        helper, _ = fixture.helper_frames()
        fixture.cleanup = ['begin', *helper]
        fixture.fail_action = 'manager_helper_commit_ack'
        with self.assertRaises(contracts.ContractError) as caught:
            task20_dispatch.run_started(fixture.context)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertIsInstance(caught.exception.__cause__, OSError)
        attempts = [frame for frame in fixture.attempted if frame['action'] == fixture.fail_action]
        self.assertEqual(len(attempts), 1)
        self.assertIn('control/native-event-3.json', fixture.writer.paths)
        self.assertGreater(SharedLogs(fixture.writer, 200_000).charged['manager'], helper[0]['bytes'])

    def test_cleanup_event_crossing_cutoff_cannot_be_acknowledged(self) -> None:
        fixture = HostFixture(self)
        fixture.cleanup = ['begin', {'event': 'manager_log_precharge', **fixture.owner.frame(), 'sequence': 1,
                                     'bytes': 5, 'sha256': contracts.digest(b'error')}]
        original_write = fixture.writer.write
        original_clock, shift = time.monotonic, [0.0]

        def delayed_write(path, raw, **kwargs):
            original_write(path, raw, **kwargs)
            if path == 'control/native-event-2.json':
                shift[0] = 5.0

        with patch.object(fixture.writer, 'write', side_effect=delayed_write), \
                patch.object(task20_dispatch.time, 'monotonic', side_effect=lambda: original_clock() + shift[0]):
            with self.assertRaises(contracts.ContractError) as caught:
                task20_dispatch.run_started(fixture.context)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertIn('control/native-event-2.json', fixture.writer.paths)
        self.assertFalse(any(frame['action'] == 'manager_log_precharge_ack' for frame in fixture.sent))
        self.assertGreaterEqual(SharedLogs(fixture.writer, 200_000).charged['manager'], 5)


class CleanupContextTests(unittest.TestCase):
    def test_cleanup_rechecks_original_claim_caller_job_and_first_deadline(self) -> None:
        with tempfile.TemporaryDirectory(prefix='task20-cleanup-context-') as directory:
            root = Path(directory)
            request = root / 'job.json'
            request.write_bytes(b'original')
            with (root / 'claim').open('w+b') as claim:
                claim.write(b'claim')
                claim.flush()
                context = task20_context.RunContext.__new__(task20_context.RunContext)
                context.pid, context.self_owner, context._closed = os.getpid(), {'fixture': 'owner'}, False
                context.state = task20_context.SealState.UNCHECKED
                context.deadline = Deadline(time.monotonic() + 10, 0)
                context.read_deadline = TighteningDeadline(context.deadline)
                context.value = {'budget': {'cancelGrace_s': 2}}
                context.cancel_endpoint = None
                context._cancel = threading.Event()
                context.cancel_deadline = None
                context.caller = SimpleNamespace(check=Mock(), check_job=Mock())
                context.job_path, context.original_raw, context.roots = request, b'original', []
                context.claim_raw = b'claim'
                context.claim_id = (os.fstat(claim.fileno()).st_dev, os.fstat(claim.fileno()).st_ino)
                context.writer = SimpleNamespace(service_handles={'service-control/active.claim': claim},
                                                 poisoned=False, mutex=threading.Lock())
                with patch.object(job, 'native_owner', return_value=context.self_owner):
                    with self.assertRaises(contracts.ContractError):
                        context.check_cancel_cleanup()
                    first = context.cancel()
                    context.check_cancel_cleanup()
                    context.caller.check.assert_called_once()
                    context.caller.check_job.assert_called_once()
                    self.assertIs(context.cancel(), first)
                    self.assertEqual(context.read_deadline.end, first.end)
                    claim.seek(0)
                    claim.write(b'other')
                    claim.flush()
                    with self.assertRaises(contracts.ContractError) as caught:
                        context.check_cancel_cleanup()
                self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')

    def test_cleanup_writer_lock_cannot_extend_cancel_deadline(self) -> None:
        with tempfile.TemporaryDirectory(prefix='task20-cleanup-lock-') as directory:
            root = Path(directory)
            request = root / 'job.json'
            request.write_bytes(b'original')
            with (root / 'claim').open('w+b') as claim:
                claim.write(b'claim')
                claim.flush()
                context = task20_context.RunContext.__new__(task20_context.RunContext)
                context.pid, context.self_owner, context._closed = os.getpid(), {'fixture': 'owner'}, False
                context.state = task20_context.SealState.UNCHECKED
                context.deadline = Deadline(time.monotonic() + 10, 0)
                context.read_deadline = TighteningDeadline(context.deadline)
                context.value = {'budget': {'cancelGrace_s': .2}}
                context.cancel_endpoint = None
                context._cancel = threading.Event()
                context.cancel_deadline = None
                context.caller = SimpleNamespace(check=lambda: None, check_job=lambda: None)
                context.job_path, context.original_raw, context.roots = request, b'original', []
                context.claim_raw = b'claim'
                context.claim_id = (os.fstat(claim.fileno()).st_dev, os.fstat(claim.fileno()).st_ino)
                context.writer = SimpleNamespace(service_handles={'service-control/active.claim': claim},
                                                 poisoned=False, mutex=threading.Lock())
                errors = []
                context.cancel()

                def check():
                    try:
                        context.check_cancel_cleanup()
                    except contracts.ContractError as exc:
                        errors.append(exc)

                with patch.object(job, 'native_owner', return_value=context.self_owner):
                    with context.writer.mutex:
                        worker = threading.Thread(target=check)
                        worker.start()
                        worker.join(timeout=1)
                    worker.join(timeout=1)
                self.assertFalse(worker.is_alive())
                self.assertEqual([error.code for error in errors], ['BlockBudgetExceeded'])


@unittest.skipUnless(sys.platform == 'win32', 'requires the actual Windows private-process handle')
class CleanupHostPipeTests(unittest.TestCase):
    def test_real_private_pipe_drains_cleanup_commit_before_error(self) -> None:
        fixture = HostFixture(self)
        program = (
            'import hashlib,json,sys,time\n'
            'owner=json.loads(sys.argv[1])\n'
            'def read(): return json.loads(sys.stdin.buffer.readline())\n'
            'def send(v): print(json.dumps(v,separators=(",",":")),flush=True)\n'
            'sample=read()\n'
            'send(dict(event="deadline_sample",sampleNonce=sample["sampleNonce"],'
            'guestMonotonic_s=time.monotonic(),bootId="fixture-boot",timeNamespaceInode=1234,**owner))\n'
            'assert read()["action"]=="deadline_grant"\n'
            'cutoff=read(); assert cutoff["action"]=="cancel_deadline"\n'
            'assert read()["action"]=="cancel"\n'
            'send(dict(event="manager_cleanup_begin",guestDeadline_s=cutoff["guestDeadline_s"],**owner))\n'
            'raw=b"error"; h=hashlib.sha256(raw).hexdigest()\n'
            'send(dict(event="manager_log_precharge",sequence=1,bytes=len(raw),sha256=h,**owner))\n'
            'ack=read(); assert ack==dict(action="manager_log_precharge_ack",sequence=1,bytes=5,sha256=h,**owner)\n'
            'part=dict(segmentIndex=0,device=10,inode=13,spoolBytes=5)\n'
            'send(dict(event="manager_log_commit",sequence=1,bytes=5,sha256=h,**part,**owner))\n'
            'ack=read(); assert ack==dict(action="manager_log_commit_ack",sequence=1,bytes=5,sha256=h,**part,**owner)\n'
            'send(dict(event="error",code="Cancelled"))\n'
        )
        child = subprocess.Popen([sys.executable, '-I', '-S', '-B', '-u', '-c', program,
                                  contracts.encoded(fixture.owner.frame()).decode('utf-8')],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        channel = None
        try:
            channel = OwnedExchange(child, fixture.deadline, fixture.logs, 'control/private',
                                    read_deadline=fixture.reader_deadline)
            fixture.context.exchange = lambda *_args: channel
            with self.assertRaises(contracts.ContractError) as caught:
                task20_dispatch.run_started(fixture.context)
            self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
            self.assertIn('control/native-event-1.json', fixture.writer.paths)
            self.assertIn('control/native-event-2.json', fixture.writer.paths)
            self.assertIn('control/native-event-3.json', fixture.writer.paths)
            frames = (fixture.writer.root / 'control' / 'private' / 'stdin.raw').read_bytes().splitlines()
            self.assertEqual([contracts.strict_json(frame)['action'] for frame in frames],
                             ['deadline_sample_request', 'deadline_grant', 'cancel_deadline', 'cancel',
                              'manager_log_precharge_ack', 'manager_log_commit_ack'])
        finally:
            if channel is not None:
                channel.close(stop_deadline=fixture.cutoff)
            if child.poll() is None:
                child.terminate()
            child.wait(timeout=5)
            for stream in (child.stdin, child.stdout, child.stderr):
                if stream is not None and not stream.closed:
                    stream.close()


if __name__ == '__main__':
    unittest.main()
