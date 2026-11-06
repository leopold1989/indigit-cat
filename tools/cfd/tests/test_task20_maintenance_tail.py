"""Ordinary Linux pipes exercise maintenance probe draining, not root authority."""
from __future__ import annotations

from contextlib import ExitStack
import os
from pathlib import PurePosixPath
import select
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from tools.cfd import contracts, task20_execution, task20_preparation
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_maintenance import Phase
from tools.cfd.task20_protocol import Deadline
from tools.cfd.tests.test_job_contract import preserved_root
from tools.cfd.tests.test_task20_maintenance import MaintenanceFixture


@unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0,
                     'requires an ordinary non-root Linux child and pipes')
class MaintenanceTailTests(unittest.TestCase):
    def test_tail_stderr_is_drained_before_wait(self) -> None:
        fixture, result = self._run_probe('stderr-tail')
        self.assertEqual(result['probe']['event'], 'maintenance_probe')
        expected = b'kernel-boundary peer stderr\n' + b'x' * 98304
        self.assertEqual((fixture.writer.root / 'control/probe.stderr').read_bytes(), expected)
        logs = SharedLogs(fixture.writer, fixture.bounds['budget']['log_bytes'])
        self.assertEqual(logs.charged['native'], len(expected))

    def test_partial_report_does_not_block_stderr(self) -> None:
        fixture, result = self._run_probe('partial-report')
        self.assertEqual(result['probe']['event'], 'maintenance_probe')
        self.assertEqual((fixture.writer.root / 'control/probe.stderr').read_bytes(), b'x' * 98304)

    def test_closed_stderr_is_not_reselected(self) -> None:
        fixture, result = self._run_probe('stderr-eof')
        self.assertEqual(result['probe']['event'], 'maintenance_probe')
        self.assertNotIn('control/probe.stderr', fixture.writer.paths)

    def test_output_after_report_cannot_create_probe_receipt(self) -> None:
        fixture, error = self._run_probe('extra-stdout', expected_error=True)
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        self.assertNotIn('control/maintenance-probe.json', fixture.writer.paths)
        self.assertEqual((fixture.writer.root / 'control/probe.unexpected.stdout').read_bytes(),
                         b'{"event":"unexpected"}\n')

    def test_delayed_output_after_report_is_rejected(self) -> None:
        fixture, error = self._run_probe('extra-stdout-delayed', expected_error=True)
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        self.assertNotIn('control/maintenance-probe.json', fixture.writer.paths)

    def test_partial_frame_eof_is_rejected(self) -> None:
        fixture, error = self._run_probe('partial-eof', expected_error=True)
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        self.assertNotIn('control/maintenance-probe.json', fixture.writer.paths)

    def test_bounded_report_and_oversized_frame(self) -> None:
        fixture, result = self._run_probe('bounded-report')
        self.assertEqual(len(result['probe']['padding']), 3000)
        fixture, error = self._run_probe('oversized-report', expected_error=True)
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        self.assertIn('overflow', error.reason)
        self.assertNotIn('control/maintenance-probe.json', fixture.writer.paths)

    def test_malformed_report_leaves_original_owner(self) -> None:
        for mode in ('denied-not-array', 'denied-malformed', 'boolean-solver', 'float-payload'):
            with self.subTest(mode=mode):
                fixture, error = self._run_probe(mode, expected_error=True)
                self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
                self.assertIn('control/maintenance-probe-owner.json', fixture.writer.paths)
                self.assertNotIn('control/maintenance-probe.json', fixture.writer.paths)

    def test_failed_stop_uses_one_shorter_deadline(self) -> None:
        fixture, error = self._run_probe('extra-stdout-still-running', expected_error=True)
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        self.assertIn('stop deadline', error.reason)
        self.assertNotIn('control/maintenance-probe.json', fixture.writer.paths)

    def test_launcher_timeout_is_a_contract_error(self) -> None:
        fixture, error = self._run_probe('closed-stream-hang', expected_error=True)
        self.assertEqual(error.code, 'BlockBudgetExceeded')
        self.assertNotIn('control/maintenance-probe.json', fixture.writer.paths)

    def test_wait_timeout_keeps_explicit_diagnostic(self) -> None:
        fixture, error = self._run_probe('wait-timeout', expected_error=True)
        self.assertEqual(error.code, 'BlockBudgetExceeded')
        self.assertIn('Probe launcher exceeded', error.reason)
        self.assertIsInstance(error.__cause__, subprocess.TimeoutExpired)
        self.assertIn('control/maintenance-probe-owner.json', fixture.writer.paths)

    def test_tail_over_budget_cannot_create_probe_receipt(self) -> None:
        fixture, error = self._run_probe('stderr-tail', expected_error=True, reserve=50000)
        self.assertEqual(error.code, 'LogBudgetExceeded')
        self.assertNotIn('control/maintenance-probe.json', fixture.writer.paths)

    def _run_probe(self, mode: str, *, expected_error: bool = False, reserve: int | None = None):
        mapping = ExitStack()
        self.addCleanup(mapping.close)
        # Preparation accepts Windows roots; this fixture maps its roots to Linux.
        mapping.enter_context(patch.object(task20_preparation, 'PureWindowsPath', PurePosixPath))
        mapping.enter_context(patch.object(task20_preparation, 'linux_path', side_effect=lambda path: path))
        fixture = MaintenanceFixture(preserved_root(self._testMethodName))
        fixture.peer_mode = mode
        real_select, real_read, real_wait = select.select, os.read, subprocess.Popen.wait
        stderr_eof = False
        wait_injected = False

        def read(fd, count):
            nonlocal stderr_eof
            data = real_read(fd, count)
            if fixture.children and fd == fixture.children[-1].stderr.fileno() and not data:
                stderr_eof = True
            return data

        def select_owned(reads, writes, errors, timeout):
            if (mode == 'stderr-eof' and stderr_eof and fixture.children
                    and fixture.children[-1].stderr.fileno() in reads):
                raise AssertionError('closed stderr was selected again')
            return real_select(reads, writes, errors, timeout)

        def stop_owned(*_args, **_kwargs):
            child = fixture.children[-1]
            if mode != 'extra-stdout-still-running' and child.poll() is None:
                child.terminate()
            return {'fixtureOnly': True}

        def wait(child, *args, **kwargs):
            nonlocal wait_injected
            if (mode == 'wait-timeout' and fixture.children and child is fixture.children[-1]
                    and not wait_injected):
                wait_injected = True
                raise subprocess.TimeoutExpired(child.args, kwargs.get('timeout'))
            return real_wait(child, *args, **kwargs)

        with fixture.boundaries():
            session = fixture.open()
            session.dispatch('initialize')
            if reserve is not None:
                logs = SharedLogs(fixture.writer, fixture.bounds['budget']['log_bytes'])
                logs.append('native', 'control/prior-native.raw',
                            b'z' * (fixture.bounds['nativeLog_bytes'] - reserve))
            deadline = Deadline(time.monotonic() + (20 if mode == 'extra-stdout-still-running' else 7), 0)
            session.deadline = deadline
            started = time.monotonic()
            with patch('select.select', side_effect=select_owned), patch('os.read', side_effect=read), \
                    patch.object(task20_execution, 'stop_original', side_effect=stop_owned), \
                    patch.object(subprocess.Popen, 'wait', wait):
                if expected_error:
                    with self.assertRaises(contracts.ContractError) as caught:
                        session.dispatch('probe')
                    result = caught.exception
                    self.assertEqual(session.phase, Phase.UNKNOWN)
                    if mode != 'closed-stream-hang':
                        self.assertIsNotNone(session.native)
                else:
                    result = session.dispatch('probe')['result']
                    self.assertEqual(session.phase, Phase.PROBED)
            if mode == 'extra-stdout-still-running':
                self.assertLess(time.monotonic() - started, 9.5)
        self.assertTrue(fixture.children)
        self.assertIsNotNone(fixture.children[-1].returncode)
        return fixture, result


if __name__ == '__main__':
    unittest.main()
