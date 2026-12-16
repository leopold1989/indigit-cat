"""The brief is a read-only view. A 1 exit carries unavailable comparisons, while a 2 carries only an error."""

from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from io import StringIO
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

from tests.design_study.test_replay import REPRODUCED
from tests.design_study.test_road_load import create_study, fixture_definition
from tests.design_study.test_road_load_report import physical_forces, sampled_definition
from tools.design_study import replay
from tools.design_study.bundle_replay import validate_replay_archive
from tools.design_study.cli import main
from tools.design_study.integrity import inspect_study
from tools.design_study.result_types import ExecutionStatus, ProcessReceipt
from tools.design_study.road_load import road_load_summary


class RoadLoadBriefTests(unittest.TestCase):
    def study(self, definition=None, *, forces=None):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        return create_study(Path(temp.name), definition, forces=forces)

    def invoke(self, study, expected_exit=0):
        def snapshot():
            return {path.relative_to(study): path.read_bytes() if path.is_file() else None for path in study.rglob("*")}

        before = snapshot()
        stdout, stderr = StringIO(), StringIO()
        original_open = Path.open

        def only_read(path, mode="r", *args, **kwargs):
            self.assertIn(mode, {"r", "rb"}, f"Unexpected open mode {mode} for {path.name}")
            return original_open(path, mode, *args, **kwargs)

        with (patch("sys.argv", ["design-study", "road-load", "--study", str(study), "--format", "brief"]),
              patch("subprocess.Popen", side_effect=AssertionError("unexpected process launch")),
              patch.object(Path, "open", only_read),
              patch.object(Path, "mkdir", side_effect=AssertionError("unexpected directory creation")),
              redirect_stdout(stdout), redirect_stderr(stderr)):
            status = main()
        self.assertEqual(snapshot(), before)
        output, error = stdout.getvalue(), stderr.getvalue()
        self.assertEqual(status, expected_exit, error)
        for marker in (str(study), study.as_posix(), "PRIVATE_MACHINE", '"argv"', '"environment"', '"cwd"'):
            self.assertNotIn(marker, output + error)
        if expected_exit == 2:
            self.assertEqual(output, "")
            return json.loads(error)["error"]
        self.assertEqual(error, "")
        return json.loads(output)

    def replay_fixture(self, study, *, stop_after=None, interrupt=False, mismatch=False):
        cancel = Event()
        calls = 0
        solver = study.parent / "vehicle_cli.exe"
        solver.write_bytes(b"test lifecycle only")
        solver_hash = json.loads((study / "execution.json").read_bytes())["solver_sha256"]

        def fake_process(argv, directory, environment, budget, owned_root, **kwargs):
            nonlocal calls
            if interrupt:
                raise KeyboardInterrupt
            calls += 1
            if calls == stop_after:
                cancel.set()
            stdout = REPRODUCED
            if mismatch:
                stdout = stdout.replace("difference=0 ", "difference=0.5 (speed_x_m_s) ").replace("REPRODUCED", "MISMATCH")
            (directory / "stdout.log").write_text(stdout, encoding="utf-8")
            (directory / "stderr.log").write_bytes(b"")
            state = ExecutionStatus.FAILED if mismatch else ExecutionStatus.COMPLETED
            return ProcessReceipt(argv, str(directory), environment, state, 123,
                                  "2026-10-24T00:00:00+00:00", "2026-10-24T00:00:00+00:00", 0.01, int(mismatch), True, "")

        with (patch.object(replay, "file_sha256", return_value=solver_hash),
              patch.object(replay, "run_process", side_effect=fake_process),
              patch("subprocess.Popen", side_effect=AssertionError("unexpected native launch"))):
            return replay.replay_study(study, solver, cancel=cancel)

    def test_full_decision_trace_and_static_replay_status(self):
        study = self.study()
        brief = self.invoke(study)
        self.assertEqual(brief, self.invoke(study))
        summary = road_load_summary(study)
        self.assertEqual(brief["schema"], "longitudinal-road-load-brief-1")
        self.assertEqual((brief["index_numerical_reproduction"], brief["scientific_validation"]), ("not_checked", "unvalidated"))
        self.assertEqual(brief["units"]["savings_W"], "W")
        self.assertTrue(brief["record_integrity_complete"])
        self.assertEqual(brief["index_sha256"], summary["index_sha256"])
        self.assertEqual(brief["execution"]["sha256"], hashlib.sha256((study / "execution.json").read_bytes()).hexdigest())
        self.assertEqual((len(brief["case_evidence"]), len(brief["comparisons"])), (12, 4))
        for row in brief["comparisons"]:
            expected = next(item for item in summary["comparisons"] if item["scenario_id"] == row["scenario_id"])
            self.assertEqual(row["preferred"], expected["preferred"])
            self.assertEqual(row["savings_W"], {item["candidate_id"]: item["saving_W"] for item in summary["savings"]
                                              if item["scenario_id"] == row["scenario_id"]})
            for role, case in row["case_ids"].items():
                self.assertEqual(case, expected[role + "_case_id"])
                self.assertEqual(brief["case_evidence"][case]["row_index"], 0)
                for source in ("csv", "manifest"):
                    relative = brief["scope"][f"case_{source}_path"].format(case_id=case)
                    self.assertEqual(brief["case_evidence"][case][source + "_sha256"],
                                     hashlib.sha256((study / relative).read_bytes()).hexdigest())
        self.assertEqual(brief["replay"], {
            "status": "not_checked", "receipts": [], "invocations_consumed": 0, "invocations_remaining": 12,
            "lock_present": False, "unreceipted_sequences": [], "missing_result_sequences": [],
        })
        self.assertEqual([f["status"] for f in brief["measurement_findings"]], ["tie_boundary", "same_direction"])
        self.assertTrue(all(f["recommended_parameter"] is None for f in brief["measurement_findings"]))

    def test_strict_reversal_at_unrounded_samples_and_mixed_controls(self):
        def close_forces(options):
            delta = 1e-10 if float(options["rolling-coefficient"]) == 0.012 else -1e-10
            return (-19 + delta if float(options["mass-kg"]) == 1550 else -20,
                    -19 if float(options["drag-area-m2"]) == 0.62 else -20)

        points = [("high", 0.012, 1.225), ("low", 0.010, 1.225)]
        brief = self.invoke(self.study(sampled_definition(points), forces=close_forces))
        finding, = brief["measurement_findings"]
        self.assertEqual((finding["status"], finding["recommended_parameter"], finding["scenario_ids"]),
                         ("strict_reversal", "rolling-coefficient", ["high", "low"]))
        self.assertEqual({row["preferred"] for row in brief["comparisons"]}, {"lighter", "lower_drag"})
        self.assertEqual(len({format(value, ".9g") for row in brief["comparisons"] for value in row["savings_W"].values()}), 1)
        mixed_points = [("air", 0.0101, 1.100), ("same", 0.0101, 1.225), ("low", 0.010, 1.225)]
        mixed = self.invoke(self.study(sampled_definition(mixed_points), forces=physical_forces))
        findings = {f["status"]: f for f in mixed["measurement_findings"]}
        self.assertEqual(set(findings), {"mixed_inputs", "same_direction", "insufficient_evidence"})
        self.assertEqual(findings["same_direction"]["scenario_ids"], ["low", "same"])
        self.assertEqual({name.split(".")[1] for name in findings["mixed_inputs"]["differing_inputs"]}, {"air-density-kg-m3"})
        self.assertTrue(all(f["recommended_parameter"] is None for f in findings.values()))

    def test_incomplete_or_undeclared_savings_keep_actionable_reasons(self):
        study = self.study()
        missing = next(case for case in inspect_study(study).cases if case.candidate_id == "baseline")
        (study / missing.csv.path).unlink()
        data = self.invoke(study, 1)
        row = next(item for item in data["comparisons"] if item["scenario_id"] == missing.scenario_id)
        self.assertEqual((row["preferred"], set(row["savings_W"].values())), ("unknown", {None}))
        self.assertIn("Case CSV is missing", row["unavailable_savings"]["lighter"]["reason"]["baseline"])
        self.assertFalse(data["record_integrity_complete"])
        definition = fixture_definition()
        definition["comparison_groups"][0]["scenario_ids"].remove("s10-10")
        data = self.invoke(self.study(definition), 1)
        row = next(item for item in data["comparisons"] if item["scenario_id"] == "s10-10")
        self.assertIn("no declared", row["unavailable_savings"]["lower_drag"]["reason"])
        self.assertTrue(all(f["recommended_parameter"] is None for f in data["measurement_findings"]))

    def test_one_complete_or_mismatching_receipt_keeps_independent_evidence(self):
        for mismatch in (False, True):
            with self.subTest(mismatch=mismatch):
                study = self.study()
                self.replay_fixture(study, mismatch=mismatch)
                brief = self.invoke(study)
                evidence = brief["replay"]
                self.assertEqual((evidence["status"], evidence["invocations_consumed"], evidence["invocations_remaining"]),
                                 ("receipt_verified", 12, 0))
                self.assertEqual(brief["index_numerical_reproduction"], "not_checked")
                receipt, = evidence["receipts"]
                self.assertEqual(receipt["state"], "mismatch" if mismatch else "reproduced")
                self.assertEqual(receipt["sequences"], list(range(1, 13)))
                self.assertEqual(receipt["sha256"], hashlib.sha256((study / receipt["path"]).read_bytes()).hexdigest())

    def test_partial_receipts_do_not_combine_and_interrupt_consumes_slot(self):
        study = self.study()
        self.replay_fixture(study, stop_after=2)
        evidence = self.invoke(study)["replay"]
        self.assertEqual((evidence["invocations_consumed"], evidence["invocations_remaining"]), (2, 10))
        self.replay_fixture(study)
        evidence = self.invoke(study)["replay"]
        self.assertEqual((evidence["invocations_consumed"], evidence["invocations_remaining"]), (12, 0))
        self.assertEqual({tuple(r["sequences"]) for r in evidence["receipts"]}, {(1, 2), tuple(range(3, 13))})
        self.assertEqual({r["state"] for r in evidence["receipts"]}, {"unknown"})
        study = self.study()
        with self.assertRaises(KeyboardInterrupt):
            self.replay_fixture(study, interrupt=True)
        evidence = self.invoke(study)["replay"]
        self.assertEqual((evidence["status"], evidence["invocations_consumed"], evidence["invocations_remaining"]),
                         ("not_checked", 1, 11))
        self.assertTrue(evidence["lock_present"])
        self.assertEqual((evidence["unreceipted_sequences"], evidence["missing_result_sequences"]), ([1], [1]))

    def test_invalid_native_or_replay_inputs_stop_before_stdout(self):
        for defect in ("receipt_hash", "receipt_identity", "native_hash", "archive_change", "absent", "budget"):
            with self.subTest(defect=defect):
                study = self.study()
                if defect.startswith("receipt"):
                    self.replay_fixture(study, stop_after=1)
                    receipt, = (study / "replays").glob("receipt-*.json")
                    if defect == "receipt_hash":
                        receipt.write_bytes(receipt.read_bytes() + b"\n")
                        expected = "filename/hash"
                    else:
                        value = json.loads(receipt.read_bytes()) | {"study_identity": "0" * 64}
                        data = json.dumps(value).encode()
                        receipt.with_name(f"receipt-{hashlib.sha256(data).hexdigest()}.json").write_bytes(data)
                        receipt.unlink()
                        expected = "identity"
                elif defect == "native_hash":
                    record = inspect_study(study).cases[0]
                    csv = study / record.csv.path
                    csv.write_bytes(csv.read_bytes() + b"\n")
                    expected = "CSV byte/hash mismatch"
                elif defect == "archive_change":
                    stale = replace(validate_replay_archive(study), index_sha256="0" * 64)
                    with patch("tools.design_study.road_load_brief.validate_replay_archive", return_value=stale):
                        self.assertIn("identity changed", self.invoke(study, 2)["reason"])
                    continue
                elif defect == "budget":
                    with patch("tools.design_study.record_io.MAX_METADATA_BYTES", 100):
                        self.assertEqual(self.invoke(study, 2)["path"], "$stdout")
                    continue
                else:
                    study = study / "PRIVATE_MACHINE"
                    expected = "Cannot read"
                self.assertIn(expected, self.invoke(study, 2)["reason"])
