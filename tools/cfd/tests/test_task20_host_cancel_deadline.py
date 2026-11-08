"""Host cancellation freezes the original grace before durable control logging."""
from __future__ import annotations

import json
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

from tools.cfd import contracts, job, task20_cancel, task20_context
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_cancel import CancelEndpoint
from tools.cfd.task20_protocol import Deadline, Owner, TighteningDeadline


class _HostCancelFixture:
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix='task20-host-cancel-deadline-')
        self.addCleanup(temporary.cleanup)
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
        writer = job.LogicalWriter(Path(temporary.name) / 'run', 1000000, 1000,
                                   owner.run_id, owner.generation, owner.nonce)
        logs = SharedLogs(writer, 200000)
        logs.allocate(150000)
        context = task20_context.RunContext.__new__(task20_context.RunContext)
        context.deadline = Deadline(20, 0)
        context.read_deadline = TighteningDeadline(context.deadline)
        context.value = {'budget': {'cancelGrace_s': 5}}
        context._cancel = threading.Event()
        context.cancel_deadline = None
        context.state = task20_context.SealState.UNCHECKED
        endpoint = CancelEndpoint.__new__(CancelEndpoint)
        endpoint.owner, endpoint.deadline, endpoint.logs = owner, context.deadline, logs
        endpoint.cancel, endpoint.cancel_deadline = context.cancel, None
        endpoint.handle = object()
        endpoint.log_path = 'control/cancel.transport.jsonl'
        endpoint.state = 'request'
        self.now, self.owner, self.writer, self.logs = [10.0], owner, writer, logs
        self.context, self.endpoint = context, endpoint
        self.set_request(contracts.encoded({'action': 'cancel', **owner.frame()}))

    def set_request(self, raw: bytes) -> None:
        responses = iter((0, 258))
        self.endpoint.api = SimpleNamespace(
            WAIT_OBJECT_0=0, WaitForMultipleObjects=lambda *_args: next(responses),
            WriteFile=Mock(return_value=(SimpleNamespace(event=object()), 0)))
        self.endpoint.overlapped = SimpleNamespace(
            event=object(), GetOverlappedResult=lambda _wait: (len(raw), 0), getbuffer=lambda: raw)

    def assert_original_cancel(self) -> None:
        self.assertTrue(self.context._cancel.is_set())
        self.assertEqual(self.context.cancel_deadline.end, 15.0)
        self.assertEqual(self.context.read_deadline.end, 15.0)
        self.assertEqual(self.context.state, task20_context.SealState.INVALID)


