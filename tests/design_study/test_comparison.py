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
from tools.design_study.record_io import encoded_index
from tools.design_study.record_types import MetricState, RecordStatus
from tools.design_study.schema import Direction, Objective
from tools.design_study.targets import evaluate_case
from tools.design_study.targets import summarize_candidate

ROOT = Path(__file__).resolve().parents[2]


class ComparisonTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="study-comparison-")
        self.addCleanup(self.temp.cleanup)
        self.study = Path(self.temp.name) / "archive"
        fixture = json.loads((ROOT / "tests/design_study/fixtures/native_legacy.json").read_text(encoding="utf-8"))
        for relative, content in fixture["files"].items():
            path = self.study / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content.encode())
        self.definition = load_definition(self.study / "definition.json")
        self.index = inspect_study(self.study)
        self.case = self.index.cases[0]
        self.objectives = (Objective("final_speed_mps", Direction.MAXIMIZE),
                           Objective("final_legacy_work_j", Direction.MINIMIZE))

    def module(self):
        self.assertIsNotNone(importlib.util.find_spec("tools.design_study.comparison"), "Pareto comparison implementation missing")
        from tools.design_study import comparison
        return comparison

    def points(self):
        module = self.module()
        points = []
        for name, speed, work in (("a", 10, 5), ("b", 8, 6), ("c", 12, 8), ("d", 10, 5), ("e", 9, 9)):
            metrics = tuple(replace(metric, case_id=name, value={"final_speed_mps": speed,
                            "final_legacy_work_j": work}.get(metric.name, metric.value)) for metric in self.case.metrics)
            record = replace(self.case, case_id=name, candidate_id=name, metrics=metrics)
            feasible = evaluate_case(record, (replace(self.definition.targets[0], threshold=0),)).feasibility
            points.append(module.ComparisonPoint("legacy", "combustion", record, feasible))
        return tuple(points)

    def compare(self, points, objectives=None):
        module = self.module()
        scope = module.ComparisonScope("five", "flat", tuple(point.record.candidate_id for point in points), ("mass-kg",))
        return module.compare_points(scope, self.objectives if objectives is None else objectives, points)

    def test_hand_selected_five_points_keep_tradeoffs_and_exact_ties(self) -> None:
        result = self.compare(self.points())
        self.assertEqual(result.status, "compared")
        self.assertEqual(result.frontier, ("a", "c", "d"))
        entries = {entry.case_id: entry for entry in result.entries}
        self.assertEqual(entries["b"].dominated_by, ("a", "d"))
        self.assertEqual(entries["e"].dominated_by, ("a", "c", "d"))
        self.assertEqual([entries[name].disposition for name in ("a", "b", "c", "d", "e")],
                         ["frontier", "dominated", "frontier", "frontier", "dominated"])
        self.assertEqual(entries["a"].objective_evidence[1].name, "final_legacy_work_j")
        self.assertEqual(entries["a"].objective_evidence[1].value, 5)

    def test_permutation_changes_neither_front_nor_serialized_entries(self) -> None:
        points = self.points()
        left, right = self.compare(points), self.compare(tuple(reversed(points)))
        self.assertEqual(left.entries, right.entries)
        self.assertEqual(left.frontier, right.frontier)

    def test_all_infeasible_and_no_required_never_enter_front(self) -> None:
        for targets in ((), (replace(self.definition.targets[0], threshold=100),)):
            points = tuple(replace(point, feasibility=evaluate_case(point.record, targets).feasibility) for point in self.points())
            result = self.compare(points)
            self.assertEqual((result.status, result.frontier), ("no_feasible_candidates", ()))
            self.assertTrue(all(entry.reasons[0].code == "not_feasible" for entry in result.entries))

    def test_unknown_partial_inapplicable_nonfinite_and_missing_objectives_excluded(self) -> None:
        point = self.points()[0]
        for change in ({"state": MetricState.UNKNOWN}, {"state": MetricState.PARTIAL},
                       {"state": MetricState.INAPPLICABLE}, {"value": None}, {"value": float("inf")}, {"value": float("nan")}):
            with self.subTest(change=change):
                metrics = tuple(replace(metric, **change) if metric.name == "final_speed_mps" else metric for metric in point.record.metrics)
                result = self.compare((replace(point, record=replace(point.record, metrics=metrics)),))
                self.assertEqual(result.frontier, ())
                self.assertEqual(result.entries[0].reasons[0].code, "objective_unavailable")
        missing = replace(point.record, metrics=tuple(metric for metric in point.record.metrics if metric.name != "final_speed_mps"))
        self.assertEqual(self.compare((replace(point, record=missing),)).entries[0].reasons[0].code, "objective_missing")

    def test_registry_units_reduction_frame_column_and_hash_not_first_point_oracle(self) -> None:
        points = self.points()[:2]
        for change in ({"unit": "km/h"}, {"method": "average"}, {"frame": "scalar"},
                       {"column": "wheel_source_W"}, {"csv_sha256": "bad"}, {"end_time_s": 99}, {"row": 999}):
            with self.subTest(change=change):
                metrics = tuple(replace(metric, **change) if metric.name == "final_speed_mps" else metric for metric in points[0].record.metrics)
                bad = replace(points[0], record=replace(points[0].record, metrics=metrics))
                result = self.compare((bad, points[1]))
                self.assertEqual(result.frontier, ("b",))
                self.assertEqual(result.entries[0].reasons[0].code, "objective_evidence_mismatch")

    def test_differing_actual_endpoint_model_schema_or_powertrain_reject_whole_group(self) -> None:
        a, b = self.points()[:2]
        changed_endpoint = replace(b.record, end_time_s=0.04,
                                   metrics=tuple(replace(metric, end_time_s=0.04) for metric in b.record.metrics))
        for changed, field in ((replace(b, record=changed_endpoint), "actual_endpoint_s"),
                               (replace(b, record=replace(b.record, model_version="other")), "model_version"),
                               (replace(b, record=replace(b.record, csv_schema="other")), "csv_schema"),
                               (replace(b, powertrain="electric"), "powertrain")):
            with self.subTest(field=field):
                result = self.compare((a, changed))
                self.assertEqual((result.status, result.frontier), ("incompatible", ()))
                self.assertIn(field, result.incompatible_fields)
                self.assertTrue(all(entry.reasons[0].code == "incompatible_group" for entry in result.entries))

    def test_no_objectives_empty_scope_and_failed_record_are_distinct(self) -> None:
        self.assertEqual(self.compare(self.points(), ()).status, "no_objectives")
        self.assertEqual(self.compare(()).status, "empty")
        point = self.points()[0]
        for record in (replace(point.record, status=RecordStatus.PARTIAL), replace(point.record, execution_status="failed")):
            self.assertEqual(self.compare((replace(point, record=record),)).frontier, ())

    def test_real_archive_uses_declared_objective_and_same_snapshot_binding(self) -> None:
        report = self.module().compare_study(self.study)
        self.assertEqual(report.schema, "longitudinal-design-comparison-1")
        self.assertEqual(report.definition, self.index.definition)
        self.assertEqual(report.plan, self.index.plan)
        self.assertEqual(report.execution, self.index.execution)
        self.assertEqual(report.index_sha256, hashlib.sha256(encoded_index(self.index)).hexdigest())
        self.assertEqual((report.numerical_reproduction, report.scientific_validation), ("not_checked", "unvalidated"))
        self.assertEqual(len(report.comparisons), 2)
        self.assertTrue(all(result.status == "compared" for result in report.comparisons))
        self.assertEqual({entry.candidate_id for result in report.comparisons for entry in result.entries}, {"base", "light"})

    def test_per_case_feasibility_not_all_scenario_candidate_aggregate_filters_points(self) -> None:
        module = self.module()
        targets = (replace(self.definition.targets[0], threshold=0.03),)
        evaluated = tuple(evaluate_case(case, targets) for case in self.index.cases)
        aggregate = summarize_candidate("base", tuple(case for case in evaluated if case.candidate_id == "base"))
        self.assertFalse(aggregate.feasibility.feasible)
        for scenario, expected_status in (("flat", "compared"), ("uphill", "no_feasible_candidates")):
            points = tuple(module.ComparisonPoint("legacy", "combustion", case, evaluate_case(case, targets).feasibility)
                           for case in self.index.cases if case.scenario_id == scenario)
            scope = module.ComparisonScope("mass", scenario, ("base", "light"), ("mass-kg",))
            result = module.compare_points(scope, self.definition.objectives, points)
            self.assertEqual(result.status, expected_status)
            if scenario == "flat":
                self.assertEqual(tuple(entry.candidate_id for entry in result.entries if entry.disposition == "frontier"), ("light",))

    def test_scenario_mismatch_is_excluded_and_distinct_model_cannot_be_normalized(self) -> None:
        a, b = self.points()[:2]
        wrong_scenario = replace(b, record=replace(b.record, scenario_id="uphill"))
        result = self.compare((a, wrong_scenario))
        self.assertEqual(result.frontier, ("a",))
        self.assertEqual(result.entries[1].reasons[0].code, "outside_scope")
        mixed = self.compare((a, replace(b, model="extended")), self.objectives[:1])
        self.assertEqual(mixed.status, "incompatible")
        self.assertIn("model", mixed.incompatible_fields)

    def test_no_groups_is_explicit_and_definition_byte_change_during_inspection_rejects(self) -> None:
        from unittest.mock import patch
        module = self.module()
        with patch.object(module, "load_definition", return_value=replace(self.definition, comparison_groups=())):
            report = module.compare_study(self.study)
        self.assertEqual((report.status, report.comparisons), ("no_groups", ()))
        original_inspect = module.inspect_study
        def inspect_then_change(root):
            result = original_inspect(root)
            with (root / "definition.json").open("ab") as stream:
                stream.write(b" ")
            return result
        with patch.object(module, "inspect_study", side_effect=inspect_then_change), self.assertRaises(StudyError) as raised:
            module.compare_study(self.study)
        self.assertIn("definition bytes changed", raised.exception.reason)

    def test_current_record_reads_ignore_cached_fronts_and_are_read_only(self) -> None:
        module = self.module()
        (self.study / "frontier.json").write_text('{"frontier":["invented"]}', encoding="utf-8")
        (self.study / self.case.csv.path).rename(self.study / (self.case.csv.path + ".omitted"))
        before = {str(p.relative_to(self.study)): hashlib.sha256(p.read_bytes()).hexdigest() for p in self.study.rglob("*") if p.is_file()}
        report = module.compare_study(self.study)
        entry = next(entry for result in report.comparisons for entry in result.entries if entry.case_id == self.case.case_id)
        self.assertEqual(entry.disposition, "excluded")
        self.assertEqual(entry.reasons[0].code, "not_feasible")
        self.assertEqual(before, {str(p.relative_to(self.study)): hashlib.sha256(p.read_bytes()).hexdigest() for p in self.study.rglob("*") if p.is_file()})

    def test_post_run_objective_edit_rejected(self) -> None:
        module = self.module()
        path = self.study / "definition.json"
        raw = json.loads(path.read_text())
        raw["objectives"][0]["direction"] = "minimize"
        path.write_text(json.dumps(raw), encoding="utf-8")
        with self.assertRaises(StudyError):
            module.compare_study(self.study)

    def test_cli_happy_unknown_and_missing_input(self) -> None:
        self.module()
        argv = [sys.executable, "-m", "tools.design_study", "compare", "--study", str(self.study)]
        happy = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(happy.returncode, 0, happy.stderr)
        self.assertEqual(json.loads(happy.stdout)["schema"], "longitudinal-design-comparison-1")
        for case in self.index.cases:
            (self.study / case.csv.path).unlink()
        failed = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(failed.returncode, 1, failed.stderr)
        self.assertTrue(all(not result["frontier"] for result in json.loads(failed.stdout)["comparisons"]))
        missing = self.study / "missing"
        bad = subprocess.run(argv[:-1] + [str(missing)], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(bad.returncode, 2)
        self.assertEqual(json.loads(bad.stderr)["error"]["path"], str(missing / "definition.json"))


if __name__ == "__main__":
    unittest.main()
