"""Original deadlines and shutdown apply to buffered private control frames."""
from __future__ import annotations

import os
import select
import sys
import time
import unittest
from unittest.mock import patch

from tools.cfd.contracts import ContractError, encoded
from tools.cfd.task20_protocol import Deadline, FdChannel


class PrivateFrameDeadlineTests(unittest.TestCase):
    def test_expired_buffered_frame_is_not_delivered(self) -> None:
        channel = FdChannel(-1, -1, Deadline(1, 0))
        frame = encoded({'action': 'fixture'})
        channel.pending = frame
        with patch('tools.cfd.task20_protocol.time.monotonic', return_value=1):
            with self.assertRaises(ContractError) as caught:
                channel.receive()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(channel.pending, frame)

    def test_interrupted_buffered_frame_is_not_delivered(self) -> None:
        channel = FdChannel(-1, -1, Deadline(time.monotonic() + 10, 0))
        frame = encoded({'action': 'fixture'})
        channel.pending = frame
        channel.interrupted = lambda: True
        with self.assertRaises(ContractError) as caught:
            channel.receive()
        self.assertEqual(caught.exception.code, 'Cancelled')
        self.assertEqual(channel.pending, frame)

    def test_frame_is_not_delivered_if_parsing_consumes_deadline(self) -> None:
        channel = FdChannel(-1, -1, Deadline(10, 0))
        frame = encoded({'action': 'fixture'})
        channel.pending = frame
        with patch('tools.cfd.task20_protocol.time.monotonic', side_effect=(9, 10)):
            with self.assertRaises(ContractError) as caught:
                channel.receive()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(channel.pending, frame)

    def test_frame_is_not_delivered_if_reader_stops_during_parse(self) -> None:
        channel = FdChannel(-1, -1, Deadline(time.monotonic() + 10, 0))
        frame = encoded({'action': 'fixture'})
        channel.pending = frame
        states = iter((False, True))
        channel.interrupted = lambda: next(states)
        with self.assertRaises(ContractError) as caught:
            channel.receive()
        self.assertEqual(caught.exception.code, 'Cancelled')
        self.assertEqual(channel.pending, frame)

    def test_timely_buffered_frames_are_consumed_in_order(self) -> None:
        channel = FdChannel(-1, -1, Deadline(time.monotonic() + 10, 0))
        channel.pending = encoded({'id': 1}) + encoded({'id': 2})
        self.assertEqual(channel.receive(), {'id': 1})
        self.assertEqual(channel.receive(), {'id': 2})
        self.assertEqual(channel.pending, b'')

    def test_expired_readiness_does_not_start_a_private_write(self) -> None:
        channel = FdChannel(-1, 7, Deadline(10, 0))
        with patch('tools.cfd.task20_protocol.time.monotonic', side_effect=(9, 10)), \
                patch('tools.cfd.task20_protocol.select.select', return_value=([], [7], [])), \
                patch('tools.cfd.task20_protocol.os.write', side_effect=lambda _fd, raw: len(raw)) as write:
            with self.assertRaises(ContractError) as caught:
                channel.send({'id': 1})
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        write.assert_not_called()

    def test_write_finishing_at_deadline_is_not_reported_successful(self) -> None:
        channel = FdChannel(-1, 7, Deadline(10, 0))
        with patch('tools.cfd.task20_protocol.time.monotonic', side_effect=(9, 9, 10)), \
                patch('tools.cfd.task20_protocol.select.select', return_value=([], [7], [])), \
                patch('tools.cfd.task20_protocol.os.write', side_effect=lambda _fd, raw: len(raw)) as write:
            with self.assertRaises(ContractError) as caught:
                channel.send({'id': 1})
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(write.call_count, 1)

    def test_expired_partial_write_has_no_following_fragment(self) -> None:
        channel = FdChannel(-1, 7, Deadline(10, 0))
        with patch('tools.cfd.task20_protocol.time.monotonic', side_effect=(9, 9, 10)), \
                patch('tools.cfd.task20_protocol.select.select', return_value=([], [7], [])), \
                patch('tools.cfd.task20_protocol.os.write', return_value=1) as write:
            with self.assertRaises(ContractError) as caught:
                channel.send({'id': 1})
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(write.call_count, 1)

    def test_timely_partial_writes_keep_exact_frame_order(self) -> None:
        channel = FdChannel(-1, 7, Deadline(10, 0))
        frame = encoded({'id': 1})
        with patch('tools.cfd.task20_protocol.time.monotonic', return_value=9), \
                patch('tools.cfd.task20_protocol.select.select', return_value=([], [7], [])), \
                patch('tools.cfd.task20_protocol.os.write', side_effect=(2, len(frame) - 2)) as write:
            channel.send({'id': 1})
        self.assertEqual([call.args[1] for call in write.call_args_list], [frame, frame[2:]])

    def test_waiting_private_write_pulses_cancellation_without_writing(self) -> None:
        channel = FdChannel(-1, 7, Deadline(10, 0))
        pulses = []

        def pulse():
            pulses.append(True)
            if len(pulses) == 2:
                raise ContractError('Cancelled', '', 'fixture control cancellation')

        with patch('tools.cfd.task20_protocol.time.monotonic', return_value=9), \
                patch('tools.cfd.task20_protocol.select.select', return_value=([], [], [])) as wait, \
                patch('tools.cfd.task20_protocol.os.write') as write:
            with self.assertRaises(ContractError) as caught:
                channel.send({'id': 1}, pulse=pulse)
        self.assertEqual(caught.exception.code, 'Cancelled')
        self.assertEqual(wait.call_args.args[3], .05)
        write.assert_not_called()

    def test_cancel_after_private_write_does_not_send_another_fragment(self) -> None:
        channel = FdChannel(-1, 7, Deadline(10, 0))
        pulses = []

        def pulse():
            pulses.append(True)
            if len(pulses) == 3:
                raise ContractError('Cancelled', '', 'fixture control cancellation')

        with patch('tools.cfd.task20_protocol.time.monotonic', return_value=9), \
                patch('tools.cfd.task20_protocol.select.select', return_value=([], [7], [])), \
                patch('tools.cfd.task20_protocol.os.write', return_value=1) as write:
            with self.assertRaises(ContractError) as caught:
                channel.send({'id': 1}, pulse=pulse)
        self.assertEqual(caught.exception.code, 'Cancelled')
        self.assertEqual(write.call_count, 1)

    @unittest.skipUnless(sys.platform == 'linux', 'POSIX pipe select is required')
    def test_real_pipe_readiness_after_deadline_does_not_send(self) -> None:
        reader, writer = os.pipe()
        self.addCleanup(os.close, reader)
        self.addCleanup(os.close, writer)
        os.set_blocking(reader, False)
        deadline = Deadline(time.monotonic() + .4, 0)
        channel = FdChannel(reader, writer, deadline)
        actual_select = select.select

        def delayed_select(*args):
            ready = actual_select(*args)
            time.sleep(max(0, deadline.end - time.monotonic()) + .02)
            return ready

        with patch('tools.cfd.task20_protocol.select.select', side_effect=delayed_select):
            with self.assertRaises(ContractError) as caught:
                channel.send({'id': 1})
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        with self.assertRaises(BlockingIOError):
            os.read(reader, 4096)

    @unittest.skipUnless(sys.platform == 'linux', 'POSIX pipe select is required')
    def test_real_pipe_write_after_deadline_is_not_success(self) -> None:
        reader, writer = os.pipe()
        self.addCleanup(os.close, reader)
        self.addCleanup(os.close, writer)
        deadline = Deadline(time.monotonic() + .4, 0)
        channel = FdChannel(reader, writer, deadline)
        actual_write = os.write

        def delayed_write(fd, raw):
            count = actual_write(fd, raw)
            time.sleep(max(0, deadline.end - time.monotonic()) + .02)
            return count

        with patch('tools.cfd.task20_protocol.os.write', side_effect=delayed_write):
            with self.assertRaises(ContractError) as caught:
                channel.send({'id': 1})
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(os.read(reader, 4096), encoded({'id': 1}))

    @unittest.skipUnless(sys.platform == 'linux', 'POSIX pipe select is required')
    def test_real_pipe_second_frame_cannot_outlive_deadline(self) -> None:
        reader, writer = os.pipe()
        self.addCleanup(os.close, reader)
        self.addCleanup(os.close, writer)
        deadline = Deadline(time.monotonic() + 1, 0)
        channel = FdChannel(reader, writer, deadline)
        first, second = encoded({'id': 1}), encoded({'id': 2})
        self.assertEqual(os.write(writer, first + second), len(first + second))
        self.assertEqual(channel.receive(), {'id': 1})
        self.assertEqual(channel.pending, second)
        time.sleep(max(0, deadline.end - time.monotonic()) + .02)
        self.assertGreaterEqual(time.monotonic(), deadline.end)
        with self.assertRaises(ContractError) as caught:
            channel.receive()
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(channel.pending, second)


if __name__ == '__main__':
    unittest.main()
