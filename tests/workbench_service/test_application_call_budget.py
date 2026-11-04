"""Per-operation wait budget of the single job-owner actor (EXEC-REV-003)."""
from __future__ import annotations

from concurrent.futures import TimeoutError
import threading
import unittest
from unittest import mock

from tools.workbench_service import application
from tools.workbench_service.application import Application


class SlowActor:
    """Completes every queued call after a fixed delay, like a long export verification."""

    def __init__(self, delay: float) -> None:
        self.calls = self
        self.delay = delay

    def put(self, call: application.Call, timeout: float) -> None:
        threading.Timer(self.delay, call.future.set_result, ({'operation': call.operation},)).start()


class CallBudgetTest(unittest.TestCase):
    def test_export_operations_wait_beyond_the_ordinary_call_budget(self) -> None:
        self.assertEqual(application.CALL_SECONDS, 15)
        self.assertEqual(application.EXPORT_CALL_SECONDS, 300)
        self.assertEqual(application.EXPORT_OPERATIONS, {'export', 'exportRead', 'exportRecover', 'exportContext'})
        with mock.patch.object(application, 'CALL_SECONDS', .05), mock.patch.object(application, 'EXPORT_CALL_SECONDS', 2):
            for operation in sorted(application.EXPORT_OPERATIONS):
                self.assertEqual(Application.invoke(SlowActor(.3), operation, 'run_a'), {'operation': operation})
            for operation in ('status', 'command', 'artifact'):
                with self.assertRaises(TimeoutError):
                    Application.invoke(SlowActor(.3), operation, 'run_a')


if __name__ == '__main__':
    unittest.main()
