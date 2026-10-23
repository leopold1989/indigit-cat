import json
import ctypes
import sys
import unittest
from unittest.mock import patch
from types import SimpleNamespace

import win32api
import win32con
import win32event
import win32process

from support import workspace
from tools.mcp_lab.candidate import Candidate
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.files import seal, sha256
from tools.mcp_lab.native_process import run_managed
from tools.mcp_lab.process_identity import process_identity
from dependencies import VEHICLE_CLI, requires


class ReceiptTests(unittest.TestCase):
    @requires(VEHICLE_CLI)
    def test_job_member_image_unknown_keeps_real_identity_and_strict_root(self):
        root = workspace(self)
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)

        def denied_image(*_):
            ctypes.set_last_error(5)
            return 0

        proxy = SimpleNamespace(GetProcessTimes=kernel.GetProcessTimes, QueryFullProcessImageNameW=denied_image)

        def observation(pid, handle, *, allow_unknown_image=False):
            if allow_unknown_image:
                with patch('tools.mcp_lab.process_identity.ctypes.WinDLL', return_value=proxy):
                    return process_identity(pid, handle, allow_unknown_image=True)
            return process_identity(pid, handle)

        def created(identity):
            handle = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION, False, identity['pid'])
            try:
                with patch('tools.mcp_lab.process_identity.ctypes.WinDLL', return_value=proxy):
                    with self.assertRaises(PermissionError):
                        process_identity(identity['pid'], int(handle))
            finally:
                handle.Close()

        with patch('tools.mcp_lab.native_process.process_identity', observation):
            result = run_managed([str(Candidate.capture().cli), '--help'], root, 'image-query-fault', created, lambda: None)
        self.assertTrue(result['complete'])
        self.assertTrue(result['executableHash'])
        self.assertTrue(result['controlledIdentities'])
        self.assertTrue(all(item['executableHash'] is None and item['creationFileTime'] > 0
                            and item['exitConfirmed'] for item in result['controlledIdentities']))
        self.assertEqual(result['activeAfterCleanup'], 0)

    @requires(VEHICLE_CLI)
    def test_native_complete_requires_final_exit_confirmation(self):
        root = workspace(self)
        candidate = Candidate.capture()
        actual_wait = win32event.WaitForSingleObject
        identity = {}

        def unavailable_confirmation(handle, milliseconds):
            if milliseconds == 5000:
                return win32con.WAIT_TIMEOUT
            return actual_wait(handle, milliseconds)

        with patch('tools.mcp_lab.native_process.win32event.WaitForSingleObject', unavailable_confirmation):
            with self.assertRaises(LabError) as caught:
                run_managed([str(candidate.cli), '--help'], root, 'unconfirmed', identity.update, lambda: None)
        self.assertEqual(caught.exception.code, 'process_exit_unconfirmed')
        receipt = json.loads((root / 'unconfirmed.process.json').read_bytes())
        self.assertEqual(receipt['nativeExitCode'], 0)
        self.assertFalse(receipt['rootExitConfirmed'])
        self.assertFalse(receipt['complete'])
        self.assertEqual(receipt['activeAfterCleanup'], 0)
        # Only the final observation was faulted; independently verify the real OS process is gone.
        cleanup = []
        for item in receipt['controlledIdentities']:
            try:
                handle = win32api.OpenProcess(win32con.SYNCHRONIZE | win32con.PROCESS_QUERY_LIMITED_INFORMATION, False, item['pid'])
            except win32api.error as error:
                self.assertEqual(error.winerror, 87)
                cleanup.append(item | {'independentObservation': 'absent'})
            else:
                try:
                    self.assertEqual(actual_wait(handle, 5000), win32con.WAIT_OBJECT_0)
                    self.assertNotEqual(win32process.GetExitCodeProcess(handle), win32con.STILL_ACTIVE)
                    cleanup.append(item | {'independentObservation': 'exited'})
                finally:
                    handle.Close()
        seal(root / 'fault-cleanup.json', canonical(cleanup))
        normal = root / 'normal'
        normal.mkdir()
        result = run_managed([str(candidate.cli), '--help'], normal, 'help', lambda _: None, lambda: None)
        self.assertTrue(result['complete'])
        self.assertTrue(result['rootExitConfirmed'])
        self.assertTrue(all(i['exitConfirmed'] for i in result['controlledIdentities']))

    def test_job_memory_limit_rejects_real_allocation(self):
        root = workspace(self)
        code = "import sys,json\nchunks=[]\ntry:\n for _ in range(16): chunks.append(bytearray(8*1024*1024))\nexcept MemoryError:\n print(json.dumps({'allocatedBytes':len(chunks)*8*1024*1024,'allocationRefused':True}),flush=True);sys.exit(31)\nprint(json.dumps({'allocatedBytes':len(chunks)*8*1024*1024,'allocationRefused':False}),flush=True)\n"
        result = run_managed([sys.executable, '-c', code], root, 'memory', lambda _: None, lambda: None,
                             memory_bytes=64 * 1024 * 1024, wall_s=15)
        self.assertEqual(result['nativeExitCode'], 31)
        self.assertFalse(result['complete'])
        output = json.loads((root / 'memory.stdout').read_bytes())
        self.assertTrue(output['allocationRefused'])
        self.assertLess(output['allocatedBytes'], 64 * 1024 * 1024)
        self.assertEqual(result['limits']['jobMemoryBytes'], 64 * 1024 * 1024)
        self.assertGreater(result['peakJobMemoryBytes'], 0)
        self.assertEqual(result['activeAfterCleanup'], 0)
        self.assertTrue(result['rootExitConfirmed'])
        control = root / 'wide-control'
        control.mkdir()
        result = run_managed([sys.executable, '-c', code], control, 'memory', lambda _: None, lambda: None,
                             memory_bytes=256 * 1024 * 1024, wall_s=15)
        self.assertEqual(result['nativeExitCode'], 0)
        self.assertTrue(result['complete'])
        self.assertEqual(json.loads((control / 'memory.stdout').read_bytes()),
                         {'allocatedBytes': 128 * 1024 * 1024, 'allocationRefused': False})

    @requires(VEHICLE_CLI)
    def test_existing_output_and_sealed_artifact_are_never_overwritten(self):
        root = workspace(self)
        path = root / 'help.stdout'
        path.write_bytes(b'previous immutable output' * 200)
        digest = sha256(path)
        with self.assertRaises(LabError):
            run_managed([str(Candidate.capture().cli), '--help'], root, 'help', lambda _: None, lambda: None, log_bytes=64)
        self.assertEqual(sha256(path), digest)
        receipt = json.loads((root / 'help.process.json').read_bytes())
        self.assertFalse(receipt['complete'])
        self.assertNotIn('pid', receipt)
        self.assertEqual(receipt['activeAfterCleanup'], 0)
        artifact = root / 'immutable.json'
        seal(artifact, b'original')
        with self.assertRaises(LabError) as caught:
            seal(artifact, b'replacement')
        self.assertEqual(caught.exception.code, 'idempotency_conflict')
        self.assertEqual(artifact.read_bytes(), b'original')
