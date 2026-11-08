"""Cancellation timing for the observer; child and kernel handles are fixtures."""
from __future__ import annotations

import subprocess
import threading
import time
import unittest
from unittest.mock import patch

from tools.cfd import task20_io, task20_observer
from tools.cfd.contracts import ContractError
from tools.cfd.task20_observer import ObserverContext
from tools.cfd.task20_protocol import Deadline


class FixtureChild:
    def __init__(self) -> None:
        self.waiting = threading.Event()
        self.exited = threading.Event()
        self.timeouts: list[float] = []
        self.stdin = object()

    def poll(self):
        return 1 if self.exited.is_set() else None

    def wait(self, timeout):
        self.timeouts.append(timeout)
        self.waiting.set()
        if self.exited.wait(timeout):
            return 1
        raise subprocess.TimeoutExpired('fixture child', timeout)

    def kill(self):
        self.exited.set()


class FixtureHandle:
    def __init__(self) -> None:
        self.closed = False
        self.forced = False

    def mark_forced(self):
        self.forced = True

    def terminate(self):
        self.forced = True

    def wait(self, *, pulse=None):
        if pulse is not None:
            pulse()
        return object()

    def close(self):
        self.closed = True


class JoiningThread(threading.Thread):
    def __init__(self, release: threading.Event) -> None:
        super().__init__(target=release.wait, args=(3,))
        self.joining = threading.Event()

    def join(self, timeout=None):
        self.joining.set()
        return super().join(timeout)


