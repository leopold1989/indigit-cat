"""Original cancellation must be checked while an owned exchange drains."""
from __future__ import annotations

from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import uuid

from tools.cfd import contracts, job, task20_context, task20_observer
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_channel import OwnedExchange
from tools.cfd.task20_protocol import Deadline, Owner, TighteningDeadline


def registration_context(channel, check):
    context = task20_context.RunContext.__new__(task20_context.RunContext)
    context._start_admitted, context.exchanges = False, []
    context.check, context.exchange = check, lambda *_args: channel
    context.binding = {'approvalRef': 'approval'}
    context.value = {'inputArtifacts': [
        {'id': 'binding', 'role': 'service_runtime_binding', 'sha256': '2' * 64},
        {'id': 'approval', 'sha256': '3' * 64}]}
    return context


def authority(original_owner: Owner):
    return {'status': 'authority_only', 'runtimeReady': False, 'authority': {
        'configId': 'fixture', 'jobId': original_owner.job_id, 'runId': original_owner.run_id,
        'generation': original_owner.generation, 'bindingSha256': '2' * 64,
        'approvalSha256': '3' * 64, 'evidence': []}}


class FinishCancelTests(unittest.TestCase):
    def held_fixture(self, results):
        held = task20_observer.HeldChild.__new__(task20_observer.HeldChild)
        held._api = SimpleNamespace(WaitForSingleObject=Mock(side_effect=results))
        held._handle = object()
        held._deadline = Deadline(time.monotonic() + 10, 0)
        held._forced = False
        return held

    def test_held_wait_pulses_between_timeouts(self) -> None:
        held = self.held_fixture((258, 0))
        pulse, observed = Mock(), object()
        with patch.object(task20_observer.HeldChild, 'identity'), \
                patch.object(task20_observer, 'HeldExit', return_value=observed) as exit_observation:
            self.assertIs(held.wait(pulse=pulse), observed)
        self.assertEqual(pulse.call_count, 3)
        self.assertEqual(held._api.WaitForSingleObject.call_count, 2)
        self.assertTrue(all(call.args[1] == 50 for call in held._api.WaitForSingleObject.call_args_list))
        exit_observation.assert_called_once_with(held)

    def test_held_wait_refuses_cancel_before_signal(self) -> None:
        held = self.held_fixture((258, 0))
        pulse = Mock(side_effect=(None, contracts.ContractError('Cancelled', '', 'fixture cancellation')))
        with patch.object(task20_observer.HeldChild, 'identity'), \
                patch.object(task20_observer, 'HeldExit') as exit_observation:
            with self.assertRaises(contracts.ContractError) as caught:
                held.wait(pulse=pulse)
        self.assertEqual(caught.exception.code, 'Cancelled')
        self.assertEqual(held._api.WaitForSingleObject.call_count, 1)
        exit_observation.assert_not_called()

    def test_held_wait_refuses_cancel_after_signal(self) -> None:
        held = self.held_fixture((0,))
        pulse = Mock(side_effect=(None, contracts.ContractError('Cancelled', '', 'fixture cancellation')))
        with patch.object(task20_observer.HeldChild, 'identity'), \
                patch.object(task20_observer, 'HeldExit') as exit_observation:
            with self.assertRaises(contracts.ContractError) as caught:
                held.wait(pulse=pulse)
        self.assertEqual(caught.exception.code, 'Cancelled')
        self.assertEqual(held._api.WaitForSingleObject.call_count, 1)
        exit_observation.assert_not_called()

    def test_held_wait_cannot_extend_original_deadline(self) -> None:
        held = self.held_fixture((258, 0))
        held._deadline = Deadline(10, 0)
        with patch.object(task20_observer.HeldChild, 'identity'), \
                patch.object(task20_observer, 'HeldExit') as exit_observation, \
                patch('tools.cfd.task20_observer.time.monotonic', side_effect=(9.9, 10.0)):
            with self.assertRaises(contracts.ContractError) as caught:
                held.wait(pulse=lambda: None)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(held._api.WaitForSingleObject.call_count, 1)
        exit_observation.assert_not_called()

    def test_held_wait_refuses_failed_kernel_wait(self) -> None:
        held = self.held_fixture((-1,))
        with patch.object(task20_observer.HeldChild, 'identity'), \
                patch.object(task20_observer, 'HeldExit') as exit_observation:
            with self.assertRaises(contracts.ContractError) as caught:
                held.wait(pulse=lambda: None)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        exit_observation.assert_not_called()

    def test_finish_cancel_after_log_does_not_publish_observation(self) -> None:
        cancelled = threading.Event()
        observation = SimpleNamespace(read=lambda: {'exitCodeUnsigned': 0})
        channel = OwnedExchange.__new__(OwnedExchange)
        channel.child = SimpleNamespace(stdin=SimpleNamespace(closed=True), poll=lambda: 0)
        channel.held = SimpleNamespace(wait=lambda **_kwargs: observation)
        channel.observation, channel.threads = None, []
        channel.deadline = Deadline(time.monotonic() + 10, 0)
        channel.read_deadline = TighteningDeadline(channel.deadline)
        channel.failures, channel.pending, channel.queue = [], b'', queue.Queue()
        channel.logs = SimpleNamespace(append=Mock(side_effect=lambda *_args, **_kwargs: cancelled.set()))
        channel.prefix = 'fixture'
        def check():
            if cancelled.is_set():
                raise contracts.ContractError('Cancelled', '', 'fixture cancellation')
        with self.assertRaises(contracts.ContractError) as caught:
            channel.finish(pulse=check)
        self.assertEqual(caught.exception.code, 'Cancelled')
        self.assertIsNone(channel.observation)
        channel.logs.append.assert_called_once()

    def test_registration_cancel_during_thread_join_is_not_accepted(self) -> None:
        original_owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
        release, cancelled = threading.Event(), threading.Event()
        thread = threading.Thread(target=release.wait, name='fixture-delayed-reader')
        thread.start()
        channel = OwnedExchange.__new__(OwnedExchange)
        channel.child = SimpleNamespace(stdin=SimpleNamespace(closed=True), poll=lambda: 0)
        channel.held = SimpleNamespace(wait=lambda **_kwargs: SimpleNamespace())
        channel.observation = None
        channel.threads, channel.deadline = [thread], Deadline(time.monotonic() + 2, 0)
        channel.read_deadline = TighteningDeadline(channel.deadline)
        channel.failures, channel.pending, channel.queue = [], b'', queue.Queue()
        channel.logs, channel.prefix = SimpleNamespace(append=Mock()), 'fixture'
        def check():
            if cancelled.is_set():
                raise contracts.ContractError('Cancelled', '', 'fixture cancellation')
        def receive(*, pulse=None):
            if pulse is not None:
                pulse()
            return authority(original_owner)
        channel.receive = receive
        context = registration_context(channel, check)
        timer = threading.Timer(.1, cancelled.set)
        timer.start()
        try:
            with patch('tools.cfd.task20_authority.match_entry') as match:
                with self.assertRaises(contracts.ContractError) as caught:
                    context.inspect_start_registration()
                self.assertEqual(caught.exception.code, 'Cancelled')
                self.assertFalse(context._start_admitted)
                self.assertIsNone(channel.observation)
                match.assert_not_called()
                channel.logs.append.assert_not_called()
        finally:
            release.set()
            thread.join(timeout=5)
            timer.cancel()
            timer.join(timeout=5)
        self.assertFalse(thread.is_alive())
        self.assertFalse(timer.is_alive())


