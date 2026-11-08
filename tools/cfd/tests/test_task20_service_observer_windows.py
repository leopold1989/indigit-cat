"""Owned Windows child exercise; this is not native CFD cleanup evidence."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
import unittest

from tools.cfd.contracts import ContractError
from tools.cfd.task20_io import cancel_owned_io
from tools.cfd.task20_observer import HeldChild, ObserverContext
from tools.cfd.task20_observer_job import ObserverJob
from tools.cfd.task20_protocol import Deadline
from tools.cfd.task20_service_observer import ServiceObserver


@unittest.skipUnless(os.name == 'nt', 'Original Windows job and held child required')
class ServiceObserverWindowsTests(unittest.TestCase):
    def test_abort_interrupts_owned_blocked_bind_write(self) -> None:
        deadline = Deadline(time.monotonic() + 15, 0)
        job = ObserverJob({'memory_bytes': 268435456, 'cpuRate': 10000, 'activeProcesses': 1})
        child = held = context = filler = binder = None
        fill_results, fill_errors, bind_errors = [], [], []
        finished = threading.Event()
        try:
            child = subprocess.Popen(
                [sys.executable, '-I', '-S', '-B', '-c', 'import time; time.sleep(30)'],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                close_fds=True, creationflags=0x08000004)
            held = HeldChild(child, deadline)
            job.assign_resume(child)
            context = ObserverContext.__new__(ObserverContext)
            context.child, context.held, context.job = child, held, job
            context.deadline = deadline
            context.value = {'jobId': 'owned-job', 'runId': 'owned-child', 'generation': 1,
                             'budget': {'cancelGrace_s': 2}}
            context.binding = {'nonce': 'fixture'}
            context.started = time.monotonic()
            context._closed = False
            context._readers = []
            context._abort_lock = threading.Lock()
            context._abort_event = threading.Event()
            context._cleanup_deadline = None
            context._control_writers = []

            def fill():
                try:
                    fill_results.append(os.write(child.stdin.fileno(), b'x' * 4096))
                except OSError as error:
                    fill_errors.append(error)

            filler = threading.Thread(target=fill)
            filler.start()
            filler.join(2)
            self.assertFalse(filler.is_alive(), 'fixture pipe did not accept its first 4096 bytes')
            self.assertFalse(fill_errors)
            self.assertEqual(fill_results, [4096])

            def bind():
                try:
                    context.bind(1)
                except BaseException as error:
                    bind_errors.append(error)
                finally:
                    finished.set()

            binder = threading.Thread(target=bind)
            binder.start()
            end = time.monotonic() + 2
            writers = ()
            while time.monotonic() < end:
                with context._abort_lock:
                    writers = tuple(context._control_writers)
                if writers and writers[0].is_alive():
                    break
                time.sleep(.01)
            self.assertEqual(len(writers), 1)
            self.assertTrue(writers[0].is_alive())
            time.sleep(.1)
            self.assertTrue(writers[0].is_alive(), 'fixture did not block the original pipe writer')
            context.request_abort()
            self.assertTrue(finished.wait(3))
            binder.join(3)
            self.assertFalse(binder.is_alive())
            self.assertEqual(len(bind_errors), 1)
            self.assertIsInstance(bind_errors[0], ContractError)
            self.assertEqual(bind_errors[0].code, 'OwnershipOrRecoveryUnknown')
            self.assertFalse(writers[0].is_alive())
            self.assertIsNotNone(held._handle)
            self.assertIsNotNone(job.handle)
            child.wait(timeout=3)
            context.close()
            self.assertIsNone(held._handle)
            self.assertIsNone(job.handle)
        finally:
            if context is not None and not context._abort_event.is_set():
                context.request_abort()
            if child is not None and child.poll() is None:
                if job.handle is not None:
                    job.terminate()
                if child.poll() is None:
                    child.kill()
            if child is not None:
                child.wait(timeout=5)
            for thread in ([filler] if filler is not None else []) + (
                    list(context._control_writers) if context is not None else []):
                if thread.is_alive():
                    cancel_owned_io(thread)
                    thread.join(5)
            if binder is not None:
                binder.join(5)
            if held is not None:
                held.close()
            job.close()
            if child is not None:
                for stream in (child.stdin, child.stdout, child.stderr):
                    if stream is not None:
                        stream.close()

    def test_abort_closes_the_original_job_and_prevents_completion(self) -> None:
        deadline = Deadline(time.monotonic() + 15, 0)
        job = ObserverJob({'memory_bytes': 268435456, 'cpuRate': 10000, 'activeProcesses': 1})
        child = None
        held = None
        worker = None
        allow_return = threading.Event()
        service = ServiceObserver()
        try:
            child = subprocess.Popen(
                [sys.executable, '-I', '-S', '-B', '-c', 'import time; time.sleep(30)'],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                close_fds=True, creationflags=0x08000004)
            held = HeldChild(child, deadline)
            job.assign_resume(child)
            self.assertIsNone(child.poll())
            context = ObserverContext.__new__(ObserverContext)
            context.child, context.held, context.job = child, held, job
            context.deadline = deadline
            context.value = {'runId': 'owned-child', 'budget': {'cancelGrace_s': 5}}
            context.request_id = 1
            context._observed = False
            context._closed = False
            context._readers = []
            context._capture_error = None
            context._final_frame = None
            context._buffers = {'stdout': bytearray(), 'stderr': bytearray()}
            context._abort_lock = threading.Lock()
            context._abort_event = threading.Event()
            context._cleanup_deadline = None
            context._control_writers = []
            service._active = context
            waiting, exited = threading.Event(), threading.Event()
            real_wait = child.wait

            def watched_wait(*args, **kwargs):
                waiting.set()
                result = real_wait(*args, **kwargs)
                exited.set()
                if not allow_return.wait(5):
                    raise TimeoutError('fixture held wait return did not release')
                return result

            child.wait = watched_wait
            results, errors = [], []

            def observe():
                try:
                    results.append(service.observe())
                except BaseException as error:
                    errors.append(error)

            worker = threading.Thread(target=observe)
            worker.start()
            self.assertTrue(waiting.wait(3))
            service.abort()
            self.assertTrue(exited.wait(3))
            self.assertIsNotNone(job.handle)
            self.assertIsNotNone(held._handle)
            self.assertTrue(service.status()['observationInProgress'])
            allow_return.set()
            worker.join(5)
            self.assertFalse(worker.is_alive())
            self.assertIsNotNone(child.poll())
            self.assertIsNone(job.handle)
            self.assertFalse(results)
            self.assertEqual(len(errors), 1)
            self.assertIsInstance(errors[0], ContractError)
            self.assertEqual(errors[0].code, 'OwnershipOrRecoveryUnknown')
            self.assertIn('native cleanup is unconfirmed', str(errors[0]))
            self.assertIsNone(service.last_verified_parent())
        finally:
            allow_return.set()
            service.close()
            if held is not None:
                held.close()
            job.close()
            if child is not None:
                if child.poll() is None:
                    child.kill()
                child.wait(timeout=5)
                for stream in (child.stdin, child.stdout, child.stderr):
                    if stream is not None:
                        stream.close()
            if worker is not None:
                worker.join(5)

    def test_active_capture_retains_original_handles_until_joined(self) -> None:
        deadline = Deadline(time.monotonic() + 15, 0)
        job = ObserverJob({'memory_bytes': 268435456, 'cpuRate': 10000, 'activeProcesses': 1})
        child = None
        held = None
        reader = None
        release = threading.Event()
        try:
            child = subprocess.Popen(
                [sys.executable, '-I', '-S', '-B', '-c', 'import time; time.sleep(30)'],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                close_fds=True, creationflags=0x08000004)
            held = HeldChild(child, deadline)
            job.assign_resume(child)
            context = ObserverContext.__new__(ObserverContext)
            context.child, context.held, context.job = child, held, job
            context.deadline = deadline
            context.value = {'budget': {'cancelGrace_s': .05}}
            context._closed = False
            context._abort_lock = threading.Lock()
            context._abort_event = threading.Event()
            context._cleanup_deadline = None
            context._control_writers = []
            context.request_abort()
            child.wait(timeout=3)
            reader = threading.Thread(target=lambda: release.wait(5))
            reader.start()
            context._readers = [reader]
            with self.assertRaises(ContractError) as raised:
                context.close()
            self.assertEqual(raised.exception.code, 'OwnershipOrRecoveryUnknown')
            self.assertIn('capture did not join', raised.exception.reason)
            self.assertIsNotNone(held._handle)
            self.assertIsNotNone(job.handle)
            release.set()
            reader.join(3)
            self.assertFalse(reader.is_alive())
            context.close()
            self.assertIsNone(held._handle)
            self.assertIsNone(job.handle)
        finally:
            release.set()
            if reader is not None:
                reader.join(5)
            if held is not None:
                held.close()
            job.close()
            if child is not None:
                if child.poll() is None:
                    child.kill()
                child.wait(timeout=5)
                for stream in (child.stdin, child.stdout, child.stderr):
                    if stream is not None:
                        stream.close()


if __name__ == '__main__':
    unittest.main()
