"""Local Python-thread fixtures for the Task20 S3 bookkeeping boundary."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job, task20_context, task20_observer
from tools.cfd.task20_protocol import Deadline, Owner


class S3ThreadTests(unittest.TestCase):
    def finished_thread(self, name: str) -> threading.Thread:
        finished = threading.Event()
        thread = threading.Thread(target=finished.set, name=name)
        thread.start()
        self.assertTrue(finished.wait(2))
        end = time.monotonic() + 2
        while thread.is_alive() and time.monotonic() < end:
            time.sleep(.001)
        self.assertFalse(thread.is_alive())
        return thread

    def context(self) -> task20_context.RunContext:
        context = task20_context.RunContext.__new__(task20_context.RunContext)
        context.caller = SimpleNamespace(_read_threads=[], check_job=lambda: {'activeProcesses': [os.getpid()]})
        context.threads = context.caller._read_threads
        context.exchanges = []
        context._drained_threads = None
        context._drained_thread_identities = None
        context._authority_exchange = object()
        context.state = task20_context.SealState.NATIVE_CHECKED
        context.deadline = Deadline(time.monotonic() + 10, 0)
        context.check = lambda: None
        context.root_bindings = lambda: {'fixture': 'root'}
        context.root_binding_hash = contracts.digest(contracts.encoded(context.root_bindings()))
        context.self_owner = {'fixture': 'coordinator'}
        context.native_actors = {}
        return context

    def test_s3_joins_each_original_dead_thread_without_waiting(self) -> None:
        context = self.context()
        registered = self.finished_thread('registered')
        caller_later = self.finished_thread('caller-later')
        channel_thread = self.finished_thread('channel')
        context.register_thread(registered)
        context.caller._read_threads.append(caller_later)
        context.exchanges.append(SimpleNamespace(
            threads=[channel_thread], observation=SimpleNamespace(read=lambda: {'pid': 42})))
        calls = []
        actual_join = threading.Thread.join

        def observe_join(thread, timeout=None):
            calls.append((thread, timeout))
            return actual_join(thread, timeout)

        with patch.object(threading.Thread, 'join', new=observe_join):
            snapshot = context.drain_payload()
        expected = [registered, caller_later, channel_thread]
        self.assertEqual(calls, [(thread, 0) for thread in expected])
        self.assertEqual(snapshot['threads'], [
            {'name': thread.name, 'nativeId': thread.native_id, 'joined': True} for thread in expected])
        self.assertEqual(context.state, task20_context.SealState.SEAL_ONLY)

    def test_original_caller_thread_registry_remains_live_after_construction(self) -> None:
        first = self.finished_thread('caller-before-context')
        later = self.finished_thread('caller-after-context')
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))

        class FakeCaller:
            def __init__(self):
                self.owner = owner
                self.deadline = Deadline(time.monotonic() + 10, 0)
                self.started = time.monotonic()
                self._read_threads = [first]

            def check(self):
                return None

        class FakeWriter:
            def __init__(self, root, claim):
                self.root = root
                self.run_id, self.generation, self.nonce = owner.run_id, owner.generation, owner.nonce
                self.service_handles = {'service-control/active.claim': claim}
                self.paths = {}

        with tempfile.TemporaryDirectory(prefix='task20-s3-context-') as directory:
            root = Path(directory)
            job_path = root / 'job.json'
            job_path.write_bytes(contracts.encoded({**{k: owner.frame()[k]
                for k in ('jobId', 'runId', 'generation')},
                'budget': {'cancelGrace_s': 5, 'log_bytes': 4096}}))
            binding = {'nonce': owner.nonce, 'windowsRoot': str(root), 'lease_s': 1, 'stopSealReserve_s': 1}
            with (root / 'claim').open('w+b') as claim:
                claim.write(contracts.encoded(owner.frame()))
                claim.flush()
                caller = FakeCaller()
                writer = FakeWriter(root / owner.run_id, claim)
                pin = lambda _path: SimpleNamespace(close=lambda: None)
                with patch.object(task20_context, 'CallerLink', FakeCaller), \
                        patch.object(job, 'LogicalWriter', FakeWriter), \
                        patch.object(job, 'native_owner', return_value={'fixture': 'owner'}), \
                        patch.object(task20_observer, 'current_identity', return_value={'fixture': 'identity'}), \
                        patch.object(task20_context, 'load_configuration',
                                     return_value=SimpleNamespace(stop_bound_s=1)), \
                        patch.object(task20_context, 'PinnedDirectory', side_effect=pin), \
                        patch.object(task20_context, 'SharedLogs') as shared_logs:
                    context = task20_context.RunContext(writer, job_path, binding, caller)
                    self.addCleanup(context.close)
                    shared_logs.assert_called_once_with(writer, 4096, deadline=context.read_deadline)
                    caller._read_threads.append(later)
                    self.assertIs(context.threads, caller._read_threads)
                    self.assertEqual(context.threads, [first, later])

    def test_s3_rejects_unstarted_active_or_duplicate_threads(self) -> None:
        never_started = threading.Thread(target=lambda: None)
        active_release = threading.Event()
        active_ready = threading.Event()

        def wait_for_release():
            active_ready.set()
            active_release.wait()

        active = threading.Thread(target=wait_for_release)
        active.start()
        try:
            self.assertTrue(active_ready.wait(2))
            duplicate = self.finished_thread('duplicate')
            for name, threads in (('unstarted', [never_started]), ('active', [active]),
                                  ('duplicate', [duplicate, duplicate])):
                with self.subTest(case=name):
                    context = self.context()
                    context.threads.extend(threads)
                    with self.assertRaises(contracts.ContractError):
                        context.drain_payload()
                    self.assertEqual(context.state, task20_context.SealState.NATIVE_CHECKED)
                    self.assertIsNone(context._drained_threads)
        finally:
            active_release.set()
            active.join(timeout=3)
            self.assertFalse(active.is_alive())

    def test_s3_join_failure_and_expired_deadline_do_not_create_a_receipt(self) -> None:
        thread = self.finished_thread('join-error')
        context = self.context()
        context.threads.append(thread)
        with patch.object(threading.Thread, 'join', side_effect=RuntimeError('join failed')):
            with self.assertRaises(contracts.ContractError):
                context.drain_payload()
        self.assertEqual(context.state, task20_context.SealState.NATIVE_CHECKED)
        self.assertIsNone(context._drained_threads)

        context.deadline = Deadline(time.monotonic() - .01, 0)
        with self.assertRaises(contracts.ContractError) as failure:
            context.drain_payload()
        self.assertEqual(failure.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(context.state, task20_context.SealState.NATIVE_CHECKED)

    def test_s3_rejects_a_thread_registered_during_join(self) -> None:
        context = self.context()
        context.threads.append(self.finished_thread('first'))
        late = self.finished_thread('late')
        actual_join = threading.Thread.join

        def append_during_join(thread, timeout=None):
            actual_join(thread, timeout)
            context.caller._read_threads.append(late)

        with patch.object(threading.Thread, 'join', new=append_during_join):
            with self.assertRaises(contracts.ContractError):
                context.drain_payload()
        self.assertEqual(context.state, task20_context.SealState.NATIVE_CHECKED)
        self.assertIsNone(context._drained_threads)

    def test_sealing_rejects_late_or_replaced_original_thread_objects(self) -> None:
        for mutation in ('late', 'replacement', 'reordered', 'identity'):
            with self.subTest(mutation=mutation):
                context = self.context()
                first = self.finished_thread('first')
                second = self.finished_thread('second')
                context.threads.extend((first, second))
                context.drain_payload()
                if mutation == 'late':
                    context.caller._read_threads.append(self.finished_thread('late'))
                elif mutation == 'replacement':
                    context.threads[0] = self.finished_thread('replacement')
                elif mutation == 'reordered':
                    context.threads.reverse()
                else:
                    first.name = 'changed-after-drain'
                with self.assertRaises(contracts.ContractError):
                    context.drained_threads()

    def test_live_context_check_rejects_threads_added_after_drain(self) -> None:
        context = self.context()
        context.threads.append(self.finished_thread('before'))
        context.drain_payload()
        context.threads.append(self.finished_thread('after'))
        context._closed = False
        context.pid = os.getpid()
        context.check = task20_context.RunContext.check.__get__(context)
        with patch.object(job, 'native_owner', return_value=context.self_owner):
            with self.assertRaises(contracts.ContractError):
                context.check()


if __name__ == '__main__':
    unittest.main()
