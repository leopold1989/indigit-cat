"""Non-root probe-pipe cancellation with simulated systemd ownership."""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job, task20_probe
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_io import bounded_launcher
from tools.cfd.task20_protocol import Deadline


PEER = """
import json, os, sys, time
owner, mode, marker = json.loads(sys.argv[1]), sys.argv[2], sys.argv[3]
if mode == 'silent':
    time.sleep(20)
else:
    hello = dict(event='HELLO', **owner, unitInvocationId='fixture-invocation',
                 pid=os.getpid(), startTicks=123, uid=61234, gid=61234)
    if mode == 'mismatched-hello':
        hello['unitInvocationId'] = 'another-invocation'
    print(json.dumps(hello), flush=True)
    ready = json.loads(sys.stdin.buffer.readline())
    assert ready['action'] == 'ownership_ready'
    open(marker, 'wb').close()
    if mode in ('exited-before-report', 'exited-stop-fails'):
        sys.exit(0)
    if mode in ('closed-streams', 'cleanup-cancel', 'cleanup-not-empty', 'cleanup-proven-cancel'):
        names = ('append-over-fsize', 'symlink', 'hardlink', 'fifo')
        report = dict(event='maintenance_probe', **owner,
                      denied=[dict(operation=name, errno=1) for name in names],
                      payloadBytes=65536, runtimeReady=False, solverLaunches=0)
        print(json.dumps(report), flush=True)
        if mode in ('cleanup-cancel', 'cleanup-not-empty', 'cleanup-proven-cancel'):
            sys.exit(0)
        os.close(1)
        os.close(2)
    time.sleep(20)
"""


@unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0,
                     'requires non-root Linux private pipes')
class ProbeLiveCancellationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix='task20-probe-cancel-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.request = {'jobId': str(uuid.uuid4()), 'runId': str(uuid.uuid4()),
                        'generation': 0, 'nonce': str(uuid.uuid4()),
                        'sourceRoot': str(self.root),
                        'dependencyInput': {'path': str(self.root / 'deps.json')}}
        self.owner = {key: self.request[key] for key in ('jobId', 'runId', 'generation', 'nonce')}
        self.writer = job.LogicalWriter(self.root / 'journal', 1_000_000, 10_000,
                                        self.request['runId'], 0, self.request['nonce'])
        self.logs = SharedLogs(self.writer, 200_000)
        self.logs.allocate(150_000)
        self.deadline = Deadline(time.monotonic() + 20, 0)
        self.bounds = {'budget': {'log_bytes': 200_000, 'cancelGrace_s': 5},
                       'f': 65536, 'd': 4096}
        self.facts = {'runId': self.request['runId'], 'nonce': self.request['nonce'],
                      'geometry': {'imageBytes': 65536, 'inodes': 16, 'blockBytes': 4096},
                      'storageRegistration': {'fixtureOnly': True}}
        self.program = str(Path(sys.executable).resolve())
        self.manifest = {'targetDependencies': [{'path': self.program, 'resolved': self.program,
                                                  'sha256': 'a' * 64}],
                         'source': [], 'resources': [],
                         'request': {'path': str(self.root / 'request.json'), 'sha256': 'b' * 64}}
        self.marker = self.root / 'ready-marker'
        self.children = []
        self.waits = []
        self.stops = []
        self.cancel = []
        self.cleanup_completed = False
        self.snapshot_passed = False

    def run_until_cancel(self, mode: str):
        argv = [self.program, '-I', '-S', '-B', '-u', '-c', PEER,
                json.dumps(self.owner), mode, str(self.marker)]
        started = []

        @contextmanager
        def capture(_argv, deadline, **kwargs):
            with bounded_launcher(argv, deadline, **kwargs) as child:
                self.children.append(child)
                original_wait = child.wait

                def wait(*args, **kwargs):
                    self.waits.append(True)
                    return original_wait(*args, **kwargs)

                child.wait = wait
                yield child

        def unit(_layout, deadline, **_kwargs):
            deadline.remaining(time.monotonic())
            return {'pid': self.children[-1].pid, 'startTicks': 123, 'uid': 61234, 'gid': 61234,
                    'unitInvocationId': 'fixture-invocation', 'bootId': 'fixture-boot',
                    'cgroupPath': '/fixture-only', 'cgroupInode': 123, 'unitName': 'fixture.service',
                    'sessionId': 12, 'pgid': 13, 'DynamicUser': 'yes',
                    'unitReadback': {'fixtureOnly': True}}

        def handover(_layout, _actual, deadline, **_kwargs):
            deadline.remaining(time.monotonic())
            return {'beforeOwner': 0, 'afterOwner': 61234, 'afterGid': 61234, 'afterMode': 0o700}

        def stop(_layout, _actual, deadline, **_kwargs):
            self.stops.append(deadline)
            if mode == 'exited-stop-fails':
                raise contracts.ContractError('RuntimeBlocked', '', 'fixture stop query failed')
            if self.children[-1].poll() is None:
                self.children[-1].terminate()
                self.children[-1].wait(timeout=2)
            return {'fixtureOnly': True, 'controlledEmpty': True}

        def cleanup(*_args, **_kwargs):
            self.assertIsNotNone(self.children[-1].returncode)
            if mode == 'cleanup-cancel':
                self.cancel.append(self.deadline.cancel(time.monotonic(), 5))
                raise contracts.ContractError('Cancelled', '', 'fixture cleanup cancellation')
            if mode == 'cleanup-proven-cancel':
                self.cleanup_completed = True
                return {'controlledEmpty': True}
            return {'controlledEmpty': False}

        def pulse():
            if mode == 'cancel-after-log-snapshot':
                if self.snapshot_passed:
                    self.cancel.append(self.deadline.cancel(time.monotonic(), 5))
                    raise contracts.ContractError('Cancelled', '', 'fixture cancellation after log snapshot')
                return
            if mode == 'cleanup-proven-cancel':
                if self.cleanup_completed:
                    self.cancel.append(self.deadline.cancel(time.monotonic(), 5))
                    raise contracts.ContractError('Cancelled', '', 'fixture post-cleanup cancellation')
                return
            if mode in ('exited-before-report', 'exited-stop-fails', 'mismatched-hello',
                        'cleanup-cancel', 'cleanup-not-empty'):
                return
            active = (bool(self.children) if mode == 'silent'
                      else bool(self.waits) if mode == 'closed-streams'
                      else self.marker.exists())
            if active and not started:
                started.append(time.monotonic())
            if started and time.monotonic() >= started[0] + .15:
                if not self.cancel:
                    self.cancel.append(self.deadline.cancel(time.monotonic(), 5))
                raise contracts.ContractError('Cancelled', '', 'fixture original cancellation')

        try:
            with ExitStack() as stack:
                if mode == 'cancel-after-log-snapshot':
                    original_snapshot = SharedLogs.snapshot

                    def snapshot(logs, **kwargs):
                        result = original_snapshot(logs, **kwargs)
                        self.snapshot_passed = True
                        return result

                    stack.enter_context(patch.object(SharedLogs, 'snapshot', snapshot))
                stack.enter_context(patch('tools.cfd.task20_preparation.derive_request', return_value=self.bounds))
                stack.enter_context(patch('tools.cfd.task20_preparation.host_path', side_effect=Path))
                stack.enter_context(patch('tools.cfd.task20_initialization._manager_scope'))
                stack.enter_context(patch('tools.cfd.task20_initialization.verify_target_dependencies'))
                stack.enter_context(patch('tools.cfd.task20_configuration.sandbox_argv', return_value=argv))
                stack.enter_context(patch('tools.cfd.task20_probe.bounded_launcher', side_effect=capture))
                stack.enter_context(patch('tools.cfd.task20_manager.unit_identity', side_effect=unit))
                stack.enter_context(patch('tools.cfd.task20_manager.handover_root', side_effect=handover))
                stack.enter_context(patch('tools.cfd.task20_execution.stop_original', side_effect=stop))
                if mode in ('cleanup-cancel', 'cleanup-not-empty', 'cleanup-proven-cancel'):
                    stack.enter_context(patch('tools.cfd.linux_job.inspect_native_cleanup', side_effect=cleanup))
                with self.assertRaises(contracts.ContractError) as caught:
                    task20_probe.run_probe(self.request, self.facts, self.writer, self.deadline,
                                           self.manifest, self.root / 'request.json',
                                           pulse=pulse, stop_deadline=lambda: self.cancel[0] if self.cancel else None)
            self.assertEqual(len(self.children), 1)
            self.assertIsNotNone(self.children[0].returncode)
            expected_cancels = 0 if mode in ('exited-before-report', 'exited-stop-fails',
                                             'mismatched-hello', 'cleanup-not-empty') else 1
            self.assertEqual(len(self.cancel), expected_cancels)
            self.assertFalse((self.writer.root / 'control' / 'maintenance-probe.json').exists())
            return caught.exception
        finally:
            for child in self.children:
                if child.poll() is None:
                    child.kill()
                child.wait(timeout=2)

    def test_cancel_after_log_snapshot_prevents_probe_input_and_ready(self) -> None:
        error = self.run_until_cancel('cancel-after-log-snapshot')
        self.assertEqual(error.code, 'Cancelled')
        self.assertFalse((self.writer.root / 'control' / 'probe.input').exists())
        self.assertFalse(self.marker.exists())
        self.assertEqual(len(self.stops), 1)

    def test_silent_hello_cancel_keeps_unbound_unit_unknown(self) -> None:
        error = self.run_until_cancel('silent')
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(error.__context__.code, 'Cancelled')
        self.assertEqual(self.stops, [])
        self.assertNotIn('control/maintenance-probe-owner.json', self.writer.paths)

    def test_waiting_for_report_uses_original_cancel_deadline_for_stop(self) -> None:
        error = self.run_until_cancel('report')
        self.assertEqual(error.code, 'Cancelled')
        self.assertEqual(self.stops, self.cancel)
        self.assertIn('control/maintenance-probe-owner.json', self.writer.paths)

    def test_cancel_after_pipe_eof_interrupts_launcher_wait(self) -> None:
        error = self.run_until_cancel('closed-streams')
        self.assertEqual(error.code, 'Cancelled')
        self.assertGreaterEqual(len(self.waits), 1)
        self.assertEqual(self.stops, self.cancel)
        self.assertIn('control/maintenance-probe-owner.json', self.writer.paths)

    def test_exited_launcher_still_requires_original_unit_stop(self) -> None:
        error = self.run_until_cancel('exited-before-report')
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(len(self.stops), 1)
        self.assertIn('control/maintenance-probe-owner.json', self.writer.paths)

    def test_failed_original_stop_is_reported_as_unresolved(self) -> None:
        error = self.run_until_cancel('exited-stop-fails')
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(error.__cause__.code, 'RuntimeBlocked')
        self.assertEqual(len(self.stops), 1)

    def test_mismatched_hello_never_stops_the_unbound_unit(self) -> None:
        error = self.run_until_cancel('mismatched-hello')
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(self.stops, [])
        self.assertNotIn('control/maintenance-probe-owner.json', self.writer.paths)

    def test_cancel_during_cleanup_stops_the_bound_original(self) -> None:
        error = self.run_until_cancel('cleanup-cancel')
        self.assertEqual(error.code, 'Cancelled')
        self.assertEqual(self.stops, self.cancel)

    def test_nonempty_cleanup_stops_the_bound_original(self) -> None:
        error = self.run_until_cancel('cleanup-not-empty')
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(len(self.stops), 1)

    def test_cancel_after_proven_cleanup_does_not_stop_again(self) -> None:
        error = self.run_until_cancel('cleanup-proven-cancel')
        self.assertEqual(error.code, 'Cancelled')
        self.assertTrue(self.cleanup_completed)
        self.assertEqual(self.stops, [])


if __name__ == '__main__':
    unittest.main()
