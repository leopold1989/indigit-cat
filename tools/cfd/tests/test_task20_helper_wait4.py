"""Finite maintenance-helper accounting with real non-root Linux children."""
from __future__ import annotations

from contextlib import contextmanager
import os
from pathlib import Path
import signal
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job, task20_initialization
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_io import bounded_launcher
from tools.cfd.task20_protocol import Deadline, TighteningDeadline
from tools.cfd.task20_wait4 import DirectChildWait4


@unittest.skipUnless(sys.platform == 'linux' and os.geteuid() != 0,
                     'requires non-root Linux wait4 and pidfd')
class MaintenanceHelperWait4Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix='task20-helper-wait4-')
        self.addCleanup(self.temporary.cleanup)
        root = Path(self.temporary.name) / 'journal'
        self.writer = job.LogicalWriter(root, 1_000_000, 10_000, str(uuid.uuid4()),
                                        0, str(uuid.uuid4()))
        self.logs = SharedLogs(self.writer, 200_000)
        self.logs.allocate(150_000)
        self.program_path = str(Path(sys.executable).resolve())
        resolved, count, sha = task20_initialization.target_file(self.program_path)
        self.program = {'path': self.program_path, 'resolved': resolved, 'bytes': count, 'sha256': sha}
        self.deadline = Deadline(time.monotonic() + 10, 0)

    def run_helper(self, code: str) -> bytes:
        return task20_initialization.run_helper(
            [self.program_path, '-I', '-S', '-B', '-u', '-c', code],
            self.logs, self.deadline, program=self.program,
        )

    def events(self) -> list[dict]:
        path = self.writer.root / 'control' / 'helper-events.jsonl'
        if not path.exists():
            return []
        return [contracts.strict_json(line) for line in path.read_bytes().splitlines()]

    def invoke_cancelled_helper(self, code: str, trigger, *, grace: float = 3,
                                on_cleanup=None):
        cancellations = []
        cleanup = []

        def pulse():
            if not cancellations and trigger():
                cancellations.append(self.deadline.cancel(time.monotonic(), grace))
                raise contracts.ContractError('Cancelled', '', 'fixture original cancellation')

        def begin_cleanup():
            cleanup.append(True)
            if on_cleanup is not None:
                on_cleanup(cancellations)

        argv = [self.program_path, '-I', '-S', '-B', '-u', '-c', code]
        with self.assertRaises(contracts.ContractError) as caught:
            task20_initialization.run_helper(
                argv, self.logs, self.deadline, program=self.program, pulse=pulse,
                stop_deadline=lambda: cancellations[0] if cancellations else None,
                cancel_cleanup=begin_cleanup,
            )
        return caught.exception, cancellations, cleanup

    def invoke_inspector_direct_cancel(self, stop_factory, *, before_cancel=None,
                                       code='import time; time.sleep(10)', deadline=None):
        spawned, stops = [], []
        deadline = deadline or self.deadline

        @contextmanager
        def capture(argv, deadline, **kwargs):
            with bounded_launcher(argv, deadline, **kwargs) as child:
                spawned.append(child)
                yield child

        def pulse():
            if self.events() and not stops:
                if before_cancel is not None:
                    before_cancel()
                stops.append(stop_factory())
                raise contracts.ContractError('Cancelled', '', 'fixture original cancellation')

        argv = [self.program_path, '-I', '-S', '-B', '-u', '-c', code]
        try:
            with patch.object(task20_initialization, 'bounded_launcher', capture):
                with self.assertRaises(contracts.ContractError) as caught:
                    task20_initialization.run_helper(
                        argv, self.logs, deadline, program=self.program, pulse=pulse,
                        stop_deadline=lambda: stops[0] if stops else None,
                        stop_direct_on_cancel=True,
                    )
            return caught.exception, stops
        finally:
            for child in spawned:
                if child.poll() is None:
                    child.kill()
                child.wait(timeout=2)

    def test_real_helper_persists_identity_bound_final_wait4_with_existing_charges(self) -> None:
        code = ("import sys,time; time.sleep(.15); "
                "start=time.process_time(); "
                "exec('while time.process_time()-start<0.03:\\n pass'); "
                "print('out',flush=True); print('err',file=sys.stderr,flush=True)")
        self.assertEqual(self.run_helper(code), b'out\n')
        created, exited = self.events()
        self.assertEqual((created['event'], exited['event']), ('created', 'exited'))
        observed = exited['wait4']
        self.assertEqual(exited['exit'], 0)
        self.assertEqual(observed['exit'], 0)
        for key in ('pid', 'startTicks', 'bootId', 'cgroupPath', 'cgroupInode'):
            self.assertEqual(observed[key], created[key])
        self.assertEqual(observed['parentPid'], os.getpid())
        self.assertEqual(observed['uid'], os.geteuid())
        self.assertEqual(observed['executableSha256'], self.program['sha256'])
        self.assertEqual(observed['cpuScope'], 'child-and-waited-descendants')
        self.assertEqual(observed['executableScope'], 'sampled-at-bind')
        self.assertEqual(observed['cgroupScope'], 'sampled-at-bind')
        self.assertGreater(observed['total_s'], 0)
        self.assertEqual(observed['total_s'], observed['user_s'] + observed['system_s'])
        self.assertEqual((self.writer.root / 'control' / 'initialization.stdout').read_bytes(), b'out\n')
        self.assertEqual((self.writer.root / 'control' / 'initialization.stderr').read_bytes(), b'err\n')
        charged = sum((self.writer.root / 'control' / name).stat().st_size for name in
                      ('helper-events.jsonl', 'initialization.stdout', 'initialization.stderr'))
        self.assertEqual(self.logs.charged['manager'], charged)

    def test_nonzero_helper_records_its_actual_exit_without_success(self) -> None:
        with self.assertRaises(contracts.ContractError) as caught:
            self.run_helper('import sys,time; time.sleep(.15); sys.exit(7)')
        self.assertEqual(caught.exception.code, 'RuntimeBlocked')
        created, exited = self.events()
        self.assertEqual(exited['exit'], 7)
        self.assertEqual(exited['wait4']['exit'], 7)
        self.assertEqual(exited['wait4']['pid'], created['pid'])

    def test_both_full_streams_are_drained_and_charged_without_deadlock(self) -> None:
        code = ("import sys,time; time.sleep(.15); "
                "sys.stdout.buffer.write(b'o'*32768); sys.stdout.flush(); "
                "sys.stderr.buffer.write(b'e'*32768); sys.stderr.flush()")
        self.assertEqual(self.run_helper(code), b'o' * 32768)
        self.assertEqual((self.writer.root / 'control' / 'initialization.stderr').read_bytes(),
                         b'e' * 32768)
        self.assertEqual(self.events()[-1]['wait4']['exit'], 0)
        self.assertEqual(self.logs.charged['manager'],
                         sum((self.writer.root / 'control' / name).stat().st_size for name in
                             ('helper-events.jsonl', 'initialization.stdout', 'initialization.stderr')))

    def test_slow_first_stream_cannot_commit_other_ready_stream_after_deadline(self) -> None:
        self.deadline = Deadline(time.monotonic() + 2, 0)
        original_launch = bounded_launcher
        original_select = task20_initialization.select.select
        original_append = self.logs.append
        spawned = []
        written = []

        @contextmanager
        def capture(argv, deadline, **kwargs):
            with original_launch(argv, deadline, **kwargs) as child:
                spawned.append(child)
                yield child

        def both_ready(reads, writes, errors, timeout):
            if len(reads) == 2 and not writes and not errors:
                end = time.monotonic() + timeout
                while True:
                    ready = original_select(reads, writes, errors, max(0, end - time.monotonic()))
                    if len(ready[0]) == 2 or time.monotonic() >= end:
                        return ready
            return original_select(reads, writes, errors, timeout)

        def delayed_append(stream, target, raw, **kwargs):
            original_append(stream, target, raw, **kwargs)
            if target in ('control/initialization.stdout', 'control/initialization.stderr'):
                written.append(target)
                if len(written) == 1:
                    time.sleep(max(0, self.deadline.end - time.monotonic()) + .02)

        try:
            with patch.object(task20_initialization, 'bounded_launcher', capture), \
                    patch.object(task20_initialization.select, 'select', side_effect=both_ready), \
                    patch.object(self.logs, 'append', side_effect=delayed_append):
                with self.assertRaises(contracts.ContractError):
                    self.run_helper("import os,time; time.sleep(.15); "
                                    "os.write(1,b'out'); os.write(2,b'err'); time.sleep(10)")
            self.assertEqual(len(written), 1)
            other = ({'control/initialization.stdout', 'control/initialization.stderr'} - set(written)).pop()
            self.assertNotIn(other, self.writer.paths)
            self.assertEqual([row['event'] for row in self.events()], ['created'])
        finally:
            for child in spawned:
                if child.poll() is None:
                    child.kill()
                child.wait(timeout=2)

    def test_expired_precharge_retains_charge_without_writing_stream(self) -> None:
        self.deadline = Deadline(time.monotonic() + 2, 0)
        original_launch = bounded_launcher
        original_event = self.logs._event
        spawned = []

        @contextmanager
        def capture(argv, deadline, **kwargs):
            with original_launch(argv, deadline, **kwargs) as child:
                spawned.append(child)
                yield child

        def delayed_charge(kind, stream, count, *, deadline=None):
            original_event(kind, stream, count, deadline=deadline)
            if kind == 'charge' and stream == 'manager' and count == 3:
                time.sleep(max(0, self.deadline.end - time.monotonic()) + .02)

        try:
            with patch.object(task20_initialization, 'bounded_launcher', capture), \
                    patch.object(self.logs, '_event', side_effect=delayed_charge):
                with self.assertRaises(contracts.ContractError):
                    self.run_helper("import os,time; time.sleep(.15); "
                                    "os.write(1,b'out'); time.sleep(10)")
            self.assertNotIn('control/initialization.stdout', self.writer.paths)
            self.assertEqual(self.logs.charged['manager'],
                             self.writer.paths['control/helper-events.jsonl'][0] + 3)
            self.assertEqual([row['event'] for row in self.events()], ['created'])
        finally:
            for child in spawned:
                if child.poll() is None:
                    child.kill()
                child.wait(timeout=2)

    def test_running_helper_observes_cancel_without_waiting_for_pipe_output(self) -> None:
        original_launch = bounded_launcher
        spawned = []
        cancel = []
        started = []

        @contextmanager
        def capture(argv, deadline, **kwargs):
            with original_launch(argv, deadline, **kwargs) as child:
                spawned.append(child)
                yield child

        def pulse():
            if self.events() and not started:
                started.append(time.monotonic())
            if started and time.monotonic() >= started[0] + .3:
                if not cancel:
                    cancel.append(self.deadline.cancel(time.monotonic(), 1))
                raise contracts.ContractError('Cancelled', '', 'fixture original cancellation')

        argv = [self.program_path, '-I', '-S', '-B', '-u', '-c', 'import time; time.sleep(10)']
        try:
            with patch.object(task20_initialization, 'bounded_launcher', capture):
                with self.assertRaises(contracts.ContractError) as caught:
                    task20_initialization.run_helper(
                        argv, self.logs, self.deadline, program=self.program,
                        pulse=pulse, stop_deadline=lambda: cancel[0] if cancel else None,
                    )
            self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
            self.assertEqual(caught.exception.__context__.code, 'Cancelled')
            self.assertEqual(len(cancel), 1)
            self.assertLessEqual(cancel[0].end, started[0] + 1.5)
            self.assertIsNotNone(spawned[0].returncode)
            self.assertEqual([row['event'] for row in self.events()], ['created'])
        finally:
            for child in spawned:
                if child.poll() is None:
                    child.kill()
                child.wait(timeout=2)

    def test_inspector_cancel_reaps_only_direct_child_without_committing_unknown_accounting(self) -> None:
        original_poll = DirectChildWait4.poll
        receipts = []

        def record_poll(observation):
            result = original_poll(observation)
            if result is not None:
                receipts.append(observation.receipt())
            return result

        with patch.object(DirectChildWait4, 'poll', record_poll):
            error, stops = self.invoke_inspector_direct_cancel(
                lambda: self.deadline.cancel(time.monotonic(), 2))
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(len(stops), 1)
        self.assertTrue(receipts)
        self.assertEqual(receipts[-1]['pid'], self.events()[0]['pid'])
        self.assertEqual(receipts[-1]['exit'], -signal.SIGKILL)
        self.assertEqual([event['event'] for event in self.events()], ['created'])

    def test_inspector_cancel_without_original_cutoff_never_signals_via_pidfd(self) -> None:
        with patch.object(DirectChildWait4, 'signal_owned') as send:
            error, stops = self.invoke_inspector_direct_cancel(lambda: None)
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(stops, [None])
        send.assert_not_called()
        self.assertEqual([event['event'] for event in self.events()], ['created'])

    def test_inspector_cancel_after_cutoff_never_signals_via_pidfd(self) -> None:
        with patch.object(DirectChildWait4, 'signal_owned') as send:
            error, _ = self.invoke_inspector_direct_cancel(
                lambda: Deadline(time.monotonic() - .1, 0))
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        send.assert_not_called()
        self.assertEqual([event['event'] for event in self.events()], ['created'])

    def test_inspector_cancel_signal_failure_never_commits_exit(self) -> None:
        with patch.object(DirectChildWait4, 'signal_owned', side_effect=OSError('fixture signal failure')) as send:
            error, _ = self.invoke_inspector_direct_cancel(
                lambda: self.deadline.cancel(time.monotonic(), 2))
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        send.assert_called_once()
        self.assertEqual([event['event'] for event in self.events()], ['created'])

    def test_inspector_cancel_tightened_during_signal_prevents_late_pidfd_send(self) -> None:
        original_signal = DirectChildWait4.signal_owned
        guard = TighteningDeadline(self.deadline)
        earlier = Deadline(time.monotonic() + 2, 0)

        def send(observation, signum, cutoff):
            guard.shorten(Deadline(time.monotonic() - .1, 0))
            return original_signal(observation, signum, cutoff)

        with patch.object(DirectChildWait4, 'signal_owned', send), \
                patch.object(signal, 'pidfd_send_signal') as pidfd_send:
            error, _ = self.invoke_inspector_direct_cancel(lambda: earlier, deadline=guard)
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        pidfd_send.assert_not_called()
        self.assertEqual([event['event'] for event in self.events()], ['created'])

    def test_inspector_cancel_wait_failure_never_commits_exit(self) -> None:
        original_signal, original_poll = DirectChildWait4.signal_owned, DirectChildWait4.poll
        signalled = []

        def send(observation, signum, cutoff):
            result = original_signal(observation, signum, cutoff)
            signalled.append(result)
            return result

        def poll(observation):
            if signalled:
                raise OSError('fixture wait4 failure')
            return original_poll(observation)

        with patch.object(DirectChildWait4, 'signal_owned', send), \
                patch.object(DirectChildWait4, 'poll', poll):
            error, _ = self.invoke_inspector_direct_cancel(
                lambda: self.deadline.cancel(time.monotonic(), 2))
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(signalled, [True])
        self.assertEqual([event['event'] for event in self.events()], ['created'])

    def test_inspector_cancel_reaps_a_child_that_already_exited_without_signalling(self) -> None:
        original_signal = DirectChildWait4.signal_owned
        signalled = []

        def send(observation, signum, cutoff):
            result = original_signal(observation, signum, cutoff)
            signalled.append(result)
            return result

        with patch.object(DirectChildWait4, 'signal_owned', send):
            error, _ = self.invoke_inspector_direct_cancel(
                lambda: self.deadline.cancel(time.monotonic(), 2),
                before_cancel=lambda: time.sleep(.8), code='import time; time.sleep(.3)')
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(signalled, [False])
        self.assertEqual([event['event'] for event in self.events()], ['created'])

    def test_cancel_drains_both_streams_and_commits_direct_child_wait4(self) -> None:
        code = ("import os,signal,sys,time\n"
                "def stop(*_):\n"
                " os.write(1,b'-after'); os.write(2,b'-after'); sys.exit(0)\n"
                "signal.signal(signal.SIGTERM,stop)\n"
                "os.write(1,b'out'); os.write(2,b'err')\n"
                "while True: time.sleep(.05)\n")
        error, cancellations, cleanup = self.invoke_cancelled_helper(
            code, lambda: all('control/initialization.' + name in self.writer.paths
                              for name in ('stdout', 'stderr')))
        self.assertEqual(error.code, 'Cancelled',
                         f'{error}; cleanup cause: {error.__cause__!r}')
        self.assertEqual(len(cancellations), 1)
        self.assertEqual(cleanup, [True])
        self.assertEqual((self.writer.root / 'control' / 'initialization.stdout').read_bytes(), b'out-after')
        self.assertEqual((self.writer.root / 'control' / 'initialization.stderr').read_bytes(), b'err-after')
        created, exited = self.events()
        self.assertEqual((created['event'], exited['event']), ('created', 'exited'))
        self.assertEqual(exited['wait4']['pid'], created['pid'])
        self.assertEqual(exited['wait4']['exit'], 0)
        self.assertEqual(self.logs.charged['manager'],
                         sum((self.writer.root / 'control' / name).stat().st_size for name in
                             ('helper-events.jsonl', 'initialization.stdout', 'initialization.stderr')))

    def test_cancel_escalates_to_pidfd_kill_and_records_actual_wait4(self) -> None:
        code = ("import os,signal,time\n"
                "signal.signal(signal.SIGTERM,signal.SIG_IGN)\n"
                "os.write(1,b'ready')\n"
                "while True: time.sleep(.05)\n")
        error, cancellations, cleanup = self.invoke_cancelled_helper(
            code, lambda: 'control/initialization.stdout' in self.writer.paths)
        self.assertEqual(error.code, 'Cancelled')
        self.assertEqual(len(cancellations), 1)
        self.assertEqual(cleanup, [True])
        created, exited = self.events()
        self.assertEqual(exited['wait4']['pid'], created['pid'])
        self.assertEqual(exited['exit'], -signal.SIGKILL)
        self.assertEqual(exited['wait4']['exit'], -signal.SIGKILL)
        self.assertEqual((self.writer.root / 'control' / 'initialization.stdout').read_bytes(), b'ready')

    def test_cancel_after_pipe_read_records_pending_bytes_exactly_once(self) -> None:
        original_launch, original_read = bounded_launcher, os.read
        stdout_fd, read_pending = [], []

        @contextmanager
        def capture(argv, deadline, **kwargs):
            with original_launch(argv, deadline, **kwargs) as child:
                stdout_fd.append(child.stdout.fileno())
                yield child

        def read(fd, count):
            raw = original_read(fd, count)
            if stdout_fd and fd == stdout_fd[0] and raw:
                read_pending.append(raw)
            return raw

        code = "import os,time; os.write(1,b'pending'); time.sleep(10)"
        with patch.object(task20_initialization, 'bounded_launcher', capture), \
                patch.object(task20_initialization.os, 'read', side_effect=read):
            error, _, cleanup = self.invoke_cancelled_helper(code, lambda: bool(read_pending))
        self.assertEqual(error.code, 'Cancelled')
        self.assertEqual(cleanup, [True])
        self.assertEqual(read_pending, [b'pending'])
        self.assertEqual((self.writer.root / 'control' / 'initialization.stdout').read_bytes(), b'pending')
        self.assertEqual([event['event'] for event in self.events()], ['created', 'exited'])

    def test_cancel_after_committed_append_does_not_duplicate_bytes(self) -> None:
        original_append = self.logs.append
        committed = []

        def append(stream, target, raw, **kwargs):
            original_append(stream, target, raw, **kwargs)
            if target == 'control/initialization.stdout':
                committed.append(raw)

        code = "import os,time; os.write(1,b'committed'); time.sleep(10)"
        with patch.object(self.logs, 'append', side_effect=append):
            error, _, cleanup = self.invoke_cancelled_helper(code, lambda: bool(committed))
        self.assertEqual(error.code, 'Cancelled')
        self.assertEqual(cleanup, [True])
        self.assertEqual(committed, [b'committed'])
        self.assertEqual((self.writer.root / 'control' / 'initialization.stdout').read_bytes(), b'committed')
        self.assertEqual([event['event'] for event in self.events()], ['created', 'exited'])

    def test_cancel_during_unresolved_append_never_retries_or_creates_wait4_event(self) -> None:
        original_append = self.logs.append
        cancellations, cleanup, attempts = [], [], []

        def append(stream, target, raw, **kwargs):
            if target == 'control/initialization.stdout':
                attempts.append(raw)
                original_append(stream, target, raw, **kwargs)
                cancellations.append(self.deadline.cancel(time.monotonic(), 2))
                raise contracts.ContractError('Cancelled', '', 'fixture interrupted append')
            original_append(stream, target, raw, **kwargs)

        argv = [self.program_path, '-I', '-S', '-B', '-u', '-c',
                "import os,time; os.write(1,b'partial'); time.sleep(10)"]
        with patch.object(self.logs, 'append', side_effect=append):
            with self.assertRaises(contracts.ContractError) as caught:
                task20_initialization.run_helper(
                    argv, self.logs, self.deadline, program=self.program,
                    stop_deadline=lambda: cancellations[0] if cancellations else None,
                    cancel_cleanup=lambda: cleanup.append(True),
                )
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(attempts, [b'partial'])
        self.assertEqual(cleanup, [])
        self.assertEqual((self.writer.root / 'control' / 'initialization.stdout').read_bytes(), b'partial')
        self.assertEqual([event['event'] for event in self.events()], ['created'])

    def test_undrained_pipe_cannot_publish_wait4_or_claim_cleanup(self) -> None:
        original_select = task20_initialization.select.select
        in_cleanup = []

        def select(reads, writes, errors, timeout):
            if in_cleanup and reads and not writes and not errors:
                time.sleep(min(timeout, .01))
                return [], [], []
            return original_select(reads, writes, errors, timeout)

        with patch.object(task20_initialization.select, 'select', side_effect=select):
            error, _, cleanup = self.invoke_cancelled_helper(
                'import time; time.sleep(10)', lambda: bool(self.events()), grace=.7,
                on_cleanup=lambda _cancellations: in_cleanup.append(True))
        self.assertEqual(error.code, 'OwnershipOrRecoveryUnknown')
        self.assertIsInstance(error.__cause__, contracts.ContractError)
        self.assertEqual(error.__cause__.code, 'BlockBudgetExceeded')
        self.assertEqual(cleanup, [True])
        self.assertEqual([event['event'] for event in self.events()], ['created'])

    def test_running_helper_observes_cancel_while_waiting_after_both_pipe_eof(self) -> None:
        original_launch = bounded_launcher
        original_read = task20_initialization.os.read
        spawned = []
        cancel = []
        pipe_fds = []
        eof = set()
        polls = []
        original_poll = DirectChildWait4.poll

        @contextmanager
        def capture(argv, deadline, **kwargs):
            with original_launch(argv, deadline, **kwargs) as child:
                spawned.append(child)
                pipe_fds.extend((child.stdout.fileno(), child.stderr.fileno()))
                yield child

        def read(fd, count):
            raw = original_read(fd, count)
            if fd in pipe_fds and not raw:
                eof.add(fd)
            return raw

        def pulse():
            if polls:
                if not cancel:
                    cancel.append(self.deadline.cancel(time.monotonic(), 1))
                raise contracts.ContractError('Cancelled', '', 'fixture original cancellation')

        def poll(observation):
            self.assertEqual(len(eof), 2)
            polls.append(time.monotonic())
            return original_poll(observation)

        argv = [self.program_path, '-I', '-S', '-B', '-u', '-c',
                'import os,time; time.sleep(.15); os.close(1); os.close(2); time.sleep(10)']
        try:
            with patch.object(task20_initialization, 'bounded_launcher', capture), \
                    patch.object(task20_initialization.os, 'read', side_effect=read), \
                    patch.object(DirectChildWait4, 'poll', poll):
                with self.assertRaises(contracts.ContractError) as caught:
                    task20_initialization.run_helper(
                        argv, self.logs, self.deadline, program=self.program,
                        pulse=pulse, stop_deadline=lambda: cancel[0] if cancel else None,
                    )
            self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
            self.assertEqual(caught.exception.__context__.code, 'Cancelled')
            self.assertEqual(len(cancel), 1)
            self.assertEqual(len(eof), 2)
            self.assertEqual(len(polls), 1)
            self.assertIsNotNone(spawned[0].returncode)
            self.assertEqual([row['event'] for row in self.events()], ['created'])
        finally:
            for child in spawned:
                if child.poll() is None:
                    child.kill()
                child.wait(timeout=2)

    def test_excess_stream_is_not_a_success_or_a_final_receipt(self) -> None:
        original_launch = bounded_launcher
        spawned = []

        @contextmanager
        def capture(argv, deadline, **kwargs):
            with original_launch(argv, deadline, **kwargs) as child:
                spawned.append(child)
                yield child

        with patch.object(task20_initialization, 'bounded_launcher', capture):
            with self.assertRaises(contracts.ContractError) as caught:
                self.run_helper("import os,time; time.sleep(.15); os.write(1,b'x'*32769); time.sleep(5)")
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(caught.exception.__context__.code, 'LogBudgetExceeded')
        self.assertIsNotNone(spawned[0].returncode)
        self.assertFalse(any(row['event'] == 'exited' for row in self.events()))
        self.assertLessEqual(self.logs.charged['manager'], self.logs.capacities['manager'])

    def test_wait4_event_must_fit_the_original_manager_grant(self) -> None:
        code = 'import time; time.sleep(.15)'
        self.assertEqual(self.run_helper(code), b'')
        first, second = (self.writer.root / 'control' / 'helper-events.jsonl').read_bytes().splitlines(keepends=True)
        capacity = len(first) + len(second) // 2
        root = Path(self.temporary.name) / 'smaller-journal'
        self.writer = job.LogicalWriter(root, 1_000_000, 10_000, str(uuid.uuid4()),
                                        0, str(uuid.uuid4()))
        self.logs = SharedLogs(self.writer, 200_000)
        self.logs.allocate(capacity)
        with self.assertRaises(contracts.ContractError) as caught:
            self.run_helper(code)
        self.assertEqual(caught.exception.code, 'LogBudgetExceeded')
        self.assertEqual([row['event'] for row in self.events()], ['created'])
        self.assertLessEqual(self.logs.charged['manager'], capacity)

    def test_pinned_helper_rechecks_inventory_before_launch(self) -> None:
        inventory = Path(self.temporary.name) / 'dependencies.json'
        raw = contracts.encoded([self.program])
        inventory.write_bytes(raw)
        request = {'dependencyInput': {'path': str(inventory), 'sha256': contracts.digest(raw)}}
        argv = [self.program_path, '-I', '-S', '-B', '-u', '-c',
                "import time; time.sleep(.15); print('pinned')"]
        result = task20_initialization.run_pinned_helper(request, argv, self.logs, self.deadline)
        self.assertEqual(result, b'pinned\n')
        self.assertEqual(self.events()[-1]['wait4']['executableSha256'], self.program['sha256'])
        inventory.write_bytes(b'changed')
        with patch.object(task20_initialization, 'bounded_launcher',
                          side_effect=AssertionError('unverified process launched')):
            with self.assertRaises(contracts.ContractError) as caught:
                task20_initialization.run_pinned_helper(request, argv, self.logs, self.deadline)
        self.assertEqual(caught.exception.code, 'HashMismatch')
        self.assertEqual([row['event'] for row in self.events()], ['created', 'exited'])

    def test_expired_prelaunch_verification_cannot_start_a_child(self) -> None:
        self.deadline = Deadline(time.monotonic() + 2, 0)
        original_verify = task20_initialization.verify_target_dependencies

        def verify_then_expire(dependencies, deadline):
            original_verify(dependencies, deadline)
            time.sleep(max(0, deadline.end - time.monotonic()) + .02)

        with patch.object(task20_initialization, 'verify_target_dependencies', verify_then_expire), \
                patch.object(task20_initialization, 'bounded_launcher',
                             side_effect=AssertionError('late process launched')):
            with self.assertRaises(contracts.ContractError) as caught:
                self.run_helper('pass')
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(self.events(), [])

    def test_external_reap_cannot_create_a_success_receipt(self) -> None:
        class StolenWait4(DirectChildWait4):
            def wait(self, timeout: float) -> int:
                os.wait4(self.child.pid, 0)
                return super().wait(timeout)

        with patch.object(task20_initialization, 'DirectChildWait4', StolenWait4):
            with self.assertRaises(contracts.ContractError) as caught:
                self.run_helper('import time; time.sleep(.15)')
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual([row['event'] for row in self.events()], ['created'])

    def test_slow_final_event_cannot_report_success_after_original_deadline(self) -> None:
        self.deadline = Deadline(time.monotonic() + 4, 0)
        original_append = self.logs.append

        def delayed_append(stream: str, target: str, raw: bytes, **kwargs) -> None:
            original_append(stream, target, raw, **kwargs)
            if target == 'control/helper-events.jsonl' and contracts.strict_json(raw)['event'] == 'exited':
                time.sleep(max(0, self.deadline.end - time.monotonic()) + .02)

        with patch.object(self.logs, 'append', side_effect=delayed_append):
            with self.assertRaises(contracts.ContractError) as caught:
                self.run_helper('import time; time.sleep(.15)')
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(self.events()[-1]['wait4']['exit'], 0)

    @unittest.skipUnless(Path('/usr/bin/systemctl').is_file() and Path('/run/systemd/system').is_dir(),
                         'requires a running systemd and its client')
    def test_real_short_systemctl_clients_are_accounted_when_binding_succeeds(self) -> None:
        self.deadline = Deadline(time.monotonic() + 30, 0)
        path = '/usr/bin/systemctl'
        resolved, count, sha = task20_initialization.target_file(path)
        program = {'path': path, 'resolved': resolved, 'bytes': count, 'sha256': sha}
        argv = [path, 'show', 'systemd-journald.service', '--property=Id', '--property=ActiveState']
        for _ in range(10):
            output = task20_initialization.run_helper(argv, self.logs, self.deadline, program=program)
            self.assertIn(b'Id=systemd-journald.service\n', output)
            self.assertIn(b'ActiveState=', output)
        events = self.events()
        self.assertEqual(len(events), 20)
        for created, exited in zip(events[::2], events[1::2], strict=True):
            self.assertEqual(exited['wait4']['pid'], created['pid'])
            self.assertEqual(exited['wait4']['executableSha256'], sha)
            self.assertEqual(exited['wait4']['exit'], 0)

    @unittest.skipUnless(Path('/usr/bin/cat').is_file(), 'requires an alternate actual executable')
    def test_different_executable_cannot_inherit_the_pinned_program_identity(self) -> None:
        original_launch = bounded_launcher
        spawned = []

        @contextmanager
        def replaced(_argv, deadline, **kwargs):
            with original_launch(['/usr/bin/cat'], deadline, **kwargs) as child:
                spawned.append(child)
                yield child

        with patch.object(task20_initialization, 'bounded_launcher', replaced):
            with self.assertRaises(contracts.ContractError) as caught:
                self.run_helper('import time; time.sleep(.15)')
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertTrue(spawned)
        self.assertIsNotNone(spawned[0].returncode)
        self.assertFalse(any(row['event'] == 'exited' for row in self.events()))


if __name__ == '__main__':
    unittest.main()
