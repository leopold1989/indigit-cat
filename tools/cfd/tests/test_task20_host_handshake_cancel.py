"""Host cancellation while awaiting registration and guest clock replies."""
from __future__ import annotations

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
from tools.cfd.task20_protocol import Deadline, Owner


def owner() -> Owner:
    return Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))


def manager_context(exchange, original_owner: Owner, cancelled: threading.Event, started: float):
    def check():
        if cancelled.is_set():
            raise contracts.ContractError('Cancelled', '', 'fixture cancellation')
    return SimpleNamespace(
        value={'budget': dict(job.MAXIMA, wall_s=30, solverWall_s=10, log_bytes=200000,
                              cancelGrace_s=2, cumulativeWall_s=0, cumulativeSolverCalls=0)},
        binding={'lease_s': 1, 'stopSealReserve_s': 5},
        writer=SimpleNamespace(), owner=original_owner, started=started, deadline=Deadline(started + 10, 5),
        configuration=SimpleNamespace(manager_log_bytes=150000, clock_error_s=0),
        manager_started=False, _cancel=cancelled, cancel_deadline=Deadline(started + 5, 0),
        cancel_endpoint=SimpleNamespace(poll=lambda: None), check=check, exchange=lambda *_args: exchange)


class FixtureExchange:
    def __init__(self, original_owner: Owner, cancelled: threading.Event):
        self.owner = original_owner
        self.cancelled = cancelled
        self.frames = []
        self.finished = False

    def send(self, frame, *, pulse=None, stop_deadline=None, deadline=None):
        if pulse is not None:
            pulse()
        self.frames.append(frame)
        if frame.get('action') == 'deadline_sample_request':
            self.cancelled.set()
        if pulse is not None:
            pulse()

    def receive(self, *, pulse=None):
        if pulse is not None:
            pulse()
        if not self.frames:
            return {'status': 'fixture-not-authorized', 'runtimeReady': False}
        return {'event': 'deadline_sample', **self.owner.frame(),
                'sampleNonce': self.frames[0]['sampleNonce'], 'guestMonotonic_s': time.monotonic(),
                'bootId': 'fixture-boot', 'timeNamespaceInode': 1234}

    def finish(self, *, pulse=None):
        if pulse is not None:
            pulse()
        self.finished = True


