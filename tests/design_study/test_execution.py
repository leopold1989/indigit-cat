import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from tools.design_study.process import ProcessBudget, run_process
from tools.design_study.result_types import ProcessReceipt

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/design_study/fixtures/four_cases.json"


class ExecutionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="study-r3-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def invoke(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, "-m", "tools.design_study", *arguments],
                              cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False)

    def test_existing_directory_sentinel_is_unchanged(self) -> None:
        sentinel = self.root / "sentinel"
        sentinel.write_bytes(b"old output\x00\xff")
        result = self.invoke("run", "--input", str(FIXTURE), "--solver", "absent.exe",
                             "--output", str(self.root), "--build-receipt", "absent.json")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(sentinel.read_bytes(), b"old output\x00\xff")
        self.assertEqual(tuple(p.name for p in self.root.iterdir()), ("sentinel",))
        self.assertEqual(json.loads(result.stderr)["error"]["code"], "output_io")

    def test_shell_field_rejects_before_any_output(self) -> None:
        raw = json.loads(FIXTURE.read_text(encoding="utf-8"))
        raw["shell"] = "echo should never execute"
        definition = self.root / "input.json"
        definition.write_text(json.dumps(raw), encoding="utf-8")
        output = self.root / "new"
        result = self.invoke("run", "--input", str(definition), "--solver", "absent.exe",
                             "--output", str(output), "--build-receipt", "absent.json")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(json.loads(result.stderr)["error"]["path"], "$.shell")
        self.assertFalse(output.exists())

    def run_process(self, program: str, *, timeout: float = 2, cancel: threading.Event | None = None,
                    csv_limit: int = 1024, disk_limit: int = 1048576) -> ProcessReceipt:
        budget = ProcessBudget(timeout, 4096, csv_limit, disk_limit)
        return run_process((sys.executable, "-c", program), self.root,
                           tuple(os.environ.items()), budget, self.root, cancel=cancel)

    def test_timeout_reaps_exact_started_process(self) -> None:
        receipt = self.run_process("import time; print('started', flush=True); time.sleep(30)", timeout=0.2)
        self.assertEqual(receipt.status, "timeout")
        self.assertTrue(receipt.reaped)
        self.assertIsNotNone(receipt.pid)
        self.assertIsNotNone(receipt.exit_code)
        self.assertLess(receipt.elapsed_s, 3)
        self.assertIn(b"started", (self.root / "stdout.log").read_bytes())

    def test_explicit_cancellation_reaps_process(self) -> None:
        cancel = threading.Event()
        timer = threading.Timer(0.2, cancel.set)
        timer.start()
        try:
            receipt = self.run_process("import time; time.sleep(30)", cancel=cancel)
        finally:
            timer.join()
        self.assertEqual(receipt.status, "cancelled")
        self.assertTrue(receipt.reaped)
        self.assertIsNotNone(receipt.exit_code)

    def test_nonzero_exit_preserves_partial_files_and_stderr(self) -> None:
        receipt = self.run_process("from pathlib import Path; import sys; Path('partial.csv').write_text('partial'); "
                                   "print('native failure', file=sys.stderr); sys.exit(7)")
        self.assertEqual((receipt.status, receipt.exit_code, receipt.reaped), ("failed", 7, True))
        self.assertEqual((self.root / "partial.csv").read_text(), "partial")
        self.assertIn(b"native failure", (self.root / "stderr.log").read_bytes())

    def test_log_storage_failure_never_overwrites_or_reports_success(self) -> None:
        existing = self.root / "stdout.log"
        existing.write_bytes(b"retained diagnostic")
        receipt = self.run_process("import time; print('new output', flush=True); time.sleep(30)")
        self.assertEqual(receipt.status, "io_error")
        self.assertTrue(receipt.reaped)
        self.assertEqual(existing.read_bytes(), b"retained diagnostic")

    def test_log_flood_is_bounded_and_fails(self) -> None:
        receipt = self.run_process("import os; " + "\nwhile True: os.write(1, b'x' * 8192)")
        self.assertEqual(receipt.status, "resource_limit")
        self.assertTrue(receipt.reaped)
        self.assertLessEqual((self.root / "stdout.log").stat().st_size, 4096)

    def test_fast_exit_still_checks_csv_and_disk_limits(self) -> None:
        parent = self.root
        for filename, csv_limit, disk_limit in (("data.csv", 100, 100000), ("other.bin", 100000, 100)):
            with self.subTest(filename=filename):
                self.root = parent / filename.replace(".", "_")
                self.root.mkdir()
                receipt = self.run_process(f"from pathlib import Path; Path('{filename}').write_bytes(b'x' * 200)",
                                           csv_limit=csv_limit, disk_limit=disk_limit)
                self.assertEqual(receipt.status, "resource_limit")
                self.assertTrue(receipt.reaped)

    def test_budget_reserves_replay_calls_and_wall_time(self) -> None:
        self.assertIsNotNone(importlib.util.find_spec("tools.design_study.execution"),
                             "native execution admission is missing")
        from tools.design_study import load_definition, make_plan
        from tools.design_study.execution import reserve_budget
        budget = reserve_budget(make_plan(load_definition(FIXTURE)))
        self.assertEqual((budget.run_invocations, budget.replay_invocations), (4, 4))
        self.assertEqual((budget.invocation_timeout_s, budget.run_wall_s, budget.replay_wall_s), (10, 40, 40))

    def test_build_receipt_shell_field_is_rejected_as_data(self) -> None:
        receipt = self.root / "build.json"
        receipt.write_text(json.dumps({"schema": "vehicle-cli-build-receipt-1", "shell": "echo bad"}), encoding="utf-8")
        output = self.root / "new"
        result = self.invoke("run", "--input", str(FIXTURE), "--solver", sys.executable,
                             "--output", str(output), "--build-receipt", str(receipt))
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(json.loads(result.stderr)["error"]["path"], "$.shell")
        self.assertFalse(output.exists())

    def test_missing_solver_never_creates_output(self) -> None:
        output = self.root / "new"
        result = self.invoke("run", "--input", str(FIXTURE), "--solver", str(self.root / "vehicle_cli.exe"),
                             "--output", str(output), "--build-receipt", "absent.json")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertFalse(output.exists())

    def test_fake_native_output_presence_is_not_replay_validation(self) -> None:
        from tools.design_study.build_receipt import BuildIdentity, file_sha256
        from tools.design_study.execution import run_study
        identity = BuildIdentity(file_sha256(Path(sys.executable)), "0" * 64, "1" * 40, "2" * 40, "{}")
        program = ("from pathlib import Path; Path('result.csv').write_text('fake test data'); "
                   "Path('result.csv.manifest.json').write_text('{\"test_fake\":true}')")
        output = self.root / "fake study"
        with patch("tools.design_study.execution.load_build_receipt", return_value=identity), \
                patch("tools.design_study.execution._argv", return_value=(sys.executable, "-c", program)):
            result = run_study(FIXTURE, Path(sys.executable), output, self.root / "fake-build.json")
        self.assertEqual((result.status, result.invocations_started), ("completed", 4))
        self.assertEqual((result.replay_invocations_remaining, result.replay_wall_s_remaining), (4, 40))
        self.assertEqual(result.scientific_validation, "unvalidated")
        for case in result.cases:
            self.assertTrue(case.process.reaped)
            self.assertTrue((output / case.csv).is_file())
            self.assertFalse(Path(case.csv).is_absolute())
            self.assertNotIn("..", Path(case.csv).parts)
        with self.assertRaises(FileExistsError):
            run_study(FIXTURE, Path(sys.executable), output, self.root / "fake-build.json")

    def test_fake_zero_exit_missing_manifest_is_failed(self) -> None:
        from tools.design_study.build_receipt import BuildIdentity, file_sha256
        from tools.design_study.execution import run_study
        identity = BuildIdentity(file_sha256(Path(sys.executable)), "0" * 64, "1" * 40, "2" * 40, "{}")
        program = "from pathlib import Path; Path('result.csv').write_text('partial fake test data')"
        output = self.root / "partial"
        with patch("tools.design_study.execution.load_build_receipt", return_value=identity), \
                patch("tools.design_study.execution._argv", return_value=(sys.executable, "-c", program)):
            result = run_study(FIXTURE, Path(sys.executable), output, self.root / "fake-build.json")
        self.assertEqual(result.status, "failed")
        self.assertTrue(all(case.status == "failed" and "manifest" in case.reason for case in result.cases))
        self.assertEqual(json.loads((output / "execution.json").read_text())["status"], "failed")

    def test_cancelled_before_first_invocation_records_all_not_started(self) -> None:
        from tools.design_study.build_receipt import BuildIdentity, file_sha256
        from tools.design_study.execution import run_study
        identity = BuildIdentity(file_sha256(Path(sys.executable)), "0" * 64, "1" * 40, "2" * 40, "{}")
        cancel = threading.Event()
        cancel.set()
        output = self.root / "cancelled"
        with patch("tools.design_study.execution.load_build_receipt", return_value=identity):
            result = run_study(FIXTURE, Path(sys.executable), output, self.root / "fake-build.json", cancel=cancel)
        self.assertEqual((result.status, result.invocations_started), ("cancelled", 0))
        self.assertEqual([case.status for case in result.cases], ["not_started"] * 4)

    def test_slow_intent_storage_cannot_start_after_reserved_run_deadline(self) -> None:
        from tools.design_study import execution
        from tools.design_study.build_receipt import BuildIdentity, file_sha256
        identity = BuildIdentity(file_sha256(Path(sys.executable)), "0" * 64, "1" * 40, "2" * 40, "{}")
        raw = json.loads(FIXTURE.read_text(encoding="utf-8"))
        raw["limits"]["case_timeout_s"] = 0.01
        definition = self.root / "short.json"
        definition.write_text(json.dumps(raw), encoding="utf-8")
        publish = execution._publish

        def slow_publish(path: Path, data: bytes) -> None:
            publish(path, data)
            if path.name == "intent.json":
                time.sleep(0.08)

        with patch("tools.design_study.execution.load_build_receipt", return_value=identity), \
                patch("tools.design_study.execution._argv", return_value=(sys.executable, "-c", "print('unexpected spawn')")), \
                patch("tools.design_study.execution._publish", side_effect=slow_publish):
            result = execution.run_study(definition, Path(sys.executable), self.root / "slow", self.root / "fake-build.json")
        self.assertEqual((result.status, result.invocations_started), ("timeout", 0))


if __name__ == "__main__":
    unittest.main()
