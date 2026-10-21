import ctypes
import subprocess
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import win32api
import win32con

from tools.mcp_lab.process_identity import process_identity


class ObservationTests(unittest.TestCase):
    def broken_image_query(self):
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        def unavailable(*arguments):
            ctypes.set_last_error(31)
            return 0
        return SimpleNamespace(GetProcessTimes=kernel.GetProcessTimes, QueryFullProcessImageNameW=unavailable)

    def test_exited_handle_keeps_unknown_image_without_invented_hash(self):
        with subprocess.Popen([sys._base_executable, '-c', 'pass'], creationflags=subprocess.CREATE_NO_WINDOW) as child:
            handle = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION | win32con.SYNCHRONIZE, False, child.pid)
            try:
                child.wait(timeout=5)
                kernel = self.broken_image_query()
                with patch('tools.mcp_lab.process_identity.ctypes.WinDLL', return_value=kernel):
                    result = process_identity(child.pid, int(handle), allow_unknown_image=True)
                    self.assertTrue(result['imageProcessExitConfirmed'])
                    self.assertIsNone(result['executableHash'])
                    with self.assertRaises(OSError):
                        process_identity(child.pid, int(handle))
            finally:
                handle.Close()

    def test_live_handle_image_error31_remains_failure(self):
        kernel = self.broken_image_query()
        with patch('tools.mcp_lab.process_identity.ctypes.WinDLL', return_value=kernel):
            with self.assertRaises(OSError):
                process_identity(win32api.GetCurrentProcessId(), int(win32api.GetCurrentProcess()), allow_unknown_image=True)