class ObserverAbortDeadlineTests(unittest.TestCase):
    def context(self, grace: float = .15) -> ObserverContext:
        context = ObserverContext.__new__(ObserverContext)
        context.deadline = Deadline(time.monotonic() + 3, 0)
        context.value = {'jobId': 'job', 'runId': 'run', 'generation': 1,
                         'budget': {'cancelGrace_s': grace}}
        context.binding = {'nonce': 'nonce'}
        context.started = time.monotonic()
        context.request_id = 1
        context.parent = None
        context.child = FixtureChild()
        context.held = FixtureHandle()
        context.job = FixtureHandle()
        context.forced = False
        context._observed = False
        context._closed = False
        context._readers = []
        context._abort_lock = threading.Lock()
        context._abort_event = threading.Event()
        context._cleanup_deadline = None
        context._control_writers = []
        context._capture_error = None
        context._final_frame = None
        context._buffers = {'stdout': bytearray(b'{}'), 'stderr': bytearray()}
        return context

    def test_completed_child_without_abort_keeps_the_success_path(self) -> None:
        context = self.context()
        context.child.exited.set()
        with patch.object(task20_observer, 'checked_final_closure',
                          return_value={'finalUsage': {'fixture': True}}):
            result = context.observe()
        self.assertEqual(result['finalUsage'], {'fixture': True})
        self.assertTrue(context._completed)
        self.assertFalse(context.held.forced)

    def test_abort_before_close_does_not_restart_the_grace(self) -> None:
        context = self.context()
        context.request_abort()
        time.sleep(.2)
        with self.assertRaises(ContractError) as raised:
            context.close()
        self.assertEqual(raised.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(context.child.timeouts[-1], 0)
        self.assertFalse(context.held.closed)
        self.assertFalse(context.job.closed)

    def test_close_retry_does_not_restart_the_grace(self) -> None:
        context = self.context(.08)
        with self.assertRaises(ContractError):
            context.close()
        self.assertGreater(context.child.timeouts[-1], 0)
        time.sleep(.03)
        with self.assertRaises(ContractError):
            context.close()
        self.assertEqual(context.child.timeouts[-1], 0)
        self.assertFalse(context.held.closed)
        self.assertFalse(context.job.closed)
        context.child.exited.set()
        context.close()
        self.assertTrue(context.held.closed)
        self.assertTrue(context.job.closed)

    def test_close_retains_handles_while_a_control_writer_is_alive(self) -> None:
        context = self.context(.05)
        context.child.exited.set()
        release = threading.Event()
        writer = JoiningThread(release)
        context._control_writers = [writer]
        writer.start()
        try:
            context.request_abort()
            with self.assertRaises(ContractError) as raised:
                context.close()
            self.assertEqual(raised.exception.code, 'OwnershipOrRecoveryUnknown')
            self.assertFalse(context.held.closed)
            self.assertFalse(context.job.closed)
        finally:
            release.set()
            writer.join(3)
        context.close()
        self.assertTrue(context.held.closed)
        self.assertTrue(context.job.closed)

    def test_close_can_release_after_control_writer_never_started(self) -> None:
        context = self.context()
        context.child.exited.set()
        context._control_writers = [threading.Thread(target=lambda: None)]
        context.close()
        self.assertTrue(context.held.closed)
        self.assertTrue(context.job.closed)

    def test_abort_interrupts_wait_for_unresponsive_child(self) -> None:
        context = self.context()
        errors: list[BaseException] = []
        finished = threading.Event()

        def observe():
            try:
                context.observe()
            except BaseException as error:
                errors.append(error)
            finally:
                finished.set()

        worker = threading.Thread(target=observe)
        worker.start()
        try:
            self.assertTrue(context.child.waiting.wait(1))
            context.request_abort()
            prompt = finished.wait(.4)
        finally:
            context.child.exited.set()
            worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertTrue(prompt)
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], ContractError)
        self.assertEqual(errors[0].code, 'OwnershipOrRecoveryUnknown')

    def test_abort_interrupts_bind_write(self) -> None:
        context = self.context()
        entered, release, finished = threading.Event(), threading.Event(), threading.Event()
        errors: list[BaseException] = []

        def delayed_write(_stream, _raw, _deadline, **kwargs):
            entered.set()
            pulse = kwargs.get('pulse')
            if pulse is None:
                release.wait(3)
                return
            while not release.wait(.01):
                pulse()

        def bind():
            try:
                context.bind(1)
            except BaseException as error:
                errors.append(error)
            finally:
                finished.set()

        with patch.object(task20_io, 'bounded_write', delayed_write):
            worker = threading.Thread(target=bind)
            worker.start()
            try:
                self.assertTrue(entered.wait(1))
                context.request_abort()
                prompt = finished.wait(.4)
            finally:
                release.set()
                worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertTrue(prompt)
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], ContractError)
        self.assertEqual(errors[0].code, 'OwnershipOrRecoveryUnknown')

    def test_abort_interrupts_parent_reply_write(self) -> None:
        context = self.context()
        entered, release, finished = threading.Event(), threading.Event(), threading.Event()
        errors: list[BaseException] = []
        frame = {'event': 'parent_observation_request', 'jobId': 'job', 'runId': 'run',
                 'generation': 1, 'nonce': 'nonce', 'requestId': 1, 'parentRunId': 'parent',
                 'parentManifestSha256': 'fixture', 'challenge': 'fixture'}

        def delayed_write(_stream, _raw, _deadline, **kwargs):
            entered.set()
            pulse = kwargs.get('pulse')
            if pulse is None:
                release.wait(3)
                return
            while not release.wait(.01):
                pulse()

        def reply():
            try:
                context._parent_reply(frame)
            except BaseException as error:
                errors.append(error)
            finally:
                finished.set()

        identity = {'pid': 1, 'creationTime_100ns': 1, 'imagePath': 'fixture'}
        with (patch.object(task20_io, 'bounded_write', delayed_write),
              patch.object(task20_observer, 'caller_usage', return_value=identity)):
            worker = threading.Thread(target=reply)
            worker.start()
            try:
                self.assertTrue(entered.wait(1))
                context.request_abort()
                prompt = finished.wait(.4)
            finally:
                release.set()
                worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertTrue(prompt)
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], ContractError)
        self.assertEqual(errors[0].code, 'OwnershipOrRecoveryUnknown')

    def test_abort_interrupts_wait_for_capture_thread(self) -> None:
        context = self.context()
        context.child.exited.set()
        release = threading.Event()
        reader = JoiningThread(release)
        context._readers = [reader]
        errors: list[BaseException] = []
        finished = threading.Event()

        def observe():
            try:
                context.observe()
            except BaseException as error:
                errors.append(error)
            finally:
                finished.set()

        reader.start()
        worker = threading.Thread(target=observe)
        worker.start()
        try:
            self.assertTrue(reader.joining.wait(1))
            context.request_abort()
            prompt = finished.wait(.4)
        finally:
            release.set()
            worker.join(3)
            reader.join(3)
        self.assertFalse(worker.is_alive())
        self.assertFalse(reader.is_alive())
        self.assertTrue(prompt)
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], ContractError)
        self.assertEqual(errors[0].code, 'OwnershipOrRecoveryUnknown')


if __name__ == '__main__':
    unittest.main()
