import os
from pathlib import Path
import stat
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.design_study.process import ProcessBudget, measured_bytes, run_process


class ProcessScanTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="study-r9-scan-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_native_entry_disappearing_after_enumeration_does_not_kill_process(self) -> None:
        entries = [(str(self.root), [], ["native-already-removed.csv"])]
        with patch("tools.design_study.process.os.walk", return_value=entries):
            receipt = run_process((sys.executable, "-c", "print('completed cleanup', flush=True)"), self.root,
                                  tuple(os.environ.items()), ProcessBudget(3, 4096, 4096, 1048576), self.root)
        self.assertEqual((receipt.status, receipt.exit_code, receipt.reaped), ("completed", 0, True))
        self.assertIn(b"completed cleanup", (self.root / "stdout.log").read_bytes())

    def test_only_disappearance_is_tolerated_and_remaining_bytes_are_counted(self) -> None:
        kept = self.root / "kept.csv"
        kept.write_bytes(b"1234")
        entries = [(str(self.root), [], ["removed.csv", "kept.csv"])]
        with patch("tools.design_study.process.os.walk", return_value=entries):
            self.assertEqual(measured_bytes(self.root, 4), (4, ""))
            self.assertEqual(measured_bytes(self.root, 3), (4, "CSV byte limit exceeded"))
        with patch.object(Path, "lstat", side_effect=PermissionError("retained permission failure")):
            with self.assertRaises(PermissionError):
                measured_bytes(self.root, 4)

    def test_links_and_reparse_points_are_still_budget_violations(self) -> None:
        entries = [(str(self.root), [], ["untrusted"])]
        for mode, attributes in ((stat.S_IFLNK, 0), (stat.S_IFREG, 0x400)):
            info = SimpleNamespace(st_mode=mode, st_file_attributes=attributes)
            with self.subTest(mode=mode, attributes=attributes), patch("tools.design_study.process.os.walk", return_value=entries), \
                    patch.object(Path, "lstat", return_value=info):
                self.assertEqual(measured_bytes(self.root, 4), (0, "link/reparse point in owned output"))
