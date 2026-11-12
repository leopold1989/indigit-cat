import hashlib
import json
import sys
import unittest

from support import workspace
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.native_process import run_managed


@unittest.skipUnless(sys.platform == "darwin", "POSIX process-group tests run on macOS")
class PosixNativeProcessTests(unittest.TestCase):
    def test_resource_limits_preserve_partial_output_and_cleanup(self):
        root = workspace(self)
        cases = [
            (
                "stdout",
                "import sys;sys.stdout.write('x'*4096);sys.stdout.flush()",
                {"log_bytes": 64},
            ),
            (
                "csv",
                "from pathlib import Path;Path('partial.csv').write_bytes(b'x'*4096)",
                {"file_limit": 128},
            ),
            (
                "storage",
                "from pathlib import Path;Path('data.bin').write_bytes(b'x'*4096)",
                {"campaign_limit": 1024},
            ),
            (
                "deadline",
                "import time;time.sleep(60)",
                {"wall_s": .3},
            ),
        ]
        for label, code, limits in cases:
            directory = root / label
            directory.mkdir()
            with self.subTest(label=label), self.assertRaises(LabError) as caught:
                run_managed(
                    [sys.executable, "-c", code],
                    directory,
                    "test",
                    lambda _: None,
                    lambda: None,
                    **limits,
                )
            self.assertIn(
                caught.exception.code,
                {"resource_exhausted", "deadline_exceeded"},
            )
            receipt = json.loads(
                (directory / "test.process.json").read_bytes())
            self.assertEqual(receipt["activeAfterCleanup"], 0)
            self.assertTrue(receipt["rootExitConfirmed"])
            self.assertTrue(
                all(
                    item["exitConfirmed"]
                    for item in receipt["controlledIdentities"]
                )
            )
            if label == "stdout":
                self.assertEqual(
                    (directory / "test.stdout").stat().st_size,
                    64,
                )
            if label == "csv":
                self.assertEqual(
                    (directory / "partial.csv").stat().st_size,
                    4096,
                )

    def test_nested_child_cancel_cleans_entire_process_group(self):
        root = workspace(self)
        child = (
            "from pathlib import Path;import time;"
            "Path('ready').write_text('child');time.sleep(60)"
        )
        parent = (
            "import subprocess,sys,time;"
            f"subprocess.Popen([sys.executable,'-c',{child!r}]);"
            "time.sleep(60)"
        )

        def cancelled():
            if (root / "ready").exists():
                raise LabError("cancelled", "nested child reached readiness")

        with self.assertRaises(LabError) as caught:
            run_managed(
                [sys.executable, "-c", parent],
                root,
                "nested",
                lambda _: None,
                cancelled,
                wall_s=5,
            )
        self.assertEqual(caught.exception.code, "cancelled")
        receipt = json.loads((root / "nested.process.json").read_bytes())
        self.assertEqual(receipt["activeAfterCleanup"], 0)
        self.assertGreaterEqual(len(receipt["controlledIdentities"]), 2)
        self.assertTrue(
            all(item["exitConfirmed"] for item in receipt["controlledIdentities"])
        )

    def test_stdin_is_snapshotted_before_callback_can_modify_source(self):
        root = workspace(self)
        path = root / "input.txt"
        raw = b"sealed input"
        path.write_bytes(raw)

        def created(_):
            path.write_bytes(b"modified after identity capture")

        result = run_managed(
            [
                sys.executable,
                "-c",
                "import sys,hashlib;"
                "print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())",
            ],
            root,
            "stdin",
            created,
            lambda: None,
            stdin_path=path,
            stdin_sha256=hashlib.sha256(raw).hexdigest(),
        )
        self.assertTrue(result["complete"])
        self.assertEqual(
            (root / "stdin.stdout").read_text().strip(),
            hashlib.sha256(raw).hexdigest(),
        )
        self.assertEqual(
            result["inheritedHandles"],
            ["stdout", "stderr", "file-stdin"],
        )

    def test_existing_output_is_not_overwritten_and_cleanup_receipt_is_sealed(self):
        root = workspace(self)
        output = root / "existing.stdout"
        original = b"previous immutable output"
        output.write_bytes(original)
        with self.assertRaises(LabError):
            run_managed(
                [sys.executable, "-c", "print('replacement')"],
                root,
                "existing",
                lambda _: None,
                lambda: None,
            )
        self.assertEqual(output.read_bytes(), original)
        receipt = json.loads((root / "existing.process.json").read_bytes())
        self.assertFalse(receipt["complete"])
        self.assertNotIn("pid", receipt)
        self.assertEqual(receipt["activeAfterCleanup"], 0)
        self.assertTrue(receipt["rootExitConfirmed"])

    def test_memory_observation_terminates_over_limit_group(self):
        root = workspace(self)
        code = (
            "import time;"
            "chunks=[bytearray(8*1024*1024) for _ in range(16)];"
            "time.sleep(60)"
        )
        with self.assertRaises(LabError) as caught:
            run_managed(
                [sys.executable, "-c", code],
                root,
                "memory",
                lambda _: None,
                lambda: None,
                memory_bytes=64 * 1024 * 1024,
                wall_s=10,
            )
        self.assertEqual(caught.exception.code, "resource_exhausted")
        receipt = json.loads((root / "memory.process.json").read_bytes())
        self.assertEqual(receipt["limits"]["memoryEnforcement"], "observed_resident")
        self.assertGreater(receipt["peakJobMemoryBytes"], 64 * 1024 * 1024)
        self.assertEqual(receipt["activeAfterCleanup"], 0)
        self.assertTrue(receipt["rootExitConfirmed"])


if __name__ == "__main__":
    unittest.main()
