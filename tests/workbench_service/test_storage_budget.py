import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.mcp_lab.errors import LabError
from tools.mcp_lab.native_rpc import NativeRpc
from tools.workbench_service.application import Worker


class WorkerStorageBudgetTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        directory = Path(temporary.name) / 'native'
        directory.mkdir()
        self.journal = directory / 'stdout.ndjson'
        self.journal.write_bytes(b'old')
        self.limit = 2147483648
        self.worker = Worker.__new__(Worker)
        self.worker.directory = directory
        self.worker.limit_applied = True
        self.worker.job = None
        self.worker.resources = {'packageBytes': self.limit}
        self.worker.run_deadline = time.monotonic() + 60
        self.worker.stdout = object()
        self.worker.pending = bytearray()

    def reported_size(self, size):
        real_stat = os.stat

        def stat(path, *args, **kwargs):
            result = real_stat(path, *args, **kwargs)
            if Path(path) == self.journal:
                values = list(result)
                values[6] = size
                return os.stat_result(values)
            return result

        return patch('os.stat', side_effect=stat)

    def test_limit_rejects_only_above_two_gib(self):
        with self.reported_size(self.limit):
            self.worker.limits()
        with self.reported_size(self.limit + 1):
            with self.assertRaises(LabError) as caught:
                self.worker.limits()
        self.assertEqual(caught.exception.code, 'resource_exhausted')

    def test_limit_detects_actual_journal_growth(self):
        self.worker.resources['packageBytes'] = 3
        self.worker.limits()
        with self.journal.open('ab') as stream:
            stream.write(b'x')
        with self.assertRaises(LabError) as caught:
            self.worker.limits()
        self.assertEqual(caught.exception.code, 'resource_exhausted')

    def test_drain_checks_incoming_bytes_before_writing(self):
        with patch.object(NativeRpc, 'drain', return_value=b'x') as drain:
            with self.reported_size(self.limit):
                with self.assertRaises(LabError) as caught:
                    self.worker.drain(self.worker.stdout)
            drain.assert_called_once_with(self.worker.stdout, max_bytes=262144)
            self.assertEqual(caught.exception.code, 'resource_exhausted')
            self.assertEqual(self.journal.read_bytes(), b'old')
            self.worker.pending = bytearray(1048576)
            with self.reported_size(self.limit - 1):
                self.assertEqual(self.worker.drain(self.worker.stdout), b'x')
            drain.assert_called_with(self.worker.stdout, max_bytes=1)
        self.assertEqual(self.journal.read_bytes(), b'oldx')

    def test_drain_checks_actual_journal_growth(self):
        self.worker.resources['packageBytes'] = 4
        with patch.object(NativeRpc, 'drain', return_value=b'x'):
            self.assertEqual(self.worker.drain(self.worker.stdout), b'x')
            with self.assertRaises(LabError) as caught:
                self.worker.drain(self.worker.stdout)
        self.assertEqual(caught.exception.code, 'resource_exhausted')
        self.assertEqual(self.journal.read_bytes(), b'oldx')


if __name__ == '__main__':
    unittest.main()
