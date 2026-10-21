import hashlib
import json
import sys
import unittest
from unittest.mock import patch

import pywintypes
import win32con
import win32file

from support import workspace
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.model_stdin import open_stdin
from tools.mcp_lab.native_process import run_managed


class ModelStdinTests(unittest.TestCase):
    def test_win32_read_error_closes_same_handle_without_gc(self):
        root = workspace(self)
        path = root / 'input.txt'
        path.write_bytes(b'sealed')
        held = []
        receipt = {'fault': 'real SetFilePointer(-1, FILE_BEGIN) on input handle', 'closedByFunction': False}
        def fail_read(handle, count):
            held.append(handle)
            return win32file.SetFilePointer(handle, -1, win32con.FILE_BEGIN)
        try:
            with patch('tools.mcp_lab.model_stdin.win32file.ReadFile', side_effect=fail_read):
                with self.assertRaises(pywintypes.error):
                    open_stdin(path, root, hashlib.sha256(b'sealed').hexdigest(), pywintypes.SECURITY_ATTRIBUTES())
            try:
                win32file.GetFileSize(held[0])
            except pywintypes.error as error:
                receipt['closedByFunction'] = error.winerror == 6
            self.assertTrue(receipt['closedByFunction'])
        finally:
            for handle in held:
                handle.Close()
            receipt['explicitFinalCloseDone'] = True
            (root / 'stdin-fault-cleanup.json').write_bytes(canonical(receipt))

    def test_stdin_tamper_and_outside_path_rejected_before_transfer(self):
        root = workspace(self)
        path = root / 'input.txt'
        original = b'sealed'
        path.write_bytes(b'changed')
        with self.assertRaises(LabError) as caught:
            open_stdin(path, root, hashlib.sha256(original).hexdigest(), pywintypes.SECURITY_ATTRIBUTES())
        self.assertEqual(caught.exception.code, 'artifact_corrupt')
        with self.assertRaises(LabError) as caught:
            open_stdin(path, root / 'other', hashlib.sha256(b'changed').hexdigest(), pywintypes.SECURITY_ATTRIBUTES())
        self.assertEqual(caught.exception.code, 'path_forbidden')
        # A successful exclusive write proves the rejected open retained no read lock.
        with path.open('wb') as stream:
            stream.write(b'reclaimed')

    def test_real_stdin_handle_is_read_only_pinned_until_child_exit(self):
        root = workspace(self)
        path = root / 'input.txt'
        raw = b'fixture input via inherited handle'
        path.write_bytes(raw)
        write_errors = []
        def created(identity):
            try:
                path.write_bytes(b'tamper after validation')
            except OSError as error:
                write_errors.append(error.winerror)
        command = [sys.executable, '-c', 'import sys,hashlib; print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())']
        result = run_managed(command, root, 'stdin', created, lambda:None,
                             stdin_path=path, stdin_sha256=hashlib.sha256(raw).hexdigest())
        self.assertTrue(result['complete'])
        self.assertEqual((root/'stdin.stdout').read_text().strip(), hashlib.sha256(raw).hexdigest())
        self.assertEqual(len(write_errors), 1)
        self.assertEqual(result['activeAfterCleanup'], 0)
        self.assertEqual(result['inheritedHandles'], ['stdout', 'stderr', 'file-stdin'])
        path.write_bytes(b'write after cleanup succeeds')
        (root/'stdin-pin-cleanup.json').write_bytes(canonical({'writeDeniedWinerror':write_errors,
                'rootExitConfirmed':result['rootExitConfirmed'], 'activeAfterCleanup':0, 'postCleanupWriteSucceeded':True}))

    def test_no_stdin_argument_preserves_original_nul_behavior(self):
        root = workspace(self)
        result = run_managed([sys.executable, '-c', 'import sys; print(len(sys.stdin.buffer.read()))'],
                             root, 'nul', lambda _:None, lambda:None)
        self.assertEqual((root/'nul.stdout').read_text().strip(), '0')
        self.assertEqual(result['inheritedHandles'], ['stdout', 'stderr', 'NUL-stdin'])
        self.assertTrue(result['complete'])
        self.assertEqual(result['activeAfterCleanup'], 0)