@unittest.skipUnless(sys.platform == 'win32', 'requires the actual Windows retained-process handle')
class FinishPipeTests(unittest.TestCase):
    def test_registration_cancel_while_waiting_for_real_child(self) -> None:
        with tempfile.TemporaryDirectory(prefix='task20-finish-pipe-') as directory:
            root = Path(directory)
            ready = root / 'received-eof'
            original_owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
            writer = job.LogicalWriter(root / 'run', 200000, 1000, original_owner.run_id,
                                       original_owner.generation, original_owner.nonce)
            logs = SharedLogs(writer, 16000)
            logs.allocate(12000)
            frame = contracts.encoded(authority(original_owner)).decode('utf-8')
            program = ("import os,pathlib,sys,time;os.write(1,sys.argv[2].encode());"
                       "sys.stdin.buffer.read();pathlib.Path(sys.argv[1]).touch();time.sleep(5)")
            child = subprocess.Popen([sys.executable, '-I', '-S', '-B', '-c', program, str(ready), frame],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            channel = None
            try:
                channel = OwnedExchange(child, Deadline(time.monotonic() + 10, 0), logs, 'control/private')
                def check():
                    if ready.exists():
                        raise contracts.ContractError('Cancelled', '', 'fixture cancellation')
                context = registration_context(channel, check)
                started = time.monotonic()
                with patch('tools.cfd.task20_authority.match_entry') as match:
                    with self.assertRaises(contracts.ContractError) as caught:
                        context.inspect_start_registration()
                    elapsed = time.monotonic() - started
                    self.assertEqual(caught.exception.code, 'Cancelled')
                    self.assertLess(elapsed, 4)
                    self.assertFalse(context._start_admitted)
                    self.assertIsNone(channel.observation)
                    match.assert_not_called()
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
