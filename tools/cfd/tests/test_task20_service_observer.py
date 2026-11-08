"""Contract tests for the service-owned Task20 observer adapter."""
from __future__ import annotations

import copy
from pathlib import Path
import threading
import time
import unittest
from unittest.mock import patch

from tools.cfd import task20_service_observer
from tools.cfd.contracts import ContractError


class FakeContext:
    instances: list['FakeContext'] = []

    def __init__(self, job_path: Path, action: str, *, parent=None) -> None:
        self.job_path = job_path
        self.action = action
        self.parent = parent
        self.value = {'jobId': 'job-' + action, 'runId': 'run-' + str(len(FakeContext.instances)),
                      'generation': len(FakeContext.instances)}
        self.request_id = None
        self.closed = False
        self._closed = False
        self.aborted = False
        self.abort_first_request_s = None
        self.observed = False
        FakeContext.instances.append(self)

    def bind(self, request_id: int) -> None:
        self.request_id = request_id

    def observe(self) -> dict:
        self.observed = True
        return {'execution': 'complete', 'requestId': self.request_id, 'runId': self.value['runId']}

    def close(self) -> None:
        self.closed = True
        self._closed = True

    def request_abort(self, first_request_s=None) -> None:
        self.aborted = True
        self.abort_first_request_s = first_request_s


