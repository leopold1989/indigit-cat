"""Owned-process failure fixtures; no browser, worker, service or runtime grant."""
from __future__ import annotations

import ctypes
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from tools import three_qa as qa


@unittest.skipUnless(os.name == 'nt', 'Windows Job Object fixture')
class OwnedProcessCleanupTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix='task15-owned-process-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.script = self.root / 'fixture.py'
        self.context = self.root / 'context.json'
        qa.write_json(self.context, {'checkoutRoot': str(self.root),
                      'evidenceRoot': str(self.root / '.omo' / 'evidence'),
                      'tools': {'rtk': qa.identity(Path(sys.executable))}})
        self.runner = qa.Runner(self.context, 1, 'happy')

    def capture_children(self):
        created = []
        real_popen = subprocess.Popen

        def create(*args, **kwargs):
            child = real_popen(*args, **kwargs)
            created.append(child)
            return child

        return created, patch.object(qa.subprocess, 'Popen', side_effect=create)

    def assert_stopped(self, children) -> None:
        self.assertEqual(len(children), 1)
        self.assertIsNotNone(children[0].poll())
        self.assertNotEqual(children[0].returncode, 0)

    def test_creation_time_failure_terminates_the_unassigned_suspended_root(self) -> None:
        self.script.write_text('raise RuntimeError("suspended fixture must never run")\n', encoding='utf-8')
        children, create = self.capture_children()
        start = time.monotonic()
        with create, patch.object(qa, 'process_creation', side_effect=OSError('injected identity failure')):
            with self.assertRaisesRegex(OSError, 'injected identity failure'):
                self.runner.command([str(self.script)], timeout=10)
        self.assertLess(time.monotonic() - start, 15)
        self.assert_stopped(children)
        record = self.runner.report['commands'][0]
        self.assertFalse(record.get('ownedHandleExited', False))
        self.assertEqual(record['stdout']['bytes'], 0)
        self.assertEqual(record['stderr']['bytes'], 0)

    def test_post_assignment_failure_terminates_the_owned_job(self) -> None:
        marker = self.root / 'descendant.pid'
        self.script.write_text(
            'import pathlib, subprocess, sys, time\n'
            'child = subprocess.Popen([sys.executable, "-B", "-c", "import time; time.sleep(60)"])\n'
            f'marker = pathlib.Path({str(marker)!r})\n'
            'staged = marker.with_suffix(".tmp")\n'
            'staged.write_text(str(child.pid), encoding="ascii")\n'
            'staged.replace(marker)\n'
            'time.sleep(60)\n', encoding='utf-8')
        children, create = self.capture_children()
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.IsProcessInJob.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)]
        kernel.IsProcessInJob.restype = ctypes.c_int
        kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        kernel.WaitForSingleObject.restype = ctypes.c_uint32
        kernel.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        kernel.TerminateProcess.restype = ctypes.c_int
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel.CloseHandle.restype = ctypes.c_int
        descendant = []

        def fail_after_descendant(job, child):
            deadline = time.monotonic() + 5
            while not marker.is_file() and time.monotonic() < deadline:
                time.sleep(.02)
            self.assertTrue(marker.is_file(), 'fixture descendant was not created')
            handle = kernel.OpenProcess(0x00101001, False, int(marker.read_text(encoding='ascii')))
            if not handle:
                raise ctypes.WinError(ctypes.get_last_error())
            descendant.append(handle)
            in_job = ctypes.c_int()
            if not kernel.IsProcessInJob(handle, job.handle, ctypes.byref(in_job)):
                raise ctypes.WinError(ctypes.get_last_error())
            self.assertEqual(in_job.value, 1)
            self.assertEqual(kernel.WaitForSingleObject(handle, 0), 258)
            raise OSError('injected birth failure')

        start = time.monotonic()
        try:
            with create, patch.object(qa.OwnedJob, 'birth', autospec=True, side_effect=fail_after_descendant):
                with self.assertRaisesRegex(OSError, 'injected birth failure'):
                    self.runner.command([str(self.script)], timeout=10)
            self.assertLess(time.monotonic() - start, 15)
            self.assert_stopped(children)
            self.assertEqual(len(descendant), 1)
            self.assertEqual(kernel.WaitForSingleObject(descendant[0], 5000), 0)
            self.assertFalse(self.runner.report['commands'][0].get('ownedHandleExited', False))
        finally:
            for handle in descendant:
                try:
                    state = kernel.WaitForSingleObject(handle, 0)
                    if state == 258:
                        if not kernel.TerminateProcess(handle, 1):
                            raise ctypes.WinError(ctypes.get_last_error())
                        self.assertEqual(kernel.WaitForSingleObject(handle, 5000), 0)
                    elif state != 0:
                        raise ctypes.WinError(ctypes.get_last_error())
                finally:
                    if not kernel.CloseHandle(handle):
                        raise ctypes.WinError(ctypes.get_last_error())

    def test_creation_failure_does_not_stop_an_unowned_control_process(self) -> None:
        self.script.write_text('raise RuntimeError("suspended fixture must never run")\n', encoding='utf-8')
        control = subprocess.Popen([sys.executable, '-B', '-c', 'import time; time.sleep(60)'],
                                   creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            self.assertIsNone(control.poll())
            children, create = self.capture_children()
            with create, patch.object(qa, 'process_creation', side_effect=OSError('injected identity failure')):
                with self.assertRaisesRegex(OSError, 'injected identity failure'):
                    self.runner.command([str(self.script)], timeout=10)
            self.assert_stopped(children)
            self.assertIsNone(control.poll())
        finally:
            if control.poll() is None:
                control.kill()
            control.wait(timeout=5)

    def test_job_cleanup_failure_still_terminates_the_owned_root(self) -> None:
        self.script.write_text('raise RuntimeError("suspended fixture must never run")\n', encoding='utf-8')
        children, create = self.capture_children()
        with (create, patch.object(qa, 'process_creation', side_effect=OSError('injected identity failure')),
              patch.object(qa.OwnedJob, 'stop', side_effect=OSError('injected Job cleanup failure'))):
            with self.assertRaisesRegex(OSError, 'injected Job cleanup failure'):
                self.runner.command([str(self.script)], timeout=10)
        self.assert_stopped(children)
        record = self.runner.report['commands'][0]
        self.assertIn('injected identity failure', record['failureBeforeCleanup'])
        self.assertIn('injected Job cleanup failure', record['jobCleanupError'])
        self.assertFalse(record.get('ownedHandleExited', False))

    def test_owned_success_and_timeout_keep_existing_result_semantics(self) -> None:
        self.script.write_text('print("synthetic-success")\n', encoding='utf-8')
        self.assertEqual(self.runner.command([str(self.script)], timeout=10).strip(), b'synthetic-success')
        self.assertTrue(self.runner.report['commands'][-1]['ownedHandleExited'])
        self.script.write_text('import time\ntime.sleep(60)\n', encoding='utf-8')
        children, create = self.capture_children()
        start = time.monotonic()
        with create, self.assertRaisesRegex(qa.QaError, 'process failure'):
            self.runner.command([str(self.script)], timeout=1)
        self.assertLess(time.monotonic() - start, 15)
        self.assert_stopped(children)
        self.assertTrue(self.runner.report['commands'][-1]['timedOut'])
        self.assertTrue(self.runner.report['commands'][-1]['ownedHandleExited'])

    def test_task15_uses_the_two_gib_owned_job(self) -> None:
        self.runner = qa.Runner(self.context, 15, 'happy')
        self.script.write_text('print("synthetic-task15-job")\n', encoding='utf-8')
        job_type = qa.OwnedJob
        with patch.object(qa, 'OwnedJob', wraps=job_type) as factory:
            self.assertEqual(self.runner.command([str(self.script)], timeout=10).strip(), b'synthetic-task15-job')
            factory.assert_called_once_with(2147483648)
        self.assertTrue(self.runner.report['commands'][-1]['ownedHandleExited'])
        with job_type(2147483648) as job:
            limits = ctypes.create_string_buffer(144)
            self.assertTrue(job.api.QueryInformationJobObject(job.handle, 9, limits, len(limits), None))
            self.assertEqual(ctypes.c_uint32.from_buffer(limits, 16).value & 0x2200, 0x2200)
            self.assertEqual(ctypes.c_uint64.from_buffer(limits, 120).value, 2147483648)

    def test_task15_harness_job_bound_is_registered_and_read_back(self) -> None:
        self.runner = qa.Runner(self.context, 15, 'happy')
        self.script.write_text('print("synthetic-task15-harness-job")\n', encoding='utf-8')
        bound = qa.TASK15_FROZEN_RUNTIME['harnessJobMemoryBytes']
        self.assertEqual(bound, 34359738368)
        job_type = qa.OwnedJob
        with patch.object(qa, 'OwnedJob', wraps=job_type) as factory:
            self.assertEqual(self.runner.command([str(self.script)], timeout=10, job_memory_bytes=bound).strip(),
                             b'synthetic-task15-harness-job')
            factory.assert_called_once_with(bound)
        self.assertEqual(self.runner.report['commands'][-1]['jobMemoryBytes'], bound)
        with job_type(bound) as job:
            limits = ctypes.create_string_buffer(144)
            self.assertTrue(job.api.QueryInformationJobObject(job.handle, 9, limits, len(limits), None))
            self.assertEqual(ctypes.c_uint32.from_buffer(limits, 16).value & 0x2200, 0x2200)
            self.assertEqual(ctypes.c_uint64.from_buffer(limits, 120).value, bound)
        with self.assertRaisesRegex(qa.QaError, 'registered Task15 harness bound'):
            qa.OwnedJob(bound + 1)

    def test_missing_memory_or_kill_on_close_flag_is_rejected(self) -> None:
        real_library = ctypes.WinDLL
        for missing in (0x0200, 0x2000):
            with self.subTest(missing=missing):
                library = real_library('kernel32', use_last_error=True)
                query = library.QueryInformationJobObject
                close = library.CloseHandle
                closed = []

                class Override:
                    def __init__(self, function, action):
                        self.function = function
                        self.action = action
                        self.argtypes = None
                        self.restype = None

                    def __call__(self, *args):
                        self.function.argtypes, self.function.restype = self.argtypes, self.restype
                        result = self.function(*args)
                        self.action(result, args)
                        return result

                def strip_flag(result, args):
                    if result and args[1] == 9:
                        flags = ctypes.c_uint32.from_buffer(args[2], 16)
                        flags.value &= ~missing

                def remember_close(result, args):
                    closed.append((result, args[0]))

                class Kernel:
                    def __getattr__(self, name):
                        if name == 'QueryInformationJobObject':
                            return query_override
                        if name == 'CloseHandle':
                            return close_override
                        return getattr(library, name)

                query_override = Override(query, strip_flag)
                close_override = Override(close, remember_close)
                with patch.object(qa.ctypes, 'WinDLL', return_value=Kernel()):
                    with self.assertRaisesRegex(qa.QaError, 'limit flags or memory readback'):
                        qa.OwnedJob(2147483648)
                self.assertEqual(len(closed), 1)
                self.assertTrue(closed[0][0])


if __name__ == '__main__':
    unittest.main()
