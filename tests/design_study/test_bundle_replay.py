import json
from unittest.mock import patch

from tests.design_study.test_bundle_support import BundleFixture
from tests.design_study.test_replay import REPRODUCED
from tools.design_study import replay
from tools.design_study.bundle import create_bundle, verify_bundle
from tools.design_study.errors import StudyError
from tools.design_study.result_types import ExecutionStatus, ProcessReceipt


class ReplayBundleFixture(BundleFixture):
    def fake_process(self, argv, directory, environment, budget, owned_root, **kwargs):
        (directory / "stdout.log").write_text(REPRODUCED, encoding="utf-8")
        (directory / "stderr.log").write_bytes(b"")
        return ProcessReceipt(argv, str(directory), environment, ExecutionStatus.COMPLETED, 123,
                              "2026-10-24T00:00:00+00:00", "2026-10-24T00:00:00+00:00", 0.01, 0, True, "")

    def replay_with(self, action, **kwargs):
        solver = self.root / "vehicle_cli.exe"
        solver.write_bytes(b"test-only lifecycle fake, not native evidence")
        expected = json.loads((self.study / "execution.json").read_text())["solver_sha256"]
        with (patch.object(replay, "file_sha256", return_value=expected),
              patch.object(replay, "run_process", side_effect=action),
              patch("subprocess.Popen", side_effect=AssertionError("offline replay must use the process substitute"))):
            return replay.replay_study(self.study, solver, **kwargs)


class BundleReplayTests(ReplayBundleFixture):

    def test_empty_interruption_lock_is_preserved_without_refunding_budget(self) -> None:
        with self.assertRaises(KeyboardInterrupt):
            self.replay_with(KeyboardInterrupt)
        self.write_rights()
        result = self.create()
        self.assertEqual((result.replay_consumed, result.replay_remaining, result.replay_interrupted), (1, 3, True))
        self.assertTrue((self.output / "replays/lock").is_dir())
        self.assertTrue((self.output / "replays/attempts/0001/scratch").is_dir())
        self.assertFalse((self.output / "replays/attempts/0001/result.json").exists())
        self.assertEqual(verify_bundle(self.output).replay_consumed, 1)
        self.assertEqual(result.numerical_reproduction, "not_checked")

    def test_complete_replay_requires_new_manifest_and_new_rights_not_reset(self) -> None:
        self.create()
        original = self.study
        self.study = self.output
        outcome = self.replay_with(self.fake_process)
        self.assertEqual((outcome.invocations_consumed, outcome.invocations_remaining), (4, 0))
        with self.assertRaises(StudyError):
            verify_bundle(self.study)
        with self.assertRaises(StudyError):
            create_bundle(self.study, self.root / "old grants rejected", self.rights)
        self.write_rights()
        updated = self.root / "new bundle"
        result = create_bundle(self.study, updated, self.rights)
        self.assertEqual((result.replay_consumed, result.replay_remaining), (4, 0))
        self.assertEqual(result.numerical_reproduction, "not_checked")
        for marker in self.study.glob("replays/attempts/*/attempt.json"):
            self.assertEqual(marker.read_bytes(), (updated / marker.relative_to(self.study)).read_bytes())
        solver = self.root / "vehicle_cli.exe"
        expected = json.loads((updated / "execution.json").read_text())["solver_sha256"]
        with patch.object(replay, "file_sha256", return_value=expected), patch.object(replay, "run_process") as process, self.assertRaises(StudyError):
            replay.replay_study(updated, solver)
        process.assert_not_called()
        self.assertTrue(original.is_dir())

    def test_noncontiguous_attempt_directory_is_not_a_refundable_empty_directory(self) -> None:
        with self.assertRaises(KeyboardInterrupt):
            self.replay_with(KeyboardInterrupt)
        (self.study / "replays/attempts/0001").rename(self.study / "replays/attempts/0002")
        self.write_rights()
        with self.assertRaises(StudyError):
            self.create()
        self.assertFalse(self.output.exists())

    def test_marker_historical_argv_must_match_its_case_and_result(self) -> None:
        self.replay_with(self.fake_process)
        marker = self.study / "replays/attempts/0001/attempt.json"
        raw = json.loads(marker.read_text())
        raw["argv"][2] = "Z:/unrelated/path.json"
        marker.write_text(json.dumps(raw), encoding="utf-8")
        self.write_rights()
        with self.assertRaises(StudyError):
            self.create()
        self.assertFalse(self.output.exists())
