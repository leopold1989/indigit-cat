"""Real anonymous pipe tests for the workbench reader and its unchanged bounds."""
from __future__ import annotations

from concurrent.futures import Future
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import sys
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

import win32file
import win32event
import win32pipe

from tools.mcp_lab.errors import LabError
from tools.mcp_lab.native_rpc import NativeRpc
from tools.workbench_service.application import Worker
from tools.workbench_service.contracts import encoded


class NativeTransportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = Path(os.environ['WB_HTTP_EVIDENCE']) / ('pipe-' + uuid4().hex)
        self.directory.mkdir()

    def pipe(self):
        reader, writer = win32pipe.CreatePipe(None, 262144)
        self.addCleanup(reader.Close)
        self.addCleanup(writer.Close)
        return reader, writer

    def worker(self, package_bytes: int):
        journal = self.directory / 'native'
        journal.mkdir()
        worker = Worker(SimpleNamespace(binary=Path(sys.executable), runtime_dlls=[]), journal,
                        {'solverWallS': 120, 'jobMemoryBytes': 1073741824, 'packageBytes': package_bytes})
        worker.stdout, writer = self.pipe()
        worker.stderr, _ = self.pipe()
        worker.process = win32event.CreateEvent(None, True, False, None)
        self.addCleanup(worker.process.Close)
        return worker, writer

    @contextmanager
    def write_while_reading(self, reader, writer, raw):
        written = Future()

        def send() -> None:
            try:
                written.set_result(win32file.WriteFile(writer, raw)[1])
            except Exception as error:
                written.set_exception(error)

        thread = threading.Thread(target=send, daemon=True)
        thread.start()
        try:
            yield
        except BaseException:
            reader.Close()  # Break a blocked write if its reader failed.
            raise
        finally:
            thread.join(5)
            if thread.is_alive():
                reader.Close()
                thread.join(1)
            self.assertFalse(thread.is_alive())
        self.assertEqual(written.result(timeout=0), len(raw))

    def test_reads_exact_large_stdout_while_mcp_keeps_its_default_chunk(self) -> None:
        raw = encoded({'kind': 'test', 'payload': 'x' * (192 * 1024)})
        reader, writer = self.pipe()
        rpc = NativeRpc([], self.directory, {}, lambda: None)
        chunks, received = [], bytearray()
        deadline = time.monotonic() + 5
        with self.write_while_reading(reader, writer, raw):
            while len(received) < len(raw):
                self.assertLess(time.monotonic(), deadline, 'default pipe read timed out')
                chunk = rpc.drain(reader)
                if not chunk:
                    time.sleep(.001)
                    continue
                self.assertLessEqual(len(chunk), 65536)
                chunks.append(len(chunk))
                received.extend(chunk)
        self.assertEqual(received, raw)

        worker, writer = self.worker(2 * 1048576)
        deadline = time.monotonic() + 5
        def check_deadline() -> None:
            self.assertLess(time.monotonic(), deadline, 'Workbench pipe read timed out')

        with self.write_while_reading(worker.stdout, writer, raw), patch.object(worker, 'check', check_deadline):
            message = worker.message()
        self.assertEqual(message['kind'], 'test')
        self.assertEqual(worker.last_raw, raw)
        self.assertEqual(worker.read_bytes, len(raw))
        self.assertEqual((worker.directory / 'stdout.ndjson').read_bytes(), raw)
        (self.directory / 'read.json').write_bytes(encoded({'mcpMaxChunkBytes': max(chunks),
            'workbenchFrameBytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}))

    def test_stdout_rejects_one_byte_past_the_frame_limit(self) -> None:
        worker, writer = self.worker(2 * 1048576)
        worker.pending = bytearray(1048576)
        worker.read_bytes = len(worker.pending)
        self.assertEqual(win32file.WriteFile(writer, b'!\n')[1], 2)
        with patch.object(worker, 'check'), self.assertRaisesRegex(LabError, 'Native frame'):
            worker.message()
        self.assertEqual(worker.peak_pending, 1048577)
        self.assertEqual((worker.directory / 'stdout.ndjson').read_bytes(), b'!')
        self.assertEqual(NativeRpc.drain(worker, worker.stdout), b'\n')
        (self.directory / 'rejected.json').write_bytes(encoded({'pendingBytes': worker.peak_pending,
            'journaledOverflowBytes': 1, 'accepted': False}))

    def test_does_not_write_a_chunk_exceeding_the_package_budget(self) -> None:
        worker, writer = self.worker(131072)
        (self.directory / 'existing').write_bytes(bytes(131072))
        raw = b'!'
        self.assertEqual(win32file.WriteFile(writer, raw)[1], len(raw))
        with patch.object(worker, 'check'), self.assertRaisesRegex(LabError, 'exceeded by native journal'):
            worker.message()
        self.assertFalse((worker.directory / 'stdout.ndjson').exists())
        (self.directory / 'rejected.json').write_bytes(encoded({'proposedBytes': len(raw),
            'existingBytes': 131072, 'budgetBytes': 131072, 'committed': False}))