class HostCancelDeadlineTests(_HostCancelFixture, unittest.TestCase):
    def test_slow_input_precharge_cannot_restart_cancel_grace_or_ack(self) -> None:
        original_event = SharedLogs._event

        def delayed_event(logs, event, stream, count, *, deadline=None):
            original_event(logs, event, stream, count, deadline=deadline)
            if event == 'charge' and stream == 'manager':
                self.now[0] = 16.0

        self.endpoint._write = Mock()
        with patch.object(task20_cancel.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(SharedLogs, '_event', delayed_event):
            with self.assertRaises(contracts.ContractError) as caught:
                self.endpoint.poll()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assert_original_cancel()
        self.assertGreater(SharedLogs(self.writer, 200000).charged['manager'], 0)
        self.assertNotIn(self.endpoint.log_path, self.writer.paths)
        self.endpoint._write.assert_not_called()

    def test_slow_owner_validation_cannot_restart_cancel_grace(self) -> None:
        original_matches = Owner.matches

        def delayed_matches(owner, frame):
            result = original_matches(owner, frame)
            self.now[0] = 16.0
            return result

        self.endpoint._write = Mock()
        with patch.object(task20_cancel.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(Owner, 'matches', delayed_matches):
            with self.assertRaises(contracts.ContractError) as caught:
                self.endpoint.poll()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assert_original_cancel()
        self.assertEqual(SharedLogs(self.writer, 200000).charged['manager'], 0)
        self.endpoint._write.assert_not_called()

    def test_slow_buffer_copy_cannot_restart_cancel_grace(self) -> None:
        original_buffer = self.endpoint.overlapped.getbuffer

        def delayed_buffer():
            raw = original_buffer()
            self.now[0] = 16.0
            return raw

        self.endpoint.overlapped.getbuffer = delayed_buffer
        self.endpoint._write = Mock()
        with patch.object(task20_cancel.time, 'monotonic', side_effect=lambda: self.now[0]):
            with self.assertRaises(contracts.ContractError) as caught:
                self.endpoint.poll()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assert_original_cancel()
        self.assertEqual(SharedLogs(self.writer, 200000).charged['manager'], 0)
        self.endpoint._write.assert_not_called()

    def test_input_logging_failure_preserves_received_cancellation(self) -> None:
        self.endpoint._write = Mock()
        with patch.object(task20_cancel.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(self.logs, 'append', side_effect=OSError('fixture input log failure')):
            with self.assertRaisesRegex(OSError, 'fixture input log failure'):
                self.endpoint.poll()
        self.assert_original_cancel()
        self.endpoint._write.assert_not_called()

    def test_repeated_cancel_cannot_extend_the_first_grace(self) -> None:
        self.endpoint.cancel_deadline = self.context.cancel(10.0)
        self.now[0] = 12.0
        self.endpoint._write = Mock()
        with patch.object(task20_cancel.time, 'monotonic', side_effect=lambda: self.now[0]):
            self.endpoint.poll()
        self.assert_original_cancel()
        self.endpoint._write.assert_called_once()
        self.assertTrue(contracts.strict_json(self.endpoint._write.call_args.args[0])['accepted'])

    def test_wrong_owner_does_not_cancel_and_gets_negative_ack(self) -> None:
        self.set_request(contracts.encoded({'action': 'cancel', **dict(self.owner.frame(), nonce='wrong')}))
        self.endpoint._write = Mock()
        with patch.object(task20_cancel.time, 'monotonic', side_effect=lambda: self.now[0]):
            self.endpoint.poll()
        self.assertFalse(self.context._cancel.is_set())
        self.assertIsNone(self.context.cancel_deadline)
        self.assertEqual(self.context.read_deadline.end, 20.0)
        self.assertFalse(contracts.strict_json(self.endpoint._write.call_args.args[0])['accepted'])
        self.assertGreater(SharedLogs(self.writer, 200000).charged['manager'], 0)

    def test_malformed_request_is_recorded_without_cancellation(self) -> None:
        self.set_request(b'{bad\n')
        self.endpoint._write = Mock()
        with patch.object(task20_cancel.time, 'monotonic', side_effect=lambda: self.now[0]):
            with self.assertRaises(contracts.ContractError):
                self.endpoint.poll()
        self.assertFalse(self.context._cancel.is_set())
        self.assertIsNone(self.context.cancel_deadline)
        self.assertIn(self.endpoint.log_path, self.writer.paths)
        self.endpoint._write.assert_not_called()

    def test_slow_reply_precharge_cannot_send_success_ack(self) -> None:
        original_event = SharedLogs._event
        charges = []

        def delayed_event(logs, event, stream, count, *, deadline=None):
            original_event(logs, event, stream, count, deadline=deadline)
            if event == 'charge' and stream == 'manager':
                charges.append(count)
                if len(charges) == 2:
                    self.now[0] = 16.0

        with patch.object(task20_cancel.time, 'monotonic', side_effect=lambda: self.now[0]), \
                patch.object(SharedLogs, '_event', delayed_event):
            with self.assertRaises(contracts.ContractError) as caught:
                self.endpoint.poll()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assert_original_cancel()
        self.assertEqual(len(charges), 2)
        self.assertEqual(SharedLogs(self.writer, 200000).charged['manager'], sum(charges))
        self.endpoint.api.WriteFile.assert_not_called()


@unittest.skipUnless(sys.platform == 'win32', 'requires the actual Windows AF_PIPE endpoint')
class HostCancelPipeDeadlineTests(_HostCancelFixture, unittest.TestCase):
    def test_real_client_does_not_receive_ack_after_slow_input_precharge(self) -> None:
        self.context.deadline = Deadline(time.monotonic() + 10, 0)
        self.context.value['budget']['cancelGrace_s'] = .2
        endpoint = CancelEndpoint(self.owner, self.context.deadline, self.logs, self.context.cancel)
        script = (
            'import json,sys\n'
            'from multiprocessing.connection import Client\n'
            'o=json.loads(sys.argv[2])\n'
            'c=Client(sys.argv[1],family="AF_PIPE",authkey=o["nonce"].encode())\n'
            'c.send_bytes((json.dumps(dict(action="cancel",**o))+"\\n").encode())\n'
            'try:\n'
            '    result=c.recv_bytes()\n'
            'except (EOFError,OSError):\n'
            '    print("no-ack",flush=True)\n'
            'else:\n'
            '    print("ack:"+result.hex(),flush=True)\n'
            'c.close()\n'
        )
        client = subprocess.Popen([sys.executable, '-I', '-S', '-B', '-c', script,
                                   endpoint.path, json.dumps(self.owner.frame())],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        original_event = SharedLogs._event

        def delayed_event(logs, event, stream, count, *, deadline=None):
            original_event(logs, event, stream, count, deadline=deadline)
            if event == 'charge' and stream == 'manager' and endpoint.state == 'request':
                time.sleep(.3)

        caught = None
        try:
            with patch.object(SharedLogs, '_event', delayed_event):
                end = time.monotonic() + 8
                while time.monotonic() < end and caught is None:
                    try:
                        endpoint.poll()
                    except contracts.ContractError as exc:
                        caught = exc
                    time.sleep(.001)
        finally:
            endpoint.close()
            try:
                out, err = client.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                client.terminate()
                client.communicate(timeout=5)
                self.fail('fixture client did not exit after its original endpoint closed')
        self.assertIsNotNone(caught)
        self.assertEqual(caught.code, 'BlockBudgetExceeded')
        self.assertTrue(self.context._cancel.is_set())
        self.assertIsNotNone(self.context.cancel_deadline)
        self.assertEqual(client.returncode, 0, err)
        self.assertEqual(out.strip(), b'no-ack')


if __name__ == '__main__':
    unittest.main()
