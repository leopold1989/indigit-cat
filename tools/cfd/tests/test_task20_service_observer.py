"""Contract tests for the service-owned Task20 observer adapter."""
from __future__ import annotations

import copy
from pathlib import Path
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


if __name__ == '__main__':
    unittest.main()
