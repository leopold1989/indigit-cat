"""Cancellation timing at the maintenance session's private command boundary."""
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job, task20_maintenance as maintenance
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_maintenance import MaintenanceSession, Phase
from tools.cfd.task20_protocol import Deadline, FdChannel, Owner


class FinishedReply(Exception):
    pass


class MaintenanceCancellationTests(unittest.TestCase):
    def setUp(self):
        self.now = 10.0
        self.session = MaintenanceSession.__new__(MaintenanceSession)
        self.session.deadline = Deadline(100.0, 0)
        self.session.cancel_deadline = None
        self.session.bounds = {'budget': {'cancelGrace_s': 5.0, 'log_bytes': 8192}}
        self.session.operations = 0
        self.session.owner = Owner('job', 'run', 1, 'nonce')
        self.session.request_hash = 'a' * 64
        self.session.phase = Phase.INITIALIZED
        self.session.writer = SimpleNamespace(last_hash='b' * 64, seq=1)

    def report(self, event, result):
        return {'event': event, **self.session.owner.frame(), 'phase': self.session.phase.value,
                'deadline_s': self.session.deadline.end, 'runtimeReady': False, 'solverLaunches': 0,
                'result': result}

    def advance_check(self, seconds, cutoffs):
        cutoffs.append(self.session.cutoff.end)
        self.now += seconds
        self.session.cutoff.remaining(self.now)

    def test_verification_time_is_inside_first_cancel_grace(self):
        cutoffs = []
        with patch.object(maintenance.time, 'monotonic', side_effect=lambda: self.now), \
                patch.object(self.session, 'check', side_effect=lambda: self.advance_check(2, cutoffs)), \
                patch.object(self.session, '_record', side_effect=self.report):
            first = self.session.dispatch('cancel')['result']['cancelDeadline_s']
            second = self.session.dispatch('cancel')['result']['cancelDeadline_s']
        self.assertEqual((first, second), (15.0, 15.0))
        self.assertEqual(cutoffs, [15.0, 15.0])

    def test_cancel_never_extends_an_earlier_original_end(self):
        self.session.deadline = Deadline(12.0, 0)
        cutoffs = []
        with patch.object(maintenance.time, 'monotonic', side_effect=lambda: self.now), \
                patch.object(self.session, 'check', side_effect=lambda: self.advance_check(1, cutoffs)), \
                patch.object(self.session, '_record', side_effect=self.report):
            result = self.session.dispatch('cancel')
        self.assertEqual(result['result']['cancelDeadline_s'], 12.0)
        self.assertEqual(cutoffs, [12.0])

    def test_slow_verification_cannot_start_a_new_grace_or_acknowledge(self):
        cutoffs = []
        with patch.object(maintenance.time, 'monotonic', side_effect=lambda: self.now), \
                patch.object(self.session, 'check', side_effect=lambda: self.advance_check(6, cutoffs)), \
                patch.object(self.session, '_record', side_effect=self.report) as record:
            with self.assertRaises(contracts.ContractError) as caught:
                self.session.dispatch('cancel')
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(self.session.cancel_deadline.end, 15.0)
        record.assert_not_called()

    def test_cancel_record_finishing_after_cutoff_is_not_acknowledged(self):
        def late_record(event, result):
            self.now += 6
            return self.report(event, result)

        with patch.object(maintenance.time, 'monotonic', side_effect=lambda: self.now), \
                patch.object(self.session, 'check', side_effect=lambda: self.session.cutoff.remaining(self.now)), \
                patch.object(self.session, '_record', side_effect=late_record) as record:
            with self.assertRaises(contracts.ContractError) as caught:
                self.session.dispatch('cancel')
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(self.session.cancel_deadline.end, 15.0)
        record.assert_called_once()

    def serve_cancel(self, log_delay, frame=None):
        frame = frame or {'action': 'cancel', **self.session.owner.frame(),
                          'requestSha256': self.session.request_hash}
        received, replies, cutoffs = [], [], []

        class Logs:
            def append(inner, _category, path, raw, *, deadline=None):
                if path == 'control/maintenance.input':
                    received.append(raw)
                    self.now += log_delay

        def send(reply):
            replies.append(reply)
            if reply['event'] == 'cancel':
                raise FinishedReply()

        channel = SimpleNamespace(deadline=self.session.deadline, receive=lambda: frame, send=send)
        original_dispatch = self.session.dispatch

        def dispatch(action):
            if action == 'initialize':
                return self.report('initialize', {})
            return original_dispatch(action)

        return channel, received, replies, cutoffs, Logs(), dispatch

    def test_private_input_logging_uses_receive_time_not_later_dispatch(self):
        channel, received, replies, cutoffs, logs, dispatch = self.serve_cancel(2)
        with patch.object(maintenance.time, 'monotonic', side_effect=lambda: self.now), \
                patch.object(maintenance, 'SharedLogs', return_value=logs), \
                patch.object(self.session, 'dispatch', side_effect=dispatch), \
                patch.object(self.session, 'check', side_effect=lambda: self.advance_check(0, cutoffs)), \
                patch.object(self.session, '_record', side_effect=self.report):
            with self.assertRaises(FinishedReply):
                self.session.serve(channel, 'initialize')
        self.assertEqual(len(received), 1)
        self.assertEqual(replies[-1]['event'], 'cancel')
        self.assertEqual(self.session.cancel_deadline.end, 15.0)
        self.assertEqual(cutoffs, [15.0])

    def test_owner_validation_time_is_inside_received_cancel_grace(self):
        channel, received, replies, cutoffs, logs, dispatch = self.serve_cancel(0)
        original_require = Owner.require

        def delayed_require(owner, frame):
            self.now += 2
            return original_require(owner, frame)

        with patch.object(maintenance.time, 'monotonic', side_effect=lambda: self.now), \
                patch.object(maintenance, 'SharedLogs', return_value=logs), \
                patch.object(Owner, 'require', delayed_require), \
                patch.object(self.session, 'dispatch', side_effect=dispatch), \
                patch.object(self.session, 'check', side_effect=lambda: self.advance_check(0, cutoffs)), \
                patch.object(self.session, '_record', side_effect=self.report):
            with self.assertRaises(FinishedReply):
                self.session.serve(channel, 'initialize')
        self.assertEqual(self.session.cancel_deadline.end, 15.0)
        self.assertEqual(cutoffs, [15.0])
        self.assertEqual([reply['event'] for reply in replies], ['initialize', 'cancel'])
        self.assertEqual(len(received), 1)

    def test_expired_owner_validation_does_not_log_or_acknowledge_cancel(self):
        channel, received, replies, cutoffs, logs, dispatch = self.serve_cancel(0)
        original_require = Owner.require

        def delayed_require(owner, frame):
            self.now += 6
            return original_require(owner, frame)

        with patch.object(maintenance.time, 'monotonic', side_effect=lambda: self.now), \
                patch.object(maintenance, 'SharedLogs', return_value=logs), \
                patch.object(Owner, 'require', delayed_require), \
                patch.object(self.session, 'dispatch', side_effect=dispatch) as dispatched, \
                patch.object(self.session, 'check', side_effect=lambda: self.advance_check(0, cutoffs)), \
                patch.object(self.session, '_record', side_effect=self.report):
            with self.assertRaises(contracts.ContractError) as caught:
                self.session.serve(channel, 'initialize')
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(self.session.cancel_deadline.end, 15.0)
        self.assertEqual([call.args[0] for call in dispatched.call_args_list], ['initialize'])
        self.assertEqual([reply['event'] for reply in replies], ['initialize'])
        self.assertEqual(received, [])

    def test_expired_input_logging_does_not_dispatch_or_acknowledge_cancel(self):
        channel, received, replies, cutoffs, logs, dispatch = self.serve_cancel(6)
        with patch.object(maintenance.time, 'monotonic', side_effect=lambda: self.now), \
                patch.object(maintenance, 'SharedLogs', return_value=logs), \
                patch.object(self.session, 'dispatch', side_effect=dispatch) as dispatched, \
                patch.object(self.session, 'check', side_effect=lambda: self.advance_check(0, cutoffs)), \
                patch.object(self.session, '_record', side_effect=self.report):
            with self.assertRaises(contracts.ContractError) as caught:
                self.session.serve(channel, 'initialize')
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(self.session.cancel_deadline.end, 15.0)
        self.assertEqual([call.args[0] for call in dispatched.call_args_list], ['initialize'])
        self.assertEqual([reply['event'] for reply in replies], ['initialize'])
        self.assertEqual(len(received), 1)

    def test_valid_cancel_retains_first_deadline_when_input_logging_fails(self):
        channel, _received, replies, _cutoffs, _logs, dispatch = self.serve_cancel(0)

        class FailedLogs:
            def append(inner, _category, path, _raw, *, deadline=None):
                if path == 'control/maintenance.input':
                    raise contracts.ContractError('LogBudgetExceeded', '', 'fixture input log failure')

        with patch.object(maintenance.time, 'monotonic', side_effect=lambda: self.now), \
                patch.object(maintenance, 'SharedLogs', return_value=FailedLogs()), \
                patch.object(self.session, 'dispatch', side_effect=dispatch) as dispatched:
            with self.assertRaises(contracts.ContractError) as caught:
                self.session.serve(channel, 'initialize')
        self.assertEqual(caught.exception.code, 'LogBudgetExceeded')
        self.assertEqual(self.session.cancel_deadline.end, 15.0)
        self.assertEqual([call.args[0] for call in dispatched.call_args_list], ['initialize'])
        self.assertEqual([reply['event'] for reply in replies], ['initialize'])

    def test_cross_owner_cancel_is_logged_but_does_not_start_a_deadline(self):
        frame = {'action': 'cancel', **self.session.owner.frame(),
                 'requestSha256': self.session.request_hash}
        frame['nonce'] = 'another-owner'
        channel, received, _replies, _cutoffs, logs, dispatch = self.serve_cancel(2, frame)
        with patch.object(maintenance.time, 'monotonic', side_effect=lambda: self.now), \
                patch.object(maintenance, 'SharedLogs', return_value=logs), \
                patch.object(self.session, 'dispatch', side_effect=dispatch):
            with self.assertRaises(contracts.ContractError) as caught:
                self.session.serve(channel, 'initialize')
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertIsNone(self.session.cancel_deadline)
        self.assertEqual(len(received), 1)

    def test_wrong_request_cancel_is_logged_but_does_not_start_a_deadline(self):
        frame = {'action': 'cancel', **self.session.owner.frame(), 'requestSha256': 'wrong'}
        channel, received, _replies, _cutoffs, logs, dispatch = self.serve_cancel(2, frame)
        with patch.object(maintenance.time, 'monotonic', side_effect=lambda: self.now), \
                patch.object(maintenance, 'SharedLogs', return_value=logs), \
                patch.object(self.session, 'dispatch', side_effect=dispatch):
            with self.assertRaises(contracts.ContractError) as caught:
                self.session.serve(channel, 'initialize')
        self.assertEqual(caught.exception.code, 'HashMismatch')
        self.assertIsNone(self.session.cancel_deadline)
        self.assertEqual(len(received), 1)

    def test_pipelined_cancel_uses_completed_frame_time_during_phase(self):
        frame = {'action': 'cancel', **self.session.owner.frame(), 'requestSha256': self.session.request_hash}
        phase = {**frame, 'action': 'probe'}
        channel = FdChannel(-1, -1, self.session.deadline)
        channel.pending = contracts.encoded(phase) + contracts.encoded(frame)
        self.session._pending_inputs = []
        original_require = Owner.require

        def delayed_require(owner, item):
            self.now += 2
            return original_require(owner, item)

        with patch.object(maintenance.time, 'monotonic', side_effect=lambda: self.now), \
                patch.object(Owner, 'require', delayed_require):
            with self.assertRaises(contracts.ContractError) as caught:
                self.session._consume_control_bytes(channel, 10.0, active=True)
        self.assertEqual(caught.exception.code, 'Cancelled')
        self.assertEqual(self.session.cancel_deadline.end, 15.0)
        self.assertEqual([entry[0]['action'] for entry in self.session._pending_inputs], ['probe', 'cancel'])

    def test_repeated_cancel_during_cleanup_keeps_first_deadline(self):
        frame = {'action': 'cancel', **self.session.owner.frame(), 'requestSha256': self.session.request_hash}
        channel = FdChannel(-1, -1, self.session.deadline)
        channel.pending = contracts.encoded(frame)
        self.session._pending_inputs = []
        self.session.cancel_deadline = Deadline(15.0, 0)
        with patch.object(maintenance.time, 'monotonic', return_value=11.0):
            self.session._consume_control_bytes(channel, 11.0, active=True)
        self.assertEqual(self.session.cancel_deadline.end, 15.0)
        self.assertEqual([entry[0]['action'] for entry in self.session._pending_inputs], ['cancel'])

    def test_pipelined_control_inventory_is_bounded(self):
        frame = {'action': 'collect', **self.session.owner.frame(), 'requestSha256': self.session.request_hash}
        channel = FdChannel(-1, -1, self.session.deadline)
        channel.pending = contracts.encoded(frame) * 9
        self.session._pending_inputs = []
        with patch.object(maintenance.time, 'monotonic', return_value=10.0):
            with self.assertRaises(contracts.ContractError) as caught:
                self.session._consume_control_bytes(channel, 10.0, active=True)
        self.assertEqual(caught.exception.code, 'RuntimeBlocked')
        self.assertEqual(len(self.session._pending_inputs), 9)
        self.assertIsNone(self.session.cancel_deadline)

    def test_terminal_reply_does_not_hide_queued_commands(self):
        frame = {'action': 'collect', **self.session.owner.frame(), 'requestSha256': self.session.request_hash}
        raw, received, replies = contracts.encoded(frame), [], []

        class Logs:
            def append(inner, _category, path, value, *, deadline=None):
                if path == 'control/maintenance.input':
                    received.append(value)

        def dispatch(_action):
            self.session.phase = Phase.ROLLED_BACK
            self.session._pending_inputs.append((frame, raw, 'control/maintenance.input'))
            return self.report('rollback', {})

        channel = SimpleNamespace(deadline=self.session.deadline, send=replies.append)
        with patch.object(maintenance.time, 'monotonic', return_value=10.0), \
                patch.object(maintenance, 'SharedLogs', return_value=Logs()), \
                patch.object(self.session, 'dispatch', side_effect=dispatch):
            with self.assertRaises(contracts.ContractError) as caught:
                self.session.serve(channel, 'rollback')
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(replies, [])
        self.assertEqual(received, [raw])

    @unittest.skipUnless(sys.platform == 'linux', 'requires selectable native pipes')
    def test_real_private_pipe_carries_only_deadline_valid_replies(self):
        for delay, expected_events, expected_error in (
                (2, [], 'Cancelled'),
                (6, [], 'BlockBudgetExceeded')):
            with self.subTest(delay=delay):
                self.setUp()
                _channel, received, _replies, cutoffs, logs, dispatch = self.serve_cancel(delay)
                input_read, input_write = os.pipe()
                output_read, output_write = os.pipe()
                try:
                    frame = {'action': 'cancel', **self.session.owner.frame(),
                             'requestSha256': self.session.request_hash}
                    os.write(input_write, contracts.encoded(frame))
                    os.close(input_write)
                    input_write = -1
                    channel = FdChannel(input_read, output_write, self.session.deadline)
                    with patch.object(maintenance.time, 'monotonic', side_effect=lambda: self.now), \
                            patch.object(maintenance, 'SharedLogs', return_value=logs), \
                            patch.object(self.session, 'dispatch', side_effect=dispatch), \
                            patch.object(self.session, 'check', side_effect=lambda: self.advance_check(0, cutoffs)), \
                            patch.object(self.session, '_record', side_effect=self.report):
                        with self.assertRaises(contracts.ContractError) as caught:
                            self.session.serve(channel, 'initialize')
                    self.assertEqual(caught.exception.code, expected_error)
                    os.set_blocking(output_read, False)
                    try:
                        raw = os.read(output_read, 8192)
                    except BlockingIOError:
                        raw = b''
                    replies = [contracts.strict_json(line) for line in raw.splitlines()]
                    self.assertEqual([reply['event'] for reply in replies], expected_events)
                    self.assertEqual(self.session.cancel_deadline.end, 15.0)
                    self.assertEqual(len(received), 1)
                finally:
                    if input_write != -1:
                        os.close(input_write)
                    os.close(input_read)
                    os.close(output_read)
                    os.close(output_write)

    @unittest.skipUnless(sys.platform == 'linux', 'requires selectable native pipes')
    def test_blocked_reply_observes_cancel_before_sending_any_frame(self):
        self.session.deadline = Deadline(time.monotonic() + 15, 0)
        input_read, input_write = os.pipe()
        output_read, output_write = os.pipe()
        received, failures = [], []

        class Logs:
            def append(inner, _category, path, raw, *, deadline=None):
                if path == 'control/maintenance.input':
                    received.append(raw)

        def send_cancel():
            try:
                time.sleep(.15)
                frame = {'action': 'cancel', **self.session.owner.frame(),
                         'requestSha256': self.session.request_hash}
                os.write(input_write, contracts.encoded(frame))
            except BaseException as exc:
                failures.append(exc)

        sender = threading.Thread(target=send_cancel, name='test-blocked-maintenance-reply')
        try:
            os.set_blocking(output_write, False)
            while True:
                try:
                    os.write(output_write, b'x' * 4096)
                except BlockingIOError:
                    break
            sender.start()
            channel = FdChannel(input_read, output_write, self.session.deadline)
            with patch.object(maintenance, 'SharedLogs', return_value=Logs()), \
                    patch.object(self.session, 'dispatch', return_value=self.report('initialize', {})):
                with self.assertRaises(contracts.ContractError) as caught:
                    self.session.serve(channel, 'initialize')
            sender.join(timeout=3)
            self.assertFalse(sender.is_alive())
            self.assertEqual(failures, [])
            self.assertEqual(caught.exception.code, 'Cancelled')
            self.assertEqual(len(received), 1)
            self.assertIsNotNone(self.session.cancel_deadline)
            os.set_blocking(output_read, False)
            drained = bytearray()
            while True:
                try:
                    drained.extend(os.read(output_read, 4096))
                except BlockingIOError:
                    break
            self.assertTrue(drained)
            self.assertEqual(set(drained), {ord('x')})
        finally:
            sender.join(timeout=3)
            os.close(input_read)
            os.close(input_write)
            os.close(output_read)
            os.close(output_write)


class MaintenanceLogDeadlineTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='task20-maintenance-log-')
        self.addCleanup(temporary.cleanup)
        run_id, nonce = str(uuid.uuid4()), str(uuid.uuid4())
        self.writer = job.LogicalWriter(Path(temporary.name) / 'journal', 100_000, 10_000,
                                        run_id, 0, nonce)
        logs = SharedLogs(self.writer, 10_000)
        logs.allocate(8_000)
        self.session = MaintenanceSession.__new__(MaintenanceSession)
        self.session.writer = self.writer
        self.session.owner = Owner(str(uuid.uuid4()), run_id, 0, nonce)
        self.session.request_hash = 'a' * 64
        self.session.deadline = Deadline(100, 0)
        self.session.cancel_deadline = Deadline(15, 0)
        self.session.bounds = {'budget': {'log_bytes': 10_000}}
        self.session.phase = Phase.INITIALIZED
        self.session._control = None
        self.session._pending_inputs = []
        self.session._input_record_failed = False
        self.now = 10.0
        self.charges = []

    def assert_precharge_cutoff(self, target, action):
        original_event = SharedLogs._event

        def delayed_event(logs, kind, stream, count, *, deadline=None):
            original_event(logs, kind, stream, count, deadline=deadline)
            if kind == 'charge' and stream == 'manager':
                self.charges.append(count)
                self.now = 15.0

        with patch.object(maintenance.time, 'monotonic', side_effect=lambda: self.now), \
                patch.object(SharedLogs, '_event', delayed_event):
            with self.assertRaises(contracts.ContractError) as caught:
                action()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertNotIn(target, self.writer.paths)
        self.assertEqual(len(self.charges), 1)
        self.assertEqual(SharedLogs(self.writer, 10_000).charged['manager'], self.charges[0])

    def test_input_precharge_cannot_start_target_after_cancel_cutoff(self):
        frame = {'action': 'cancel', **self.session.owner.frame(),
                 'requestSha256': self.session.request_hash}
        self.session._pending_inputs.append((frame, contracts.encoded(frame), 'control/maintenance.input'))
        self.assert_precharge_cutoff('control/maintenance.input', self.session._persist_control)
        self.assertTrue(self.session._input_record_failed)

    def test_input_precharge_respects_original_end_without_cancel(self):
        self.session.cancel_deadline = None
        self.session.deadline = Deadline(15, 0)
        frame = {'action': 'collect', **self.session.owner.frame(),
                 'requestSha256': self.session.request_hash}
        self.session._pending_inputs.append((frame, contracts.encoded(frame), 'control/maintenance.input'))
        self.assert_precharge_cutoff('control/maintenance.input', self.session._persist_control)

    def test_phase_precharge_cannot_start_target_after_cutoff(self):
        self.assert_precharge_cutoff('control/maintenance-phases.jsonl',
                                     lambda: self.session._record('cancel', {}))

    def test_reply_precharge_cannot_start_target_or_send_after_cutoff(self):
        self.session.phase = Phase.ROLLED_BACK
        report = {'event': 'rollback', **self.session.owner.frame(), 'phase': self.session.phase.value,
                  'deadline_s': self.session.deadline.end, 'runtimeReady': False, 'solverLaunches': 0,
                  'result': {}}
        replies = []
        channel = SimpleNamespace(deadline=self.session.deadline, send=replies.append)
        with patch.object(self.session, 'dispatch', return_value=report):
            self.assert_precharge_cutoff('control/maintenance.transport',
                                         lambda: self.session._serve(channel, 'rollback'))
        self.assertEqual(replies, [])

    def test_reply_finishing_at_cutoff_keeps_bytes_but_is_not_sent(self):
        self.session.phase = Phase.ROLLED_BACK
        report = {'event': 'rollback', **self.session.owner.frame(), 'phase': self.session.phase.value,
                  'deadline_s': self.session.deadline.end, 'runtimeReady': False, 'solverLaunches': 0,
                  'result': {}}
        replies = []
        channel = SimpleNamespace(deadline=self.session.deadline, send=replies.append)
        original_write = self.writer.write

        def delayed_write(path, raw, **kwargs):
            original_write(path, raw, **kwargs)
            if path == 'control/maintenance.transport':
                self.now = 15.0

        with patch.object(maintenance.time, 'monotonic', side_effect=lambda: self.now), \
                patch.object(self.session, 'dispatch', return_value=report), \
                patch.object(self.writer, 'write', side_effect=delayed_write):
            with self.assertRaises(contracts.ContractError) as caught:
                self.session._serve(channel, 'rollback')
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertIn('control/maintenance.transport', self.writer.paths)
        self.assertEqual(SharedLogs(self.writer, 10_000).charged['manager'],
                         self.writer.paths['control/maintenance.transport'][0])
        self.assertEqual(replies, [])


if __name__ == '__main__':
    unittest.main()