class ServiceObserverTests(unittest.TestCase):
    def setUp(self) -> None:
        FakeContext.instances.clear()
        self.patch = patch.object(task20_service_observer, 'ObserverContext', FakeContext)
        self.patch.start()
        self.observer = task20_service_observer.ServiceObserver()

    def tearDown(self) -> None:
        self.observer.close()
        self.patch.stop()

    def test_start_observe_retains_parent(self) -> None:
        job = Path('C:/fixtures/job.json')
        started = self.observer.start(job, 'start', request_id=1)
        self.assertEqual(started['requestId'], 1)
        self.assertIsNone(started['parentRunId'])
        result = self.observer.observe()
        self.assertTrue(result['execution'] == 'complete')
        parent = self.observer.last_verified_parent()
        self.assertIsNotNone(parent)
        self.assertTrue(FakeContext.instances[0].observed)
        second = self.observer.start(job, 'continue', request_id=2)
        self.assertEqual(second['parentRunId'], parent.value['runId'])
        self.assertIs(FakeContext.instances[1].parent, parent)
        with self.assertRaises(ContractError):
            self.observer.start(job, 'continue', request_id=3)

    def test_close_aborts_active_and_completed(self) -> None:
        self.observer.start(Path('C:/fixtures/job.json'), 'start', request_id=1)
        active = FakeContext.instances[0]
        self.observer.abort()
        self.assertTrue(active.closed)
        self.assertIsNone(self.observer.last_verified_parent())
        self.observer.start(Path('C:/fixtures/job.json'), 'start', request_id=2)
        completed = FakeContext.instances[1]
        self.observer.observe()
        self.observer.close()
        self.assertTrue(completed.closed)
        self.assertEqual(self.observer.status()['completedObservations'], 0)

    def test_invalid_identity_and_serialization_are_refused(self) -> None:
        with self.assertRaises(ContractError):
            self.observer.start(Path('C:/fixtures/job.json'), 'start', request_id=0)
        with self.assertRaises(ContractError):
            copy.copy(self.observer)
        with self.assertRaises(ContractError):
            self.observer.__reduce__()
        self.assertEqual(self.observer.status()['httpMcpTransportIntegrated'], False)
        self.assertEqual(self.observer.status()['nativeAllActorCoverage'], False)

    def test_observe_failure_does_not_retain_a_parent(self) -> None:
        class Failing(FakeContext):
            def observe(self) -> dict:
                raise ContractError('OwnershipOrRecoveryUnknown', '', 'fake failure')
        with patch.object(task20_service_observer, 'ObserverContext', Failing):
            self.observer.start(Path('C:/fixtures/job.json'), 'start', request_id=1)
            with self.assertRaises(ContractError):
                self.observer.observe()
        self.assertIsNone(self.observer.last_verified_parent())
        self.assertIsNone(self.observer.status()['activeRunId'])
        self.assertIsNotNone(self.observer.status()['lastError'])

    def test_abort_during_construction_prevents_binding(self) -> None:
        entered, release, aborted = threading.Event(), threading.Event(), threading.Event()
        errors, results = [], []

        class SlowConstruction(FakeContext):
            def __init__(self, *args, **kwargs):
                entered.set()
                if not release.wait(3):
                    raise TimeoutError('fixture construction did not release')
                super().__init__(*args, **kwargs)

        def start():
            try:
                results.append(self.observer.start(Path('C:/fixtures/job.json'), 'start', request_id=1))
            except BaseException as error:
                errors.append(error)

        def abort():
            self.observer.abort()
            aborted.set()

        with patch.object(task20_service_observer, 'ObserverContext', SlowConstruction):
            starter = threading.Thread(target=start)
            stopper = threading.Thread(target=abort)
            starter.start()
            self.assertTrue(entered.wait(1))
            stopper.start()
            prompt = aborted.wait(1)
            release.set()
            starter.join(3)
            stopper.join(3)
        self.assertFalse(starter.is_alive())
        self.assertFalse(stopper.is_alive())
        self.assertTrue(prompt)
        self.assertFalse(results)
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], ContractError)
        self.assertEqual(errors[0].code, 'OwnershipOrRecoveryUnknown')
        self.assertTrue(FakeContext.instances[0].closed)
        self.assertIsNone(FakeContext.instances[0].request_id)

    def test_abort_during_construction_keeps_the_first_request_time(self) -> None:
        entered, release = threading.Event(), threading.Event()
        errors = []

        class SlowConstruction(FakeContext):
            def __init__(self, *args, **kwargs):
                entered.set()
                if not release.wait(3):
                    raise TimeoutError('fixture construction did not release')
                super().__init__(*args, **kwargs)

        def start():
            try:
                self.observer.start(Path('C:/fixtures/job.json'), 'start', request_id=1)
            except BaseException as error:
                errors.append(error)

        with patch.object(task20_service_observer, 'ObserverContext', SlowConstruction):
            starter = threading.Thread(target=start)
            starter.start()
            try:
                self.assertTrue(entered.wait(1))
                before = time.monotonic()
                self.observer.abort()
                after = time.monotonic()
                time.sleep(.1)
            finally:
                release.set()
                starter.join(3)
        self.assertFalse(starter.is_alive())
        self.assertEqual(len(errors), 1)
        context = FakeContext.instances[0]
        self.assertTrue(context.closed)
        self.assertIsNotNone(context.abort_first_request_s)
        self.assertLessEqual(before, context.abort_first_request_s)
        self.assertLessEqual(context.abort_first_request_s, after)

    def test_abort_during_bind_prevents_success(self) -> None:
        entered, release, aborted = threading.Event(), threading.Event(), threading.Event()
        errors, results = [], []

        class SlowBind(FakeContext):
            def bind(self, request_id):
                entered.set()
                if not release.wait(3):
                    raise TimeoutError('fixture bind did not release')
                super().bind(request_id)

            def request_abort(self, first_request_s=None):
                super().request_abort(first_request_s)
                release.set()

        def start():
            try:
                results.append(self.observer.start(Path('C:/fixtures/job.json'), 'start', request_id=1))
            except BaseException as error:
                errors.append(error)

        def abort():
            self.observer.abort()
            aborted.set()

        with patch.object(task20_service_observer, 'ObserverContext', SlowBind):
            starter = threading.Thread(target=start)
            stopper = threading.Thread(target=abort)
            starter.start()
            self.assertTrue(entered.wait(1))
            stopper.start()
            prompt = aborted.wait(1)
            release.set()
            starter.join(3)
            stopper.join(3)
        self.assertFalse(starter.is_alive())
        self.assertFalse(stopper.is_alive())
        self.assertTrue(prompt)
        self.assertFalse(results)
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], ContractError)
        self.assertEqual(errors[0].code, 'OwnershipOrRecoveryUnknown')
        self.assertTrue(FakeContext.instances[0].closed)

    def test_abort_during_observe_cannot_retain_success(self) -> None:
        entered, release, aborted = threading.Event(), threading.Event(), threading.Event()
        errors, results = [], []

        class SlowObserve(FakeContext):
            def observe(self):
                entered.set()
                if not release.wait(3):
                    raise TimeoutError('fixture observation did not release')
                return super().observe()

            def request_abort(self, first_request_s=None):
                super().request_abort(first_request_s)
                release.set()

        def observe():
            try:
                results.append(self.observer.observe())
            except BaseException as error:
                errors.append(error)

        def abort():
            self.observer.abort()
            aborted.set()

        with patch.object(task20_service_observer, 'ObserverContext', SlowObserve):
            self.observer.start(Path('C:/fixtures/job.json'), 'start', request_id=1)
            active = FakeContext.instances[0]
            observer = threading.Thread(target=observe)
            stopper = threading.Thread(target=abort)
            observer.start()
            self.assertTrue(entered.wait(1))
            stopper.start()
            prompt = aborted.wait(1)
            release.set()
            observer.join(3)
            stopper.join(3)
        self.assertFalse(observer.is_alive())
        self.assertFalse(stopper.is_alive())
        self.assertTrue(prompt)
        self.assertFalse(results)
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], ContractError)
        self.assertEqual(errors[0].code, 'OwnershipOrRecoveryUnknown')
        self.assertTrue(active.closed)
        self.assertIsNone(self.observer.last_verified_parent())

    def test_status_and_duplicate_observe_do_not_wait_for_observation(self) -> None:
        entered, release = threading.Event(), threading.Event()
        status_done, duplicate_done = threading.Event(), threading.Event()
        statuses, errors, first = [], [], []

        class SlowObserve(FakeContext):
            def observe(self):
                entered.set()
                if not release.wait(3):
                    raise TimeoutError('fixture observation did not release')
                return super().observe()

        def observe():
            first.append(self.observer.observe())

        def status():
            statuses.append(self.observer.status())
            status_done.set()

        def duplicate():
            try:
                self.observer.observe()
            except BaseException as error:
                errors.append(error)
            finally:
                duplicate_done.set()

        with patch.object(task20_service_observer, 'ObserverContext', SlowObserve):
            self.observer.start(Path('C:/fixtures/job.json'), 'start', request_id=1)
            original = threading.Thread(target=observe)
            reader = threading.Thread(target=status)
            second = threading.Thread(target=duplicate)
            original.start()
            self.assertTrue(entered.wait(1))
            reader.start()
            second.start()
            status_prompt = status_done.wait(1)
            duplicate_prompt = duplicate_done.wait(1)
            release.set()
            original.join(3)
            reader.join(3)
            second.join(3)
        self.assertFalse(any(thread.is_alive() for thread in (original, reader, second)))
        self.assertTrue(status_prompt)
        self.assertTrue(duplicate_prompt)
        self.assertEqual(statuses[0]['activeRequestId'], 1)
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], ContractError)
        self.assertEqual(errors[0].code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(len(first), 1)

    def test_aborted_start_reserves_the_slot_until_construction_returns(self) -> None:
        entered, release = threading.Event(), threading.Event()
        errors = []

        class SlowConstruction(FakeContext):
            def __init__(self, *args, **kwargs):
                entered.set()
                if not release.wait(3):
                    raise TimeoutError('fixture construction did not release')
                super().__init__(*args, **kwargs)

        def start():
            try:
                self.observer.start(Path('C:/fixtures/job.json'), 'start', request_id=1)
            except BaseException as error:
                errors.append(error)

        with patch.object(task20_service_observer, 'ObserverContext', SlowConstruction):
            starter = threading.Thread(target=start)
            starter.start()
            try:
                self.assertTrue(entered.wait(1))
                self.observer.abort()
                status = self.observer.status()
                self.assertTrue(status['operationStarting'])
                self.assertTrue(status['abortRequested'])
                with self.assertRaises(ContractError):
                    self.observer.start(Path('C:/fixtures/job.json'), 'start', request_id=2)
            finally:
                release.set()
                starter.join(3)
        self.assertFalse(starter.is_alive())
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].code, 'OwnershipOrRecoveryUnknown')
        self.assertIsNone(FakeContext.instances[0].request_id)
        self.assertTrue(FakeContext.instances[0].closed)

    def test_aborted_observation_reserves_the_slot_until_it_unwinds(self) -> None:
        entered, release = threading.Event(), threading.Event()
        errors = []

        class SlowObserve(FakeContext):
            def observe(self):
                entered.set()
                if not release.wait(3):
                    raise TimeoutError('fixture observation did not release')
                return super().observe()

        def observe():
            try:
                self.observer.observe()
            except BaseException as error:
                errors.append(error)

        with patch.object(task20_service_observer, 'ObserverContext', SlowObserve):
            self.observer.start(Path('C:/fixtures/job.json'), 'start', request_id=1)
            worker = threading.Thread(target=observe)
            worker.start()
            try:
                self.assertTrue(entered.wait(1))
                self.observer.abort()
                status = self.observer.status()
                self.assertTrue(status['observationInProgress'])
                self.assertTrue(status['abortRequested'])
                self.assertFalse(FakeContext.instances[0].closed)
                with self.assertRaises(ContractError):
                    self.observer.start(Path('C:/fixtures/job.json'), 'start', request_id=2)
            finally:
                release.set()
                worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].code, 'OwnershipOrRecoveryUnknown')
        self.assertIsNone(self.observer.last_verified_parent())

    def test_close_during_observe_never_retains_a_parent(self) -> None:
        entered, release = threading.Event(), threading.Event()
        errors, results = [], []

        class SlowObserve(FakeContext):
            def observe(self):
                entered.set()
                if not release.wait(3):
                    raise TimeoutError('fixture observation did not release')
                return super().observe()

            def request_abort(self, first_request_s=None):
                super().request_abort(first_request_s)
                release.set()

        def observe():
            try:
                results.append(self.observer.observe())
            except BaseException as error:
                errors.append(error)

        with patch.object(task20_service_observer, 'ObserverContext', SlowObserve):
            self.observer.start(Path('C:/fixtures/job.json'), 'start', request_id=1)
            worker = threading.Thread(target=observe)
            worker.start()
            try:
                self.assertTrue(entered.wait(1))
                self.observer.close()
            finally:
                release.set()
                worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertFalse(results)
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].code, 'OwnershipOrRecoveryUnknown')
        self.assertTrue(self.observer.status()['closed'])
        self.assertIsNone(self.observer.last_verified_parent())

    def test_close_defers_retained_parent_until_active_observation_unwinds(self) -> None:
        self.observer.start(Path('C:/fixtures/job.json'), 'start', request_id=1)
        self.observer.observe()
        parent = self.observer.last_verified_parent()
        entered, release = threading.Event(), threading.Event()
        errors = []

        class SlowObserve(FakeContext):
            def observe(self):
                entered.set()
                if not release.wait(3):
                    raise TimeoutError('fixture observation did not release')
                return super().observe()

        def observe():
            try:
                self.observer.observe()
            except BaseException as error:
                errors.append(error)

        with patch.object(task20_service_observer, 'ObserverContext', SlowObserve):
            self.observer.start(Path('C:/fixtures/job.json'), 'continue', request_id=2)
            active = FakeContext.instances[1]
            worker = threading.Thread(target=observe)
            worker.start()
            try:
                self.assertTrue(entered.wait(1))
                self.observer.close()
                self.assertTrue(active.aborted)
                self.assertFalse(active.closed)
                self.assertFalse(parent.closed)
                self.assertEqual(self.observer.status()['completedObservations'], 1)
                self.assertIsNone(self.observer.last_verified_parent())
            finally:
                release.set()
                worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].code, 'OwnershipOrRecoveryUnknown')
        self.assertTrue(active.closed)
        self.assertTrue(parent.closed)
        self.assertEqual(self.observer.status()['completedObservations'], 0)

    def test_failed_inflight_abort_preserves_original_until_retry(self) -> None:
        entered, release = threading.Event(), threading.Event()
        errors = []

        class FailingAbort(FakeContext):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.attempts = 0

            def observe(self):
                entered.set()
                if not release.wait(3):
                    raise TimeoutError('fixture observation did not release')
                return super().observe()

            def request_abort(self, first_request_s=None):
                self.attempts += 1
                if self.attempts == 1:
                    raise OSError('fixture termination failed')
                super().request_abort(first_request_s)

        def observe():
            try:
                self.observer.observe()
            except BaseException as error:
                errors.append(error)

        with patch.object(task20_service_observer, 'ObserverContext', FailingAbort):
            self.observer.start(Path('C:/fixtures/job.json'), 'start', request_id=1)
            worker = threading.Thread(target=observe)
            worker.start()
            try:
                self.assertTrue(entered.wait(1))
                with self.assertRaisesRegex(OSError, 'fixture termination failed'):
                    self.observer.abort()
                self.assertTrue(self.observer.status()['abortRequested'])
                self.assertEqual(self.observer.status()['activeRequestId'], 1)
                self.assertFalse(FakeContext.instances[0].closed)
                with self.assertRaises(ContractError):
                    self.observer.start(Path('C:/fixtures/job.json'), 'start', request_id=2)
                self.observer.abort()
                self.assertTrue(FakeContext.instances[0].aborted)
            finally:
                release.set()
                worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].code, 'OwnershipOrRecoveryUnknown')
        self.assertTrue(FakeContext.instances[0].closed)

    def test_failed_active_cleanup_keeps_parent_until_close_retry(self) -> None:
        self.observer.start(Path('C:/fixtures/job.json'), 'start', request_id=1)
        self.observer.observe()
        parent = self.observer.last_verified_parent()
        entered, release = threading.Event(), threading.Event()
        errors = []

        class FailingClose(FakeContext):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.attempts = 0

            def observe(self):
                entered.set()
                if not release.wait(3):
                    raise TimeoutError('fixture observation did not release')
                return super().observe()

            def close(self):
                self.attempts += 1
                if self.attempts == 1:
                    raise ContractError('OwnershipOrRecoveryUnknown', '', 'fixture capture still active')
                super().close()

        def observe():
            try:
                self.observer.observe()
            except BaseException as error:
                errors.append(error)

        with patch.object(task20_service_observer, 'ObserverContext', FailingClose):
            self.observer.start(Path('C:/fixtures/job.json'), 'continue', request_id=2)
            active = FakeContext.instances[1]
            worker = threading.Thread(target=observe)
            worker.start()
            try:
                self.assertTrue(entered.wait(1))
                self.observer.close()
            finally:
                release.set()
                worker.join(3)
            self.assertFalse(worker.is_alive())
            self.assertEqual(len(errors), 1)
            self.assertIn('fixture capture still active', str(errors[0]))
            self.assertEqual(self.observer.status()['activeRequestId'], 2)
            self.assertFalse(parent.closed)
            self.assertFalse(active.closed)
            self.observer.close()
            self.assertTrue(parent.closed)
            self.assertTrue(active.closed)
            self.assertIsNone(self.observer.status()['activeRequestId'])

    def test_failed_abort_close_keeps_original_active_for_retry(self) -> None:
        class FailingClose(FakeContext):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.attempts = 0

            def close(self):
                self.attempts += 1
                if self.attempts == 1:
                    raise OSError('fixture close failed')
                super().close()

        with patch.object(task20_service_observer, 'ObserverContext', FailingClose):
            self.observer.start(Path('C:/fixtures/job.json'), 'start', request_id=1)
            with self.assertRaisesRegex(OSError, 'fixture close failed'):
                self.observer.abort()
            status = self.observer.status()
            self.assertEqual(status['activeRequestId'], 1)
            self.assertTrue(status['abortRequested'])
            with self.assertRaises(ContractError):
                self.observer.start(Path('C:/fixtures/job.json'), 'start', request_id=2)
            with self.assertRaises(ContractError):
                self.observer.observe()
            self.observer.abort()
            self.assertIsNone(self.observer.status()['activeRunId'])


if __name__ == '__main__':
    unittest.main()
