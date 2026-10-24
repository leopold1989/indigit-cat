from dataclasses import replace
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.design_study.errors import StudyError
from tools.design_study.result_types import ExecutionStatus, ProcessReceipt

ROOT = Path(__file__).resolve().parents[2]
REPRODUCED = ("Replay: hash_matches=1 structure_matches=1 rows=4 max_normalized_difference=0 "
              "tolerance=1e-06 -> REPRODUCED (reproducibility only; scientific validation: UNVALIDATED)\n")


class ReplayTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="study-replay-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.study = self.root / "study"
        fixture = json.loads((ROOT / "tests/design_study/fixtures/native_legacy.json").read_text(encoding="utf-8"))
        for relative, content in fixture["files"].items():
            target = self.study / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content.encode())
        self.solver = self.root / "vehicle_cli.exe"
        self.solver.write_bytes(b"not executed: mocked process lifecycle")

    def replay_module(self):
        self.assertIsNotNone(importlib.util.find_spec("tools.design_study.replay"), "durable replay implementation missing")
        from tools.design_study import replay
        return replay

    def fake_process(self, argv, directory, environment, budget, owned_root, **kwargs):
        self.assertTrue((directory / "attempt.json").is_file())
        self.assertEqual(dict(environment)["TMP"], str(directory / "scratch"))
        self.assertTrue((directory / "scratch").is_dir())
        (directory / "stdout.log").write_text(REPRODUCED, encoding="utf-8")
        (directory / "stderr.log").write_bytes(b"")
        return ProcessReceipt(argv, str(directory), environment, ExecutionStatus.COMPLETED, 123,
                              "2026-10-23T00:00:00+00:00", "2026-10-23T00:00:00+00:00", 0.01, 0, True, "")

    def test_native_stdout_parser_distinguishes_reproduction_mismatch_and_unknown(self) -> None:
        module = self.replay_module()
        positive = module.parse_replay_output(REPRODUCED, 0, 4)
        self.assertEqual(positive.state, "reproduced")
        negative = REPRODUCED.replace("difference=0 ", "difference=0.5 (speed_x_m_s) ").replace("REPRODUCED", "MISMATCH")
        self.assertEqual(module.parse_replay_output(negative, 1, 4).state, "mismatch")
        for text, code, rows in ((REPRODUCED, 1, 4), (REPRODUCED, 0, 3), ("hash matches", 0, 4),
                                 (REPRODUCED + REPRODUCED, 0, 4), (REPRODUCED.replace("1e-06", "1"), 0, 4)):
            with self.subTest(text=text, code=code, rows=rows):
                self.assertEqual(module.parse_replay_output(text, code, rows).state, "unknown")

    def test_durable_markers_charge_full_slots_and_prevent_repeat(self) -> None:
        module = self.replay_module()
        with patch.object(module, "file_sha256", return_value=json.loads((self.study / "execution.json").read_text())["solver_sha256"]), \
                patch.object(module, "run_process", side_effect=self.fake_process) as run:
            receipt = module.replay_study(self.study, self.solver)
            self.assertEqual(receipt.state, "reproduced")
            self.assertEqual((receipt.invocations_consumed, receipt.invocations_remaining), (4, 0))
            self.assertEqual(receipt.wall_s_remaining, 0)
            self.assertEqual(run.call_count, 4)
            self.assertEqual(len(list((self.study / "replays/attempts").glob("*/attempt.json"))), 4)
            with self.assertRaises(StudyError):
                module.replay_study(self.study, self.solver)
            self.assertEqual(run.call_count, 4)

    def test_wrong_binary_concurrent_lock_and_marker_io_failure_never_spawn(self) -> None:
        module = self.replay_module()
        with patch.object(module, "run_process") as run:
            with self.assertRaises(StudyError):
                module.replay_study(self.study, self.solver)
            self.assertFalse((self.study / "replays").exists())
            (self.study / "replays/lock").mkdir(parents=True)
            with patch.object(module, "file_sha256", return_value=json.loads((self.study / "execution.json").read_text())["solver_sha256"]):
                with self.assertRaises(StudyError):
                    module.replay_study(self.study, self.solver)
                (self.study / "replays/lock").rmdir()
                original = module.publish
                def fail_marker(path, data):
                    if path.name == "attempt.json":
                        raise OSError("injected marker storage failure")
                    original(path, data)
                with patch.object(module, "publish", side_effect=fail_marker), self.assertRaises(OSError):
                    module.replay_study(self.study, self.solver)
            run.assert_not_called()
            self.assertTrue((self.study / "replays/lock").is_dir())

    def test_crashed_attempt_is_not_refunded_or_retried(self) -> None:
        module = self.replay_module()
        expected = json.loads((self.study / "execution.json").read_text())["solver_sha256"]
        with patch.object(module, "file_sha256", return_value=expected), \
                patch.object(module, "run_process", side_effect=KeyboardInterrupt) as run:
            with self.assertRaises(KeyboardInterrupt):
                module.replay_study(self.study, self.solver)
            self.assertTrue((self.study / "replays/attempts/0001/attempt.json").is_file())
            self.assertFalse((self.study / "replays/attempts/0001/result.json").exists())
            self.assertTrue((self.study / "replays/lock").is_dir())
            with self.assertRaises(StudyError):
                module.replay_study(self.study, self.solver)
            self.assertEqual(run.call_count, 1)

    def test_process_failure_cannot_be_overruled_by_positive_stdout(self) -> None:
        module = self.replay_module()
        def failed(*args, **kwargs):
            return replace(self.fake_process(*args, **kwargs), status=ExecutionStatus.TIMEOUT)
        expected = json.loads((self.study / "execution.json").read_text())["solver_sha256"]
        with patch.object(module, "file_sha256", return_value=expected), patch.object(module, "run_process", side_effect=failed):
            receipt = module.replay_study(self.study, self.solver)
            self.assertEqual(receipt.state, "unknown")
            self.assertTrue(all(attempt.outcome.state == "unknown" for attempt in receipt.attempts))

    def test_incomplete_attempt_stays_charged_even_after_operator_removes_lock(self) -> None:
        module = self.replay_module()
        expected = json.loads((self.study / "execution.json").read_text())["solver_sha256"]
        with patch.object(module, "file_sha256", return_value=expected):
            with patch.object(module, "run_process", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                module.replay_study(self.study, self.solver)
            first = json.loads((self.study / "replays/attempts/0001/attempt.json").read_text())
            (self.study / "replays/lock").rmdir()
            with patch.object(module, "run_process", side_effect=self.fake_process) as run:
                receipt = module.replay_study(self.study, self.solver)
            self.assertEqual((receipt.invocations_consumed, receipt.invocations_remaining), (4, 0))
            self.assertEqual(run.call_count, 3)
            self.assertNotIn(first["case_id"], [attempt.case_id for attempt in receipt.attempts])
            self.assertEqual(receipt.state, "unknown")

    def test_result_storage_failure_retains_marker_lock_and_never_reports_success(self) -> None:
        module = self.replay_module()
        expected = json.loads((self.study / "execution.json").read_text())["solver_sha256"]
        original = module.publish
        def fail_result(path, data):
            if path.name == "result.json":
                raise OSError("injected result storage failure")
            original(path, data)
        with patch.object(module, "file_sha256", return_value=expected), \
                patch.object(module, "run_process", side_effect=self.fake_process) as run, \
                patch.object(module, "publish", side_effect=fail_result):
            with self.assertRaises(OSError):
                module.replay_study(self.study, self.solver)
        self.assertEqual(run.call_count, 1)
        self.assertTrue((self.study / "replays/attempts/0001/attempt.json").is_file())
        self.assertTrue((self.study / "replays/lock").is_dir())
        self.assertFalse(list((self.study / "replays").glob("receipt-*.json")))

    def test_slow_marker_publication_does_not_launch_after_request_deadline(self) -> None:
        module = self.replay_module()
        expected = json.loads((self.study / "execution.json").read_text())["solver_sha256"]
        original = module.publish
        clock = [0.0]
        def slow_marker(path, data):
            original(path, data)
            if path.name == "attempt.json":
                clock[0] = 100.0
        with patch.object(module, "file_sha256", return_value=expected), \
                patch.object(module.time, "monotonic", side_effect=lambda: clock[0]), \
                patch.object(module, "publish", side_effect=slow_marker), patch.object(module, "run_process") as run:
            receipt = module.replay_study(self.study, self.solver)
        run.assert_not_called()
        self.assertEqual(receipt.state, "unknown")
        self.assertEqual(receipt.invocations_consumed, 1)
        self.assertEqual(receipt.attempts[0].process.status, "not_started")

    def test_empty_native_scratch_directory_preserves_unknown_result_and_budget(self) -> None:
        module = self.replay_module()
        def retained_directory(*args, **kwargs):
            receipt = self.fake_process(*args, **kwargs)
            (args[1] / "scratch" / ".vehicle-scratch-test-empty").mkdir()
            return receipt
        expected = json.loads((self.study / "execution.json").read_text())["solver_sha256"]
        with patch.object(module, "file_sha256", return_value=expected), \
                patch.object(module, "run_process", side_effect=retained_directory) as run:
            receipt = module.replay_study(self.study, self.solver)
            self.assertEqual(receipt.state, "unknown")
            self.assertEqual((receipt.invocations_consumed, receipt.invocations_remaining), (4, 0))
            for attempt in receipt.attempts:
                directory = self.study / f"replays/attempts/{attempt.sequence:04d}"
                self.assertTrue((directory / "result.json").is_file())
                self.assertTrue((directory / "scratch/.vehicle-scratch-test-empty").is_dir())
                self.assertEqual(attempt.process.status, "completed")
                self.assertEqual(attempt.scratch_bytes_after, 0)
                self.assertEqual(attempt.scratch_cleanup, "retained_native_scratch")
                self.assertEqual(attempt.outcome.state, "unknown")
                self.assertIn("scratch", attempt.outcome.reason)
            with self.assertRaises(StudyError):
                module.replay_study(self.study, self.solver)
            self.assertEqual(run.call_count, 4)


if __name__ == "__main__":
    unittest.main()
