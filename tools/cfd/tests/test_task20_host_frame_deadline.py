"""Host private replies remain subject to the original deadline and pulse."""
from __future__ import annotations

from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
import uuid

from tools.cfd import contracts, job, task20_channel
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_channel import OwnedExchange
from tools.cfd.task20_protocol import Deadline, TighteningDeadline


def buffered(deadline: Deadline, raw: bytes) -> OwnedExchange:
    channel = OwnedExchange.__new__(OwnedExchange)
    channel.deadline = deadline
    channel.read_deadline = TighteningDeadline(deadline)
    channel.pending = raw
    channel.failures = []
    channel.queue = queue.Queue()
    return channel


class HostFrameDeadlineTests(unittest.TestCase):
    def test_expired_buffered_frame_is_not_delivered(self) -> None:
        raw = contracts.encoded({'event': 'fixture'})
        channel = buffered(Deadline(1, 0), raw)
        with patch('tools.cfd.task20_channel.time.monotonic', return_value=1):
            with self.assertRaises(contracts.ContractError) as caught:
                channel.receive()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(channel.pending, raw)

    def test_cancelled_pulse_refuses_buffered_frame(self) -> None:
        raw = contracts.encoded({'event': 'fixture'})
        channel = buffered(Deadline(time.monotonic() + 10, 0), raw)
        pulse = Mock(side_effect=contracts.ContractError('Cancelled', '', 'fixture cancellation'))
        with self.assertRaises(contracts.ContractError) as caught:
            channel.receive(pulse=pulse)
        self.assertEqual(caught.exception.code, 'Cancelled')
        self.assertEqual(channel.pending, raw)
        pulse.assert_called_once()

    def test_cancel_after_queue_wait_refuses_new_frame(self) -> None:
        raw = contracts.encoded({'event': 'fixture'})
        channel = buffered(Deadline(time.monotonic() + 10, 0), b'')
        channel.queue.put(raw)
        pulse = Mock(side_effect=(None, contracts.ContractError('Cancelled', '', 'fixture cancellation')))
        with self.assertRaises(contracts.ContractError) as caught:
            channel.receive(pulse=pulse)
        self.assertEqual(caught.exception.code, 'Cancelled')
        self.assertEqual(channel.pending, raw)

    def test_frame_is_not_delivered_if_parsing_consumes_deadline(self) -> None:
        raw = contracts.encoded({'event': 'fixture'})
        channel = buffered(Deadline(10, 0), raw)
        with patch('tools.cfd.task20_channel.time.monotonic', side_effect=(9, 9, 10, 10)), \
                patch.object(task20_channel, 'strict_json', wraps=contracts.strict_json) as parse:
            with self.assertRaises(contracts.ContractError) as caught:
                channel.receive()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(channel.pending, raw)
        parse.assert_called_once()

    def test_frame_is_not_delivered_if_cancelled_during_parse(self) -> None:
        raw = contracts.encoded({'event': 'fixture'})
        channel = buffered(Deadline(time.monotonic() + 10, 0), raw)
        pulse = Mock(side_effect=(None, contracts.ContractError('Cancelled', '', 'fixture cancellation')))
        with self.assertRaises(contracts.ContractError) as caught:
            channel.receive(pulse=pulse)
        self.assertEqual(caught.exception.code, 'Cancelled')
        self.assertEqual(channel.pending, raw)
        self.assertEqual(pulse.call_count, 2)

    def test_existing_reader_error_refuses_buffered_frame(self) -> None:
        raw = contracts.encoded({'event': 'fixture'})
        channel = buffered(Deadline(time.monotonic() + 10, 0), raw)
        error = OSError('fixture reader failure')
        channel.failures.append(error)
        with self.assertRaises(OSError) as caught:
            channel.receive()
        self.assertIs(caught.exception, error)
        self.assertEqual(channel.pending, raw)

    def test_reader_error_during_parse_refuses_frame(self) -> None:
        raw = contracts.encoded({'event': 'fixture'})
        channel = buffered(Deadline(time.monotonic() + 10, 0), raw)
        error = OSError('fixture reader failure')
        def parse(value):
            channel.failures.append(error)
            return contracts.strict_json(value)
        with patch.object(task20_channel, 'strict_json', side_effect=parse):
            with self.assertRaises(OSError) as caught:
                channel.receive()
        self.assertIs(caught.exception, error)
        self.assertEqual(channel.pending, raw)

    def test_invalid_frame_is_not_consumed(self) -> None:
        raw = b'not-json\n'
        channel = buffered(Deadline(time.monotonic() + 10, 0), raw)
        with self.assertRaises(contracts.ContractError) as caught:
            channel.receive()
        self.assertEqual(caught.exception.code, 'InvalidJson')
        self.assertEqual(channel.pending, raw)

    def test_oversized_buffered_frame_is_not_consumed(self) -> None:
        raw = b'x' * 1048577 + b'\n'
        channel = buffered(Deadline(time.monotonic() + 10, 0), raw)
        with self.assertRaises(contracts.ContractError) as caught:
            channel.receive()
        self.assertEqual(caught.exception.code, 'InvalidJson')
        self.assertEqual(channel.pending, raw)

    def test_timely_buffered_frames_remain_ordered_and_pulsed(self) -> None:
        channel = buffered(Deadline(time.monotonic() + 10, 0),
                           contracts.encoded({'id': 1}) + contracts.encoded({'id': 2}))
        pulse = Mock()
        self.assertEqual(channel.receive(pulse=pulse), {'id': 1})
        self.assertEqual(channel.receive(pulse=pulse), {'id': 2})
        self.assertEqual(channel.pending, b'')
        self.assertEqual(pulse.call_count, 4)


@unittest.skipUnless(sys.platform == 'win32', 'requires the actual Windows retained-process handle')
class HostFramePipeTests(unittest.TestCase):
    def test_real_private_child_buffered_reply_respects_cancellation(self) -> None:
        with tempfile.TemporaryDirectory(prefix='task20-host-frame-') as directory:
            writer = job.LogicalWriter(Path(directory) / 'run', 200000, 1000,
                                       str(uuid.uuid4()), 0, str(uuid.uuid4()))
            logs = SharedLogs(writer, 16000)
            logs.allocate(12000)
            program = ("import os,sys;os.write(1,b'{\"id\":1}\\n{\"id\":2}\\n');"
                       "sys.stdin.buffer.read()")
            child = subprocess.Popen([sys.executable, '-I', '-S', '-B', '-c', program],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            channel = None
            try:
                channel = OwnedExchange(child, Deadline(time.monotonic() + 15, 0), logs, 'control/private')
                self.assertEqual(channel.receive(), {'id': 1})
                self.assertEqual(channel.pending, contracts.encoded({'id': 2}))
                pulse = Mock(side_effect=contracts.ContractError('Cancelled', '', 'fixture cancellation'))
                with self.assertRaises(contracts.ContractError) as caught:
                    channel.receive(pulse=pulse)
                self.assertEqual(caught.exception.code, 'Cancelled')
                self.assertEqual(channel.pending, contracts.encoded({'id': 2}))
                self.assertEqual(channel.receive(), {'id': 2})
                self.assertEqual(channel.finish()['process']['exitCodeUnsigned'], 0)
            finally:
                try:
                    if channel is not None:
                        channel.close()
                finally:
                    if child.poll() is None:
                        child.terminate()
                    try:
                        child.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait(timeout=5)
                    for stream in (child.stdin, child.stdout, child.stderr):
                        if stream is not None and not stream.closed:
                            stream.close()


if __name__ == '__main__':
    unittest.main()
