"""Host private writes must not hide an observed cancellation or lose ownership."""
from __future__ import annotations

import json
import os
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

from tools.cfd import contracts, job, task20_channel, task20_context, task20_dispatch, task20_io
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_cancel import CancelEndpoint
from tools.cfd.task20_channel import OwnedExchange
from tools.cfd.task20_protocol import Deadline, Owner, TighteningDeadline


def cancelled() -> contracts.ContractError:
    return contracts.ContractError('Cancelled', '', 'fixture cancellation')


class HostWriteCancelTests(unittest.TestCase):
    def test_timely_write_checks_pulse_and_joins_original_thread(self) -> None:
        threads = []
        pulse = Mock()
        stream = SimpleNamespace(fileno=lambda: 99)
        with patch.object(task20_io.os, 'write', side_effect=lambda _fd, raw: len(raw)) as write:
            task20_io.bounded_write(stream, b'frame\n', Deadline(time.monotonic() + 2, 0),
                                    register_thread=threads.append, pulse=pulse)
        self.assertEqual(write.call_count, 1)
        self.assertGreaterEqual(pulse.call_count, 2)
        self.assertEqual(len(threads), 1)
        self.assertIsNotNone(threads[0].ident)
        self.assertFalse(threads[0].is_alive())

    def test_cancellation_before_write_never_starts_a_worker(self) -> None:
        register = Mock()
        with patch.object(task20_io.os, 'write') as write:
            with self.assertRaises(contracts.ContractError) as caught:
                task20_io.bounded_write(SimpleNamespace(fileno=lambda: 99), b'frame\n',
                                        Deadline(time.monotonic() + 2, 0),
                                        register_thread=register, pulse=Mock(side_effect=cancelled()))
        self.assertEqual(caught.exception.code, 'Cancelled')
        register.assert_not_called()
        write.assert_not_called()

    def test_cancellation_interrupts_blocked_owned_write(self) -> None:
        entered, release = threading.Event(), threading.Event()
        threads = []
        stop = Deadline(time.monotonic() + 1, 0)

        def write(_fd, _raw):
            entered.set()
            if not release.wait(3):
                raise TimeoutError('fixture writer was not released')
            raise OSError('fixture I/O cancelled')

        def pulse():
            if entered.is_set():
                raise cancelled()

        try:
            with patch.object(task20_io.os, 'write', side_effect=write), \
                    patch.object(task20_io, 'cancel_owned_io', side_effect=lambda _thread: release.set()) as cancel:
                with self.assertRaises(contracts.ContractError) as caught:
                    task20_io.bounded_write(SimpleNamespace(fileno=lambda: 99), b'frame\n',
                                            Deadline(time.monotonic() + 3, 0),
                                            register_thread=threads.append, pulse=pulse,
                                            stop_deadline=lambda: stop)
            self.assertEqual(caught.exception.code, 'Cancelled')
            self.assertTrue(cancel.called)
            self.assertEqual(len(threads), 1)
            self.assertFalse(threads[0].is_alive())
        finally:
            release.set()
            for thread in threads:
                thread.join(timeout=3)

    def test_cancel_retries_when_worker_has_not_yet_entered_kernel(self) -> None:
        entered, release = threading.Event(), threading.Event()
        threads, attempts = [], []

        def write(_fd, _raw):
            entered.set()
            if not release.wait(3):
                raise TimeoutError('fixture writer was not released')
            raise OSError('fixture I/O cancelled')

        def pulse():
            if entered.is_set():
                raise cancelled()

        def cancel(_thread):
            attempts.append(1)
            if len(attempts) == 2:
                release.set()

        try:
            with patch.object(task20_io.os, 'write', side_effect=write), \
                    patch.object(task20_io, 'cancel_owned_io', side_effect=cancel):
                with self.assertRaises(contracts.ContractError) as caught:
                    task20_io.bounded_write(SimpleNamespace(fileno=lambda: 99), b'frame\n',
                                            Deadline(time.monotonic() + 3, 0),
                                            register_thread=threads.append, pulse=pulse,
                                            stop_deadline=lambda: Deadline(time.monotonic() + 1, 0))
            self.assertEqual(caught.exception.code, 'Cancelled')
            self.assertGreaterEqual(len(attempts), 2)
            self.assertFalse(threads[0].is_alive())
        finally:
            release.set()
            for thread in threads:
                thread.join(timeout=3)

    def test_cancelled_partial_write_never_sends_remainder(self) -> None:
        entered, release = threading.Event(), threading.Event()
        threads = []

        def write(_fd, _raw):
            entered.set()
            if not release.wait(3):
                raise TimeoutError('fixture writer was not released')
            return 1

        def pulse():
            if entered.is_set():
                raise cancelled()

        try:
            with patch.object(task20_io.os, 'write', side_effect=write) as written, \
                    patch.object(task20_io, 'cancel_owned_io', side_effect=lambda _thread: release.set()):
                with self.assertRaises(contracts.ContractError) as caught:
                    task20_io.bounded_write(SimpleNamespace(fileno=lambda: 99), b'frame\n',
                                            Deadline(time.monotonic() + 3, 0),
                                            register_thread=threads.append, pulse=pulse,
                                            stop_deadline=lambda: Deadline(time.monotonic() + 1, 0))
            self.assertEqual(caught.exception.code, 'Cancelled')
            self.assertEqual(written.call_count, 1)
            self.assertFalse(threads[0].is_alive())
        finally:
            release.set()
            for thread in threads:
                thread.join(timeout=3)

    def test_unstoppable_write_is_unknown_and_remains_registered(self) -> None:
        entered, release = threading.Event(), threading.Event()
        threads = []
        stop = Deadline(time.monotonic() + .2, 0)

        def write(_fd, _raw):
            entered.set()
            if not release.wait(3):
                raise TimeoutError('fixture writer was not released')
            return 1

        def pulse():
            if entered.is_set():
                raise cancelled()

        started = time.monotonic()
        try:
            with patch.object(task20_io.os, 'write', side_effect=write) as written, \
                    patch.object(task20_io, 'cancel_owned_io'):
                with self.assertRaises(contracts.ContractError) as caught:
                    task20_io.bounded_write(SimpleNamespace(fileno=lambda: 99), b'frame\n',
                                            Deadline(started + 3, 0), register_thread=threads.append,
                                            pulse=pulse, stop_deadline=lambda: stop)
                self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
                self.assertLess(time.monotonic() - started, 1.5)
                self.assertEqual(len(threads), 1)
                self.assertTrue(threads[0].is_alive())
                release.set()
                threads[0].join(timeout=3)
                self.assertFalse(threads[0].is_alive())
                self.assertEqual(written.call_count, 1)
        finally:
            release.set()
            for thread in threads:
                thread.join(timeout=3)

    def test_unavailable_stop_deadline_and_cancel_error_remain_unknown(self) -> None:
        for cancel_fails in (False, True):
            with self.subTest(cancel_fails=cancel_fails):
                entered, release = threading.Event(), threading.Event()
                threads = []

                def write(_fd, _raw):
                    entered.set()
                    if not release.wait(3):
                        raise TimeoutError('fixture writer was not released')
                    raise OSError('fixture write interrupted')

                def pulse():
                    if entered.is_set():
                        raise cancelled()

                def stop_deadline():
                    raise ValueError('fixture deadline unavailable')

                def cancel(_thread):
                    if cancel_fails:
                        raise OSError('fixture cancellation failed')
                    release.set()

                try:
                    with patch.object(task20_io.os, 'write', side_effect=write), \
                            patch.object(task20_io, 'cancel_owned_io', side_effect=cancel):
                        with self.assertRaises(contracts.ContractError) as caught:
                            task20_io.bounded_write(SimpleNamespace(fileno=lambda: 99), b'frame\n',
                                Deadline(time.monotonic() + 3, 0), register_thread=threads.append,
                                pulse=pulse, stop_deadline=stop_deadline)
                    self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
                    self.assertEqual(len(threads), 1)
                    self.assertIsInstance(caught.exception.__cause__,
                                          OSError if cancel_fails else ValueError)
                finally:
                    release.set()
                    for thread in threads:
                        thread.join(timeout=3)
                self.assertTrue(all(not thread.is_alive() for thread in threads))

    def test_cancel_after_full_write_does_not_report_success(self) -> None:
        stopped = threading.Event()
        threads = []

        def write(_fd, raw):
            stopped.set()
            return len(raw)

        def pulse():
            if stopped.is_set():
                raise cancelled()

        with patch.object(task20_io.os, 'write', side_effect=write) as written:
            with self.assertRaises(contracts.ContractError) as caught:
                task20_io.bounded_write(SimpleNamespace(fileno=lambda: 99), b'frame\n',
                                        Deadline(time.monotonic() + 2, 0),
                                        register_thread=threads.append, pulse=pulse)
        self.assertEqual(caught.exception.code, 'Cancelled')
        self.assertEqual(written.call_count, 1)
        self.assertFalse(threads[0].is_alive())

    def test_completed_write_cannot_outlive_original_deadline(self) -> None:
        completed = threading.Event()

        def write(_fd, raw):
            completed.set()
            return len(raw)

        def pulse():
            if completed.is_set():
                time.sleep(.15)

        with patch.object(task20_io.os, 'write', side_effect=write):
            with self.assertRaises(contracts.ContractError) as caught:
                task20_io.bounded_write(SimpleNamespace(fileno=lambda: 99), b'frame\n',
                                        Deadline(time.monotonic() + .1, 0), pulse=pulse)
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')

    def test_writer_descriptor_error_is_not_silently_successful(self) -> None:
        def bad_fileno():
            raise ValueError('fixture descriptor is closed')

        with self.assertRaisesRegex(ValueError, 'fixture descriptor is closed'):
            task20_io.bounded_write(SimpleNamespace(fileno=bad_fileno), b'frame\n',
                                    Deadline(time.monotonic() + 2, 0), pulse=lambda: None)

    def test_failed_exchange_write_cannot_be_retried_or_received(self) -> None:
        channel = OwnedExchange.__new__(OwnedExchange)
        channel.deadline = Deadline(time.monotonic() + 3, 0)
        channel.child = SimpleNamespace(stdin=SimpleNamespace())
        channel.logs = SimpleNamespace(append=Mock())
        channel.held = SimpleNamespace(mark_forced=Mock())
        channel.prefix, channel.threads, channel.failures = 'control/private', [], []
        original_error = OSError('fixture partial write')
        with patch('tools.cfd.task20_channel.bounded_write', side_effect=original_error) as write:
            with self.assertRaises(OSError) as first:
                channel.send({'action': 'first'}, pulse=lambda: None)
            with self.assertRaises(OSError) as second:
                channel.send({'action': 'retry'}, pulse=lambda: None)
            with self.assertRaises(OSError) as receive:
                channel.receive()
        self.assertIs(first.exception, original_error)
        self.assertIs(second.exception, original_error)
        self.assertIs(receive.exception, original_error)
        write.assert_called_once()
        channel.logs.append.assert_called_once()
        channel.held.mark_forced.assert_called_once()

    def test_cancellation_after_log_prevents_private_write(self) -> None:
        stop = threading.Event()
        channel = OwnedExchange.__new__(OwnedExchange)
        channel.deadline = Deadline(time.monotonic() + 3, 0)
        channel.child = SimpleNamespace(stdin=SimpleNamespace())
        channel.logs = SimpleNamespace(append=Mock(side_effect=lambda *_args, **_kwargs: stop.set()))
        channel.held = SimpleNamespace(mark_forced=Mock())
        channel.prefix, channel.threads, channel.failures = 'control/private', [], []

        def pulse():
            if stop.is_set():
                raise cancelled()

        with patch('tools.cfd.task20_channel.bounded_write') as write:
            with self.assertRaises(contracts.ContractError) as caught:
                channel.send({'action': 'fixture'}, pulse=pulse)
        self.assertEqual(caught.exception.code, 'Cancelled')
        write.assert_not_called()
        channel.held.mark_forced.assert_called_once()

    def test_exchange_cutoff_can_shorten_but_never_extend_original_deadline(self) -> None:
        original = Deadline(time.monotonic() + 3, 0)
        channel = OwnedExchange.__new__(OwnedExchange)
        channel.deadline = original
        channel.child = SimpleNamespace(stdin=SimpleNamespace())
        channel.logs = SimpleNamespace(append=Mock())
        channel.held = SimpleNamespace(mark_forced=Mock())
        channel.prefix, channel.threads, channel.failures = 'control/private', [], []
        with patch('tools.cfd.task20_channel.bounded_write') as write:
            channel.send({'action': 'first'}, deadline=Deadline(original.end + 30, 0))
            channel.send({'action': 'second'}, deadline=Deadline(original.end - 1, 0))
        self.assertEqual(write.call_args_list[0].args[2].end, original.end)
        self.assertEqual(write.call_args_list[1].args[2].end, original.end - 1)
        channel.held.mark_forced.assert_not_called()

    def test_close_retains_streams_while_owned_worker_is_unresolved(self) -> None:
        release = threading.Event()
        worker = threading.Thread(target=release.wait, name='fixture-stalled-writer')
        worker.start()
        streams = [SimpleNamespace(closed=False, close=Mock()) for _ in range(3)]
        channel = OwnedExchange.__new__(OwnedExchange)
        channel.deadline, channel.stop = Deadline(time.monotonic() + .2, 0), threading.Event()
        channel.child = SimpleNamespace(stdin=streams[0], stdout=streams[1], stderr=streams[2])
        channel.threads = [worker]
        channel.held = SimpleNamespace(close=Mock())
        try:
            with patch.object(task20_io, 'cancel_owned_io'), \
                    patch('tools.cfd.task20_channel.cancel_owned_io'):
                with self.assertRaises(contracts.ContractError) as caught:
                    channel.close()
            self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
            for stream in streams:
                stream.close.assert_not_called()
            channel.held.close.assert_not_called()
        finally:
            release.set()
            worker.join(timeout=3)
        self.assertFalse(worker.is_alive())
        channel.close()
        for stream in streams:
            stream.close.assert_called_once()
        channel.held.close.assert_called_once()

    def test_stopped_reader_does_not_spool_bytes_after_unblocking(self) -> None:
        channel = OwnedExchange.__new__(OwnedExchange)
        channel.stop = threading.Event()
        channel.deadline = Deadline(time.monotonic() + 2, 0)
        channel.read_deadline = TighteningDeadline(channel.deadline)
        channel.child = SimpleNamespace(stdout=SimpleNamespace(fileno=lambda: 99))
        channel.logs = SimpleNamespace(append=Mock())
        channel.prefix, channel.failures = 'control/private', []

        def read(_fd, _size):
            channel.stop.set()
            return b'late bytes'

        with patch('tools.cfd.task20_channel.os.read', side_effect=read):
            channel._read('stdout')
        channel.logs.append.assert_not_called()
        self.assertEqual(channel.failures, [])

    def test_context_check_waits_for_current_writer_transaction(self) -> None:
        with tempfile.TemporaryDirectory(prefix='task20-context-check-') as directory:
            root = Path(directory)
            request = root / 'job.json'
            request.write_bytes(b'original')
            with (root / 'claim').open('w+b') as claim:
                claim.write(b'claim')
                claim.flush()
                context = task20_context.RunContext.__new__(task20_context.RunContext)
                context.pid, context.self_owner, context._closed = os.getpid(), {'fixture': 'owner'}, False
                context.state = task20_context.SealState.UNCHECKED
                context.deadline = Deadline(time.monotonic() + 3, 0)
                context.cancel_endpoint = None
                context._cancel = threading.Event()
                context.caller = SimpleNamespace(check=lambda: None)
                context.job_path, context.original_raw, context.roots = request, b'original', []
                context.claim_raw = b'claim'
                context.claim_id = (os.fstat(claim.fileno()).st_dev, os.fstat(claim.fileno()).st_ino)
                context.writer = SimpleNamespace(service_handles={'service-control/active.claim': claim},
                                                 poisoned=True, mutex=threading.Lock())
                finished, errors = threading.Event(), []

                def check():
                    try:
                        context.check()
                    except Exception as exc:
                        errors.append(exc)
                    finally:
                        finished.set()

                with patch.object(job, 'native_owner', return_value=context.self_owner):
                    with context.writer.mutex:
                        thread = threading.Thread(target=check)
                        thread.start()
                        try:
                            self.assertFalse(finished.wait(.1))
                        finally:
                            context.writer.poisoned = False
                    thread.join(timeout=3)
                    self.assertFalse(thread.is_alive())
                    self.assertEqual(errors, [])
                    context.writer.poisoned = True
                    with self.assertRaises(contracts.ContractError) as caught:
                        context.check()
                    self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')

                    context.writer.poisoned = False
                    trigger = threading.Event()
                    context.cancel_endpoint = SimpleNamespace(
                        poll=lambda: context._cancel.set() if trigger.is_set() else None)
                    finished.clear()
                    errors.clear()
                    thread = threading.Thread(target=check)
                    try:
                        with context.writer.mutex:
                            thread.start()
                            self.assertFalse(finished.wait(.1))
                            trigger.set()
                            self.assertTrue(finished.wait(.5), 'writer lock hid cancellation')
                    finally:
                        thread.join(timeout=3)
                    self.assertFalse(thread.is_alive())
                    self.assertEqual(len(errors), 1)
                    self.assertIsInstance(errors[0], contracts.ContractError)
                    self.assertEqual(errors[0].code, 'Cancelled')

                    context.cancel_endpoint = None
                    context._cancel.clear()
                    context.deadline = Deadline(time.monotonic() + .2, 0)
                    finished.clear()
                    errors.clear()
                    thread = threading.Thread(target=check)
                    try:
                        with context.writer.mutex:
                            thread.start()
                            self.assertTrue(finished.wait(1), 'writer lock extended original deadline')
                    finally:
                        thread.join(timeout=3)
                    self.assertFalse(thread.is_alive())
                    self.assertEqual(len(errors), 1)
                    self.assertIsInstance(errors[0], contracts.ContractError)
                    self.assertEqual(errors[0].code, 'BlockBudgetExceeded')

    def test_manager_cancel_frames_share_original_shorter_stop_deadline(self) -> None:
        started = time.monotonic()
        original_owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
        stop = threading.Event()
        cutoff = Deadline(started + 2, 0)
        actions = []

        class Channel:
            def send(self, frame, *, pulse=None, stop_deadline=None, deadline=None):
                if pulse is not None:
                    pulse()
                actions.append((frame['action'], pulse, stop_deadline, deadline))

            def receive(self, *, pulse=None):
                if pulse is not None:
                    pulse()
                return {'event': 'deadline_sample', **original_owner.frame(),
                        'sampleNonce': nonce[0], 'guestMonotonic_s': time.monotonic(),
                        'bootId': 'fixture-boot', 'timeNamespaceInode': 1234}

        channel = Channel()
        nonce = []
        original_send = channel.send

        def send(frame, **kwargs):
            if frame['action'] == 'deadline_sample_request':
                nonce.append(frame['sampleNonce'])
            return original_send(frame, **kwargs)

        channel.send = send

        def check():
            if stop.is_set():
                raise cancelled()

        context = SimpleNamespace(
            value={'budget': dict(job.MAXIMA, wall_s=30, solverWall_s=10, log_bytes=200000,
                                  cancelGrace_s=2, cumulativeWall_s=0, cumulativeSolverCalls=0)},
            binding={'lease_s': 1, 'stopSealReserve_s': 5},
            writer=SimpleNamespace(), owner=original_owner, started=started, deadline=Deadline(started + 10, 5),
            configuration=SimpleNamespace(manager_log_bytes=150000, clock_error_s=0),
            manager_started=False, _cancel=stop, cancel_deadline=cutoff,
            cancel_endpoint=SimpleNamespace(poll=stop.set), check=check,
            check_cancel_cleanup=lambda: cutoff.remaining(time.monotonic()),
            exchange=lambda *_args: channel)
        with self.assertRaises(contracts.ContractError) as caught:
            task20_dispatch.run_started(context)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual([item[0] for item in actions],
                         ['deadline_sample_request', 'deadline_grant', 'cancel_deadline', 'cancel'])
        self.assertTrue(all(callable(item[1]) and callable(item[2]) for item in actions[:2]))
        self.assertTrue(all(callable(item[1]) and callable(item[2]) for item in actions[2:]))
        self.assertTrue(all(item[3] is cutoff for item in actions[2:]))