class HandshakeCancelTests(unittest.TestCase):
    def test_registration_receive_keeps_successful_original_check(self) -> None:
        original_owner = owner()
        channel = FixtureExchange(original_owner, threading.Event())
        proof = {'configId': 'fixture', 'jobId': original_owner.job_id, 'runId': original_owner.run_id,
                 'generation': original_owner.generation, 'bindingSha256': '2' * 64,
                 'approvalSha256': '3' * 64, 'evidence': []}
        def receive(*, pulse=None):
            if pulse is not None:
                pulse()
            return {'status': 'authority_only', 'runtimeReady': False, 'authority': proof}
        channel.receive = receive
        context = task20_context.RunContext.__new__(task20_context.RunContext)
        context._start_admitted, context.exchanges = False, []
        context.check, context.exchange = Mock(), lambda *_args: channel
        context.binding = {'approvalRef': 'approval'}
        context.value = {'inputArtifacts': [
            {'id': 'binding', 'role': 'service_runtime_binding', 'sha256': '2' * 64},
            {'id': 'approval', 'sha256': '3' * 64}]}
        with patch('tools.cfd.task20_authority.match_entry') as match:
            context.inspect_start_registration()
        self.assertTrue(context._start_admitted)
        self.assertTrue(channel.finished)
        self.assertGreaterEqual(context.check.call_count, 3)
        match.assert_called_once()

    def test_registration_receive_polls_original_cancellation(self) -> None:
        original_owner = owner()
        cancelled = threading.Event()
        channel = FixtureExchange(original_owner, cancelled)
        context = task20_context.RunContext.__new__(task20_context.RunContext)
        context._start_admitted, context.exchanges = False, []
        def check():
            if cancelled.is_set():
                raise contracts.ContractError('Cancelled', '', 'fixture cancellation')
        def exchange(*_args):
            cancelled.set()
            return channel
        context.check, context.exchange = check, exchange
        with self.assertRaises(contracts.ContractError) as caught:
            context.inspect_start_registration()
        self.assertEqual(caught.exception.code, 'Cancelled')
        self.assertFalse(channel.finished)
        self.assertFalse(context._start_admitted)

    def test_manager_sample_receive_polls_before_grant(self) -> None:
        started = time.monotonic()
        original_owner, cancelled = owner(), threading.Event()
        channel = FixtureExchange(original_owner, cancelled)
        context = manager_context(channel, original_owner, cancelled, started)
        with self.assertRaises(contracts.ContractError) as caught:
            task20_dispatch.run_started(context)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual([frame['action'] for frame in channel.frames], ['deadline_sample_request'])
        self.assertTrue(context.manager_started)

    def test_seal_sample_receive_polls_before_grant_or_inspection(self) -> None:
        with tempfile.TemporaryDirectory(prefix='task20-seal-handshake-') as directory:
            original_owner, cancelled = owner(), threading.Event()
            channel = FixtureExchange(original_owner, cancelled)
            context = task20_context.RunContext.__new__(task20_context.RunContext)
            def check():
                if cancelled.is_set():
                    raise contracts.ContractError('Cancelled', '', 'fixture cancellation')
            context.check, context.exchange = check, lambda *_args, **_kwargs: channel
            context.state = task20_context.SealState.UNCHECKED
            context.native_clock = {'bootId': 'fixture-boot', 'timeNamespaceInode': 1234,
                                    'guestDeadline_s': time.monotonic() + 15}
            context.root_binding_hash, context.owner, context.sequence = '7' * 64, original_owner, 0
            context.original_raw = b'fixture request'
            context.job_path = Path(directory) / 'job.json'
            context.binding = {'approvalRef': 'approval'}
            context.value = {'outputArtifacts': [{'role': 'budget_policy', 'path': 'policy.json',
                                                   'sha256': '4' * 64}],
                'inputArtifacts': [{'id': 'binding', 'role': 'service_runtime_binding', 'sha256': '2' * 64},
                                   {'id': 'approval', 'sha256': '3' * 64}]}
            (Path(directory) / 'policy.json').write_bytes(contracts.encoded({'inputInventoryHash': '5' * 64}))
            context.configuration = SimpleNamespace(dependencies=[], clock_error_s=0)
            context.deadline = Deadline(time.monotonic() + 10, 0)
            context.cancel_deadline = None
            with self.assertRaises(contracts.ContractError) as caught:
                context.inspect_seal_authority()
            self.assertEqual(caught.exception.code, 'Cancelled')
            self.assertEqual([frame['action'] for frame in channel.frames], ['deadline_sample_request'])
            self.assertEqual(context.state, task20_context.SealState.INVALID)
            self.assertFalse(channel.finished)


@unittest.skipUnless(sys.platform == 'win32', 'requires the actual Windows retained-process handle')
class HandshakePipeTests(unittest.TestCase):
    def test_manager_sample_wait_observes_cancellation_from_real_pipe(self) -> None:
        with tempfile.TemporaryDirectory(prefix='task20-handshake-pipe-') as directory:
            root = Path(directory)
            ready = root / 'sample-request-received'
            original_owner, cancelled = owner(), threading.Event()
            writer = job.LogicalWriter(root / 'run', 1000000, 1000, original_owner.run_id,
                                       original_owner.generation, original_owner.nonce)
            logs = SharedLogs(writer, 200000)
            logs.allocate(150000)
            program = ("import pathlib,sys;sys.stdin.buffer.readline();"
                       "pathlib.Path(sys.argv[1]).touch();sys.stdin.buffer.read()")
            child = subprocess.Popen([sys.executable, '-I', '-S', '-B', '-c', program, str(ready)],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            channel = None
            try:
                started = time.monotonic()
                channel = OwnedExchange(child, Deadline(started + 10, 5), logs, 'control/private')
                context = manager_context(channel, original_owner, cancelled, started)
                def check():
                    if ready.exists():
                        cancelled.set()
                        raise contracts.ContractError('Cancelled', '', 'fixture cancellation')
                context.check = check
                with self.assertRaises(contracts.ContractError) as caught:
                    task20_dispatch.run_started(context)
                self.assertEqual(caught.exception.code, 'Cancelled')
                self.assertLess(time.monotonic() - started, 9)
                frames = (writer.root / 'control/private/stdin.raw').read_bytes().splitlines()
                self.assertEqual([contracts.strict_json(frame)['action'] for frame in frames],
                                 ['deadline_sample_request'])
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
