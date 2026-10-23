from dataclasses import replace
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools.design_study.definition import load_definition
from tools.design_study.errors import StudyError
from tools.design_study.integrity import inspect_study
from tools.design_study.record_types import MetricState, RecordStatus
from tools.design_study.schema import Operator, Target

ROOT = Path(__file__).resolve().parents[2]


class TargetTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="study-targets-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.study = self.unpack("legacy")
        self.index = inspect_study(self.study)
        self.case = self.index.cases[0]
        self.target: Target = load_definition(self.study / "definition.json").targets[0]

    def unpack(self, name: str) -> Path:
        fixture = json.loads((ROOT / "tests/design_study/fixtures" / ("native_" + name + ".json")).read_text(encoding="utf-8"))
        study = self.root / name
        for relative, content in fixture["files"].items():
            path = study / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content.encode())
        return study

    def module(self):
        self.assertIsNotNone(importlib.util.find_spec("tools.design_study.targets"), "four-state target implementation missing")
        from tools.design_study import targets
        return targets

    def test_exact_inclusive_operators_and_failed_threshold(self) -> None:
        module = self.module()
        value = next(metric.value for metric in self.case.metrics if metric.name == "final_speed_mps")
        for operator, threshold, expected in ((Operator.AT_LEAST, value, "pass"), (Operator.AT_MOST, value, "pass"),
                                              (Operator.AT_LEAST, 1.0, "fail"), (Operator.AT_MOST, 0.0, "fail")):
            with self.subTest(operator=operator, threshold=threshold):
                target = replace(self.target, operator=operator, threshold=threshold)
                result = module.evaluate_case(self.case, (target,))
                self.assertEqual(result.targets[0].status, expected)
                self.assertEqual(result.feasibility.feasible, expected == "pass")

    def test_missing_partial_failed_and_invalid_records_remain_unknown(self) -> None:
        module = self.module()
        for status in (RecordStatus.MISSING, RecordStatus.PARTIAL, RecordStatus.INVALID):
            with self.subTest(status=status):
                case = replace(self.case, status=status)
                result = module.evaluate_case(case, (replace(self.target, threshold=0),))
                self.assertEqual(result.targets[0].status, "unknown")
                self.assertFalse(result.feasibility.feasible)
        partial_metric = tuple(replace(metric, state=MetricState.PARTIAL) for metric in self.case.metrics)
        result = module.evaluate_case(replace(self.case, metrics=partial_metric), (self.target,))
        self.assertEqual(result.targets[0].status, "unknown")
        failed = module.evaluate_case(replace(self.case, execution_status="failed"), (self.target,))
        self.assertEqual(failed.targets[0].status, "unknown")

    def test_ev_engine_capability_inapplicable_cannot_satisfy_required_target(self) -> None:
        module = self.module()
        case = inspect_study(self.unpack("extended_ev")).cases[0]
        target = replace(self.target, metric="final_engine_temperature_k", unit="K", threshold=400)
        result = module.evaluate_case(case, (target,))
        self.assertEqual(result.targets[0].status, "inapplicable")
        self.assertEqual(result.targets[0].reason_code, "capability_inapplicable")
        self.assertIsNone(result.targets[0].evidence.value)
        self.assertFalse(result.feasibility.feasible)
        self.assertEqual(result.feasibility.status, "infeasible")

    def test_no_targets_and_optional_only_are_not_assessed(self) -> None:
        module = self.module()
        for targets in ((), (replace(self.target, required=False, threshold=0),)):
            with self.subTest(targets=targets):
                result = module.evaluate_case(self.case, targets)
                self.assertFalse(result.feasibility.feasible)
                self.assertEqual(result.feasibility.status, "not_assessed")
                self.assertEqual(result.feasibility.reason_code, "no_required_targets")

    def test_optional_failure_does_not_override_explicit_required_pass(self) -> None:
        module = self.module()
        targets = (replace(self.target, threshold=0), replace(self.target, id="optional", required=False, threshold=100))
        result = module.evaluate_case(self.case, targets)
        self.assertEqual([target.status for target in result.targets], ["pass", "fail"])
        self.assertTrue(result.feasibility.feasible)

    def test_fixed_reductions_and_native_metric_lineage_are_expanded(self) -> None:
        module = self.module()
        targets = (self.target, replace(self.target, id="peak", metric="peak_speed_mps"))
        result = module.evaluate_case(self.case, targets)
        self.assertEqual([target.reduction for target in result.targets], ["last_sample", "sample_maximum"])
        evidence = result.targets[0].evidence
        self.assertEqual((evidence.column, evidence.unit, evidence.row), ("speed_x_m_s", "m/s", 3))
        self.assertEqual(evidence.csv_sha256, self.case.csv.sha256)
        self.assertEqual(evidence.end_time_s, self.case.end_time_s)

    def test_scenario_verdicts_are_separate_and_candidate_scope_is_explicit(self) -> None:
        module = self.module()
        cases = tuple(module.evaluate_case(case, (replace(self.target, threshold=0.03),)) for case in self.index.cases)
        verdicts = {(case.candidate_id, case.scenario_id): case.targets[0].status for case in cases}
        self.assertEqual(verdicts, {("base", "flat"): "pass", ("base", "uphill"): "fail",
                                    ("light", "flat"): "pass", ("light", "uphill"): "fail"})
        candidates = tuple(module.summarize_candidate(name, tuple(case for case in cases if case.candidate_id == name))
                           for name in ("base", "light"))
        self.assertTrue(all(candidate.scenario_ids == ("flat", "uphill") for candidate in candidates))
        self.assertTrue(all(not candidate.feasibility.feasible for candidate in candidates))
        self.assertTrue(all(candidate.feasibility.status == "infeasible" for candidate in candidates))

    def test_evaluation_separates_integrity_reproduction_and_science(self) -> None:
        report = self.module().evaluate_study(self.study)
        self.assertEqual((report.record_integrity_complete, report.numerical_reproduction, report.scientific_validation),
                         (True, "not_checked", "unvalidated"))

    def test_unassessed_scenario_blocks_full_candidate_feasibility(self) -> None:
        module = self.module()
        passed = module.evaluate_case(self.case, (replace(self.target, threshold=0),))
        unassessed = module.evaluate_case(self.index.cases[1], (replace(self.target, required=False),))
        result = module.summarize_candidate("base", (passed, unassessed))
        self.assertEqual(result.scenario_ids, ("flat", "uphill"))
        self.assertFalse(result.feasibility.feasible)
        self.assertEqual(result.feasibility.status, "not_assessed")

    def test_optional_only_candidate_never_becomes_vacuously_feasible(self) -> None:
        module = self.module()
        cases = tuple(module.evaluate_case(case, (replace(self.target, required=False),)) for case in self.index.cases[:2])
        candidate = module.summarize_candidate("base", cases)
        self.assertEqual(candidate.feasibility.status, "not_assessed")
        self.assertEqual(candidate.feasibility.reason_code, "no_required_targets")
        self.assertFalse(candidate.feasibility.feasible)

    def test_evaluate_reads_current_records_ignores_cache_and_is_read_only(self) -> None:
        module = self.module()
        (self.study / "indexes").mkdir()
        (self.study / "indexes/edited.json").write_text('{"complete":true,"feasible":true}', encoding="utf-8")
        csv = self.study / self.case.csv.path
        csv.unlink()
        before = {p.relative_to(self.study).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in self.study.rglob("*") if p.is_file()}
        report = module.evaluate_study(self.study)
        self.assertEqual(report.cases[0].targets[0].status, "unknown")
        self.assertFalse(report.cases[0].feasibility.feasible)
        after = {p.relative_to(self.study).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in self.study.rglob("*") if p.is_file()}
        self.assertEqual(after, before)

    def test_post_execution_target_edit_and_exact_unit_mismatch_reject(self) -> None:
        module = self.module()
        path = self.study / "definition.json"
        raw = json.loads(path.read_text())
        raw["targets"][0]["threshold"] = 0
        path.write_text(json.dumps(raw), encoding="utf-8")
        with self.assertRaises(StudyError):
            module.evaluate_study(self.study)
        raw["targets"][0]["unit"] = "km/h"
        path.write_text(json.dumps(raw), encoding="utf-8")
        with self.assertRaises(StudyError) as raised:
            module.evaluate_study(self.study)
        self.assertEqual(raised.exception.path, "$.targets[0].unit")

    def test_cli_emits_machine_readable_feasible_report(self) -> None:
        self.module()
        result = subprocess.run([sys.executable, "-m", "tools.design_study", "evaluate", "--study", str(self.study)],
                                cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0)
        report = json.loads(result.stdout)
        self.assertEqual(report["schema"], "longitudinal-design-evaluation-1")
        self.assertEqual(len(report["cases"]), 4)
        self.assertEqual(result.stderr, "")

    def test_cli_returns_nonzero_for_mixed_known_and_unknown_required_results(self) -> None:
        self.module()
        (self.study / self.case.csv.path).unlink()
        result = subprocess.run([sys.executable, "-m", "tools.design_study", "evaluate", "--study", str(self.study)],
                                cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 1)
        report = json.loads(result.stdout)
        self.assertEqual(report["cases"][0]["targets"][0]["status"], "unknown")
        self.assertEqual([candidate["feasibility"]["feasible"] for candidate in report["candidates"]], [False, True])
        self.assertEqual(result.stderr, "")

    def test_cli_missing_definition_diagnostic_names_actual_input(self) -> None:
        self.module()
        missing = self.root / "missing study"
        result = subprocess.run([sys.executable, "-m", "tools.design_study", "evaluate", "--study", str(missing)],
                                cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        error = json.loads(result.stderr)["error"]
        self.assertEqual(error["code"], "input_io")
        self.assertEqual(error["path"], str(missing / "definition.json"))


if __name__ == "__main__":
    unittest.main()