@unittest.skipUnless(sys.platform == 'win32', 'requires actual Windows synchronous pipe cancellation')
class HostWritePipeTests(unittest.TestCase):
    def test_cancel_unblocks_real_full_pipe_and_joins_original_writer(self) -> None:
        read_fd, write_fd = os.pipe()
        stream = os.fdopen(write_fd, 'wb', buffering=0)
        filled, workers = [], []
        stopped = threading.Event()
        filler = threading.Thread(target=lambda: filled.append(os.write(stream.fileno(), b'x' * 4096)))
        timer = threading.Timer(.15, stopped.set)
        try:
            filler.start()
            filler.join(timeout=2)
            if filler.is_alive():
                task20_io.cancel_owned_io(filler)
                filler.join(timeout=2)
                self.fail('fixture could not fill its own Windows pipe')
            self.assertEqual(filled, [4096])
            timer.start()
            started = time.monotonic()
            cutoff = Deadline(started + 1.5, 0)

            def pulse():
                if stopped.is_set():
                    raise cancelled()

            with self.assertRaises(contracts.ContractError) as caught:
                task20_io.bounded_write(stream, b'{"action":"fixture"}\n', Deadline(started + 5, 0),
                                        register_thread=workers.append, pulse=pulse,
                                        stop_deadline=lambda: cutoff)
            self.assertEqual(caught.exception.code, 'Cancelled')
            self.assertLess(time.monotonic() - started, 2)
            self.assertEqual(len(workers), 1)
            self.assertFalse(workers[0].is_alive())
        finally:
            timer.cancel()
            if timer.ident is not None:
                timer.join(timeout=3)
            for worker in workers:
                if worker.is_alive():
                    task20_io.cancel_owned_io(worker)
            if filled:
                os.read(read_fd, 4096)
            for worker in workers:
                worker.join(timeout=3)
            stream.close()
            os.close(read_fd)
        self.assertTrue(all(not worker.is_alive() for worker in workers))

    def test_owned_exchange_cancels_real_blocked_child_pipe(self) -> None:
        with tempfile.TemporaryDirectory(prefix='task20-write-pipe-') as directory:
            root = Path(directory)
            writer = job.LogicalWriter(root / 'run', 200000, 1000, str(uuid.uuid4()), 0, str(uuid.uuid4()))
            logs = SharedLogs(writer, 16000)
            logs.allocate(12000)
            child = subprocess.Popen([sys.executable, '-I', '-S', '-B', '-c', 'import time;time.sleep(15)'],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            channel, filler = None, None
            filled, blocked_since = [], []
            try:
                started = time.monotonic()
                channel = OwnedExchange(child, Deadline(started + 8, 0), logs, 'control/private')
                filler = threading.Thread(target=lambda: filled.append(os.write(child.stdin.fileno(), b'x' * 4096)))
                filler.start()
                filler.join(timeout=2)
                if filler.is_alive():
                    task20_io.cancel_owned_io(filler)
                    filler.join(timeout=2)
                    self.fail('fixture could not fill its child pipe')
                self.assertEqual(filled, [4096])
                cutoff = Deadline(time.monotonic() + 1.5, 0)

                def pulse():
                    writers = [thread for thread in channel.threads
                               if thread.name == 'task20-control-write' and thread.is_alive()]
                    if writers and not blocked_since:
                        blocked_since.append(time.monotonic())
                    elif writers and time.monotonic() - blocked_since[0] >= .15:
                        raise cancelled()

                start_write = time.monotonic()
                with self.assertRaises(contracts.ContractError) as first:
                    channel.send({'action': 'fixture'}, pulse=pulse, stop_deadline=lambda: cutoff)
                self.assertEqual(first.exception.code, 'Cancelled')
                self.assertLess(time.monotonic() - start_write, 2)
                with self.assertRaises(contracts.ContractError) as retry:
                    channel.send({'action': 'retry'})
                self.assertIs(retry.exception, first.exception)
                sent = (writer.root / 'control/private/stdin.raw').read_bytes().splitlines()
                self.assertEqual([contracts.strict_json(raw)['action'] for raw in sent], ['fixture'])
                writers = [thread for thread in channel.threads if thread.name == 'task20-control-write']
                self.assertEqual(len(writers), 1)
                self.assertTrue(blocked_since)
                self.assertFalse(writers[0].is_alive())
            finally:
                if filler is not None and filler.is_alive():
                    task20_io.cancel_owned_io(filler)
                    if child.poll() is None:
                        child.terminate()
                    filler.join(timeout=3)
                try:
                    if channel is not None:
                        channel.close(stop_deadline=Deadline(time.monotonic() + 3, 0))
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

    def test_real_cancel_endpoint_interrupts_owned_blocked_write(self) -> None:
        with tempfile.TemporaryDirectory(prefix='task20-write-cancel-endpoint-') as directory:
            root = Path(directory)
            owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
            writer = job.LogicalWriter(root / 'run', 500000, 1000,
                                       owner.run_id, owner.generation, owner.nonce)
            logs = SharedLogs(writer, 64000)
            logs.allocate(60000)
            request = root / 'request.json'
            request.write_bytes(b'fixture request')
            child = subprocess.Popen([sys.executable, '-I', '-S', '-B', '-c', 'import time;time.sleep(20)'],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            script = ('import sys,json;from multiprocessing.connection import Client;'
                      'sys.stdin.buffer.read(1);o=json.loads(sys.argv[2]);'
                      'c=Client(sys.argv[1],family="AF_PIPE",authkey=o["nonce"].encode());'
                      'c.send_bytes((json.dumps(dict(action="cancel",**o))+"\\n").encode());'
                      'print(c.recv_bytes().decode(),flush=True);c.close()')
            channel, endpoint, client, filler = None, None, None, None
            filled, blocked_since, triggered = [], [], []
            try:
                with (root / 'claim').open('w+b') as claim:
                    claim.write(b'fixture claim')
                    claim.flush()
                    writer.service_handles['service-control/active.claim'] = claim
                    context = task20_context.RunContext.__new__(task20_context.RunContext)
                    context.pid, context.self_owner, context._closed = os.getpid(), job.native_owner(), False
                    context.state = task20_context.SealState.UNCHECKED
                    context.deadline = Deadline(time.monotonic() + 10, 0)
                    context.read_deadline = TighteningDeadline(context.deadline)
                    context._cancel = threading.Event()
                    context.cancel_deadline = None
                    context.value = {'budget': {'cancelGrace_s': 3}}
                    context.caller = SimpleNamespace(check=lambda: None)
                    context.job_path, context.original_raw, context.roots = request, b'fixture request', []
                    context.claim_raw = b'fixture claim'
                    context.claim_id = (os.fstat(claim.fileno()).st_dev, os.fstat(claim.fileno()).st_ino)
                    context.writer = writer
                    endpoint = CancelEndpoint(owner, context.deadline, logs, context.cancel)
                    context.cancel_endpoint = endpoint
                    client = subprocess.Popen(
                        [sys.executable, '-I', '-S', '-B', '-c', script, endpoint.path,
                         json.dumps(owner.frame())], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE)
                    channel = OwnedExchange(child, context.deadline, logs, 'control/private',
                                            read_deadline=context.read_deadline)
                    filler = threading.Thread(target=lambda: filled.append(os.write(child.stdin.fileno(), b'x' * 4096)))
                    filler.start()
                    filler.join(timeout=2)
                    if filler.is_alive():
                        task20_io.cancel_owned_io(filler)
                        filler.join(timeout=2)
                        self.fail('fixture could not fill its child pipe')
                    self.assertEqual(filled, [4096])

                    def pulse():
                        active = any(thread.name == 'task20-control-write' and thread.is_alive()
                                     for thread in channel.threads)
                        if active and not blocked_since:
                            blocked_since.append(time.monotonic())
                        if active and not triggered and time.monotonic() - blocked_since[0] >= .15:
                            client.stdin.write(b'x')
                            client.stdin.flush()
                            triggered.append(time.monotonic())
                        context.check()

                    started = time.monotonic()
                    with self.assertRaises(contracts.ContractError) as caught:
                        channel.send({'action': 'fixture'}, pulse=pulse,
                                     stop_deadline=lambda: context.cancel_deadline)
                    self.assertEqual(caught.exception.code, 'Cancelled')
                    self.assertLess(time.monotonic() - started, 4)
                    self.assertTrue(blocked_since and triggered and context._cancel.is_set())
                    writers = [thread for thread in channel.threads if thread.name == 'task20-control-write']
                    self.assertEqual(len(writers), 1)
                    self.assertFalse(writers[0].is_alive())
                    out, err = client.communicate(timeout=3)
                    self.assertEqual(client.returncode, 0, err)
                    self.assertIs(contracts.strict_json(out)['accepted'], True)
            finally:
                if filler is not None and filler.is_alive():
                    task20_io.cancel_owned_io(filler)
                    if child.poll() is None:
                        child.terminate()
                    filler.join(timeout=3)
                if endpoint is not None:
                    endpoint.close()
                if client is not None:
                    if client.poll() is None:
                        client.terminate()
                    client.wait(timeout=5)
                    for stream in (client.stdin, client.stdout, client.stderr):
                        if stream is not None and not stream.closed:
                            stream.close()
                try:
                    if channel is not None:
                        channel.close(stop_deadline=Deadline(time.monotonic() + 3, 0))
                finally:
                    if child.poll() is None:
                        child.terminate()
                    child.wait(timeout=5)
                    for stream in (child.stdin, child.stdout, child.stderr):
                        if stream is not None and not stream.closed:
                            stream.close()


class HostTransportLogDeadlineTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix='task20-host-log-deadline-')
        self.addCleanup(temporary.cleanup)
        run_id, nonce = str(uuid.uuid4()), str(uuid.uuid4())
        self.writer = job.LogicalWriter(Path(temporary.name) / 'journal', 100_000, 10_000,
                                        run_id, 0, nonce)
        self.logs = SharedLogs(self.writer, 10_000)
        self.logs.allocate(8_000)
        self.channel = OwnedExchange.__new__(OwnedExchange)
        self.channel.deadline = Deadline(100, 0)
        self.channel.child = SimpleNamespace(
            stdin=SimpleNamespace(closed=True),
            stdout=SimpleNamespace(fileno=lambda: 51),
            stderr=SimpleNamespace(fileno=lambda: 52),
            poll=lambda: 0,
        )
        self.channel.logs = self.logs
        self.channel.prefix = 'control/private'
        self.channel.held = SimpleNamespace(mark_forced=Mock())
        self.channel.failures, self.channel.threads = [], []
        self.channel.pending, self.channel.queue = b'', queue.Queue()
        self.channel.stop = threading.Event()
        self.channel.observation = None
        self.now, self.charges = 10.0, []

    def expire_during_charge(self, action) -> None:
        original_event = SharedLogs._event

        def delayed_event(logs, kind, stream, count, *, deadline=None):
            original_event(logs, kind, stream, count, deadline=deadline)
            if kind == 'charge' and stream == 'manager':
                self.charges.append(count)
                self.now = 15.0

        with patch.object(task20_channel.time, 'monotonic', side_effect=lambda: self.now), \
                patch.object(SharedLogs, '_event', delayed_event):
            action()

    def assert_charge_without_target(self, target: str) -> None:
        self.assertNotIn(target, self.writer.paths)
        self.assertEqual(len(self.charges), 1)
        self.assertEqual(SharedLogs(self.writer, 10_000).charged['manager'], self.charges[0])

    def test_send_precharge_obeys_shorter_cancel_deadline(self) -> None:
        with patch.object(task20_channel, 'bounded_write') as write:
            with self.assertRaises(contracts.ContractError) as caught:
                self.expire_during_charge(
                    lambda: self.channel.send({'action': 'cancel'}, deadline=Deadline(15, 0)))
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assert_charge_without_target('control/private/stdin.raw')
        write.assert_not_called()
        self.channel.held.mark_forced.assert_called_once()

    def test_send_precharge_never_extends_original_deadline(self) -> None:
        self.channel.deadline = Deadline(15, 0)
        with patch.object(task20_channel, 'bounded_write') as write:
            with self.assertRaises(contracts.ContractError) as caught:
                self.expire_during_charge(
                    lambda: self.channel.send({'action': 'fixture'}, deadline=Deadline(50, 0)))
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assert_charge_without_target('control/private/stdin.raw')
        write.assert_not_called()

    def check_reader_precharge(self, name: str) -> None:
        self.channel.deadline = Deadline(15, 0)
        self.channel.read_deadline = TighteningDeadline(self.channel.deadline)
        with patch.object(task20_channel.os, 'read', side_effect=(b'abc', b'')):
            self.expire_during_charge(lambda: self.channel._read(name))
        self.assert_charge_without_target('control/private/' + name + '.raw')
        self.assertEqual(len(self.channel.failures), 1)
        self.assertEqual(self.channel.failures[0].code, 'BlockBudgetExceeded')
        self.assertTrue(self.channel.queue.empty())

    def test_stdout_precharge_obeys_original_deadline(self) -> None:
        self.check_reader_precharge('stdout')

    def test_stderr_precharge_obeys_original_deadline(self) -> None:
        self.check_reader_precharge('stderr')

    def test_finish_precharge_does_not_publish_late_closure(self) -> None:
        self.channel.deadline = Deadline(15, 0)
        self.channel.read_deadline = TighteningDeadline(self.channel.deadline)
        observation = SimpleNamespace(read=lambda: {'exitCodeUnsigned': 0})
        self.channel.held.wait = lambda **_kwargs: observation
        with self.assertRaises(contracts.ContractError) as caught:
            self.expire_during_charge(lambda: self.channel.finish())
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assert_charge_without_target('control/private/transport-closure.json')
        self.assertIsNone(self.channel.observation)

    def test_completed_spool_after_cutoff_is_not_sent(self) -> None:
        original_write = self.writer.write

        def delayed_write(path, raw, **kwargs):
            original_write(path, raw, **kwargs)
            if path == 'control/private/stdin.raw':
                self.now = 15.0

        with patch.object(task20_channel.time, 'monotonic', side_effect=lambda: self.now), \
                patch.object(self.writer, 'write', side_effect=delayed_write), \
                patch.object(task20_channel, 'bounded_write') as write:
            with self.assertRaises(contracts.ContractError) as caught:
                self.channel.send({'action': 'fixture'}, deadline=Deadline(15, 0))
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertIn('control/private/stdin.raw', self.writer.paths)
        self.assertEqual(SharedLogs(self.writer, 10_000).charged['manager'],
                         self.writer.paths['control/private/stdin.raw'][0])
        write.assert_not_called()


if __name__ == '__main__':
    unittest.main()
