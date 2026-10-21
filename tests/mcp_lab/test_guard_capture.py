import json
import sys
import unittest

from support import workspace
from tools.mcp_lab.guard_capture import CaptureSpec, capture


class CaptureTests(unittest.TestCase):
    def test_timeout_terminates_child_tree_and_drains_memory_pipes(self):
        root = workspace(self)
        code = "import subprocess,sys,time;subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)']);time.sleep(60)"
        result = capture(CaptureSpec((sys.executable, '-c', code), root, 'timeout', 1))
        self.assertTrue(result.receipt['timedOut'])
        self.assertFalse(result.receipt['complete'])
        self.assertEqual(result.receipt['activeAfterCleanup'], 0)
        self.assertTrue(result.receipt['threadsStopped'])
        self.assertTrue(all(i['exitConfirmed'] for i in result.receipt['controlledIdentities']))
        self.assertGreaterEqual(len(result.receipt['controlledIdentities']), 2)

    def test_output_cap_is_failure_with_no_raw_secret_file(self):
        root = workspace(self)
        secret = 'fake-sensitive-capture-output-7ea645'
        code = "print('-'.join(('fake','sensitive','capture','output','7ea645'))*2000)"
        result = capture(CaptureSpec((sys.executable, '-c', code), root, 'bounded', 5))
        self.assertFalse(result.receipt['complete'])
        self.assertLessEqual(len(result.stdout), 16384)
        self.assertFalse(any(secret.encode() in p.read_bytes() for p in root.iterdir() if p.is_file()))
