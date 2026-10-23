from dataclasses import replace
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
from tools.design_study.planning import make_plan
from tools.design_study.record_types import MetricState, RecordStatus

ROOT = Path(__file__).resolve().parents[2]


class SensitivityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="sensitivity-records-")
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        fixture = json.loads((ROOT / "tests/design_study/fixtures/native_legacy.json").read_text(encoding="utf-8"))
        for relative, content in fixture["files"].items():
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content.encode())
        self.original = inspect_study(root)
        self.study = load_definition(ROOT / "tests/design_study/fixtures/sensitivity.json")

    def module(self):
        self.assertIsNotNone(importlib.util.find_spec("tools.design_study.sensitivity"), "sensitivity implementation missing")
        from tools.design_study import sensitivity
        return sensitivity

    def crossing(self):
        plan = make_plan(self.study)
        values = {"a_low": 10, "b_low": 9, "a_base": 9, "b_base": 10, "a_high": 8, "b_high": 11}
        records = []
        for case in plan.cases:
            original = self.original.cases[0]
            metrics = tuple(replace(metric, case_id=case.case_id,
                            value=values[case.candidate_id] if metric.name == "final_speed_mps" else metric.value)
                            for metric in original.metrics)
            records.append(replace(original, case_id=case.case_id, candidate_id=case.candidate_id, metrics=metrics))
        return replace(self.original, study_identity=self.study.study_identity, cases=tuple(records))

    def analyze(self, index=None, study=None):
        module = self.module()
        study = self.study if study is None else study
        return module.analyze_sensitivity(study, self.crossing() if index is None else index, study.sensitivities[0])

    def test_actual_baselines_unequal_deltas_units_and_metric_lineage(self) -> None:
        result = self.analyze()
        responses = {(item.family_id, item.level): item for item in result.scenarios[0].responses}
        a, b = responses[("a", "low")], responses[("b", "low")]
        self.assertEqual((a.baseline.parameter_value, a.point.parameter_value, a.delta_input, a.delta_output), (1600, 1400, -200, 1))
        self.assertEqual((b.delta_input, b.delta_output), (-150, -1))
        self.assertAlmostEqual(a.quotient, -0.005)
        self.assertAlmostEqual(b.quotient, 1 / 150)
        self.assertEqual((a.input_unit, a.output_unit, a.quotient_unit), ("kg", "m/s", "(m/s)/(kg)"))
        self.assertEqual((a.point.evidence.column, a.point.evidence.row), ("speed_x_m_s", 3))
        self.assertEqual(a.point.evidence.csv_sha256, a.point.csv.sha256)
        self.assertNotEqual(a.baseline.case_id, a.point.case_id)

    def test_matched_families_cross_and_front_membership_maps_to_family_ids(self) -> None:
        scenario = self.analyze().scenarios[0]
        self.assertEqual(scenario.ranking.state, "reversal")
        relations = {relation.level: relation.relation for relation in scenario.ranking.pairs[0].relations}
        self.assertEqual(relations, {"low": "a_better", "baseline": "b_better", "high": "b_better"})
        fronts = {front.level: front.frontier_families for front in scenario.fronts}
        self.assertEqual(fronts, {"low": ("a",), "baseline": ("b",), "high": ("b",)})
        self.assertEqual(scenario.frontier_state, "changed")
        self.assertEqual(scenario.ranking.numerical_robustness, "undetermined")

    def test_nonmonotone_single_response_is_not_a_family_rank_reversal(self) -> None:
        index = self.crossing()
        records = []
        for record in index.cases:
            values = {"a_low": 10, "a_base": 8, "a_high": 9, "b_low": 1, "b_base": 2, "b_high": 3}
            records.append(replace(record, metrics=tuple(replace(metric, value=values[record.candidate_id])
                           if metric.name == "final_speed_mps" else metric for metric in record.metrics)))
        scenario = self.analyze(replace(index, cases=tuple(records))).scenarios[0]
        self.assertEqual(scenario.ranking.state, "unchanged")

    def test_exact_recorded_ties_have_no_invented_noise_threshold(self) -> None:
        index = self.crossing()
        records = tuple(replace(record, metrics=tuple(replace(metric, value=10) if metric.name == "final_speed_mps" else metric
                                                     for metric in record.metrics)) for record in index.cases)
        scenario = self.analyze(replace(index, cases=records)).scenarios[0]
        self.assertEqual(scenario.ranking.state, "tied")
        self.assertTrue(all(front.frontier_families == ("a", "b") for front in scenario.fronts))
        self.assertTrue(all(response.quotient == 0 for response in scenario.responses))

    def test_zero_perturbation_and_failed_missing_or_partial_points_never_trusted_slopes(self) -> None:
        declaration = self.study.sensitivities[0]
        candidates = list(self.study.candidates)
        candidates[0] = replace(candidates[0], overrides=tuple(replace(parameter, value=1600) if parameter.name == "mass-kg" else parameter
                                                             for parameter in candidates[0].overrides))
        zero = self.analyze(study=replace(self.study, candidates=tuple(candidates)))
        response = next(item for item in zero.scenarios[0].responses if (item.family_id, item.level) == ("a", "low"))
        self.assertEqual((response.delta_input, response.quotient, response.state), (0, None, "unavailable"))
        self.assertIn("zero", response.reason)
        index = self.crossing()
        for changed in (replace(index.cases[0], status=RecordStatus.PARTIAL), replace(index.cases[0], execution_status="failed"),
                        replace(index.cases[0], metrics=tuple(replace(metric, state=MetricState.UNKNOWN, value=None)
                                if metric.name == declaration.metric else metric for metric in index.cases[0].metrics))):
            with self.subTest(changed=changed.status):
                scenario = self.analyze(replace(index, cases=(changed,) + index.cases[1:])).scenarios[0]
                response = next(item for item in scenario.responses if (item.family_id, item.level) == ("a", "low"))
                self.assertEqual((response.quotient, response.state), (None, "unavailable"))
                self.assertEqual(scenario.ranking.state, "undetermined")
                self.assertEqual(scenario.frontier_state, "undetermined")

    def test_finite_difference_overflow_and_tiny_nonzero_quotient_overflow_explicit(self) -> None:
        module = self.module()
        responses = self.analyze().scenarios[0].responses
        item = responses[0]
        for x0, x1, y0, y1, expected in ((0, 1e-320, 0, 1, "nonfinite_quotient"),
                                        (0, 1, -1e308, 1e308, "nonfinite_output_difference"),
                                        (-1e308, 1e308, 0, 1, "nonfinite_input_difference")):
            baseline = replace(item.baseline, parameter_value=x0, evidence=replace(item.baseline.evidence, value=y0))
            point = replace(item.point, parameter_value=x1, evidence=replace(item.point.evidence, value=y1))
            result = module.local_response(baseline, point)
            self.assertEqual((result.state, result.quotient), ("unavailable", None))
            self.assertEqual(result.reason, expected)
        result = module.local_response(replace(item.baseline, parameter_value=0, evidence=replace(item.baseline.evidence, value=0)),
                                       replace(item.point, parameter_value=1, evidence=replace(item.point.evidence, value=2)))
        self.assertEqual((result.delta_input, result.delta_output, result.quotient), (1, 2, 2))

    def test_missing_direction_and_incompatible_endpoint_are_undetermined(self) -> None:
        scenario = self.analyze(study=replace(self.study, objectives=())).scenarios[0]
        self.assertEqual(scenario.ranking.state, "undetermined")
        self.assertIn("direction", scenario.ranking.reason)
        self.assertTrue(all(item.state == "available" for item in scenario.responses))
        index = self.crossing()
        changed = replace(index.cases[0], end_time_s=0.04, metrics=tuple(replace(metric, end_time_s=0.04) for metric in index.cases[0].metrics))
        scenario = self.analyze(replace(index, cases=(changed,) + index.cases[1:])).scenarios[0]
        self.assertEqual(scenario.ranking.state, "undetermined")
        self.assertIsNone(next(item for item in scenario.responses if item.point.candidate_id == "a_low").quotient)

    def test_selection_requires_unique_frozen_declaration_not_post_run_relationships(self) -> None:
        module = self.module()
        selection = module.SensitivitySelection("designs", "mass-kg", "final_speed_mps")
        self.assertEqual(module.select_declaration(self.study, selection).id, "mass_speed")
        with self.assertRaises(StudyError):
            module.select_declaration(replace(self.study, sensitivities=()), selection)
        other = replace(self.study.sensitivities[0], id="another")
        with self.assertRaises(StudyError):
            module.select_declaration(replace(self.study, sensitivities=self.study.sensitivities + (other,)), selection)
        chosen = module.select_declaration(replace(self.study, sensitivities=self.study.sensitivities + (other,)),
                                           replace(selection, declaration_id="another"))
        self.assertEqual(chosen.id, "another")

    def test_tie_transition_is_not_claimed_unchanged_or_a_strict_reversal(self) -> None:
        index = self.crossing()
        records = tuple(replace(record, metrics=tuple(replace(metric, value=10 if record.candidate_id.endswith("low") else
                                    12 if record.candidate_id.startswith("a") else 9)
                                    if metric.name == "final_speed_mps" else metric for metric in record.metrics)) for record in index.cases)
        self.assertEqual(self.analyze(replace(index, cases=records)).scenarios[0].ranking.state, "tie_changed")

    def test_cli_help_and_missing_definition(self) -> None:
        argv = [sys.executable, "-m", "tools.design_study", "sensitivity"]
        help_result = subprocess.run(argv + ["--help"], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(help_result.returncode, 0)
        missing = Path(self.temp.name) / "missing"
        result = subprocess.run(argv + ["--study", str(missing), "--group", "designs", "--parameter", "mass-kg", "--metric", "final_speed_mps"],
                                cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stderr)["error"]["path"], str(missing / "definition.json"))

    def test_nonfeasible_complete_points_keep_responses_but_cannot_claim_matched_ranking(self) -> None:
        study = replace(self.study, targets=(replace(self.study.targets[0], threshold=9.5),))
        scenario = self.analyze(study=study).scenarios[0]
        self.assertTrue(all(response.state == "available" for response in scenario.responses))
        self.assertEqual(scenario.ranking.state, "undetermined")
        self.assertEqual({front.level: front.frontier_families for front in scenario.fronts},
                         {"low": ("a",), "baseline": ("b",), "high": ("b",)})

    def test_metric_need_not_be_target_metric(self) -> None:
        declaration = replace(self.study.sensitivities[0], metric="final_legacy_work_j")
        objective = replace(self.study.objectives[0], metric="final_legacy_work_j")
        study = replace(self.study, sensitivities=(declaration,), objectives=(objective,))
        scenario = self.analyze(study=study).scenarios[0]
        self.assertTrue(all(response.state == "available" and response.quotient_unit == "(J)/(kg)" for response in scenario.responses))
        self.assertEqual(scenario.ranking.state, "tied")

    def test_opposite_orders_in_different_scenarios_are_not_a_reversal(self) -> None:
        uphill = load_definition(ROOT / "tests/design_study/fixtures/four_cases.json").scenarios[1]
        group = replace(self.study.comparison_groups[0], scenario_ids=("flat", "uphill"))
        study = replace(self.study, scenarios=self.study.scenarios + (uphill,), comparison_groups=(group,),
                        targets=(replace(self.study.targets[0], scenario_ids=("flat", "uphill")),),
                        limits=replace(self.study.limits, max_cases=12, max_invocations=24))
        records = []
        for case in make_plan(study).cases:
            original = self.original.cases[0 if case.scenario_id == "flat" else 1]
            a_better = case.scenario_id == "flat"
            value = 10 if case.candidate_id.startswith("a") == a_better else 9
            metrics = tuple(replace(metric, case_id=case.case_id, value=value) if metric.name == "final_speed_mps" else
                            replace(metric, case_id=case.case_id) for metric in original.metrics)
            records.append(replace(original, case_id=case.case_id, candidate_id=case.candidate_id, metrics=metrics))
        result = self.analyze(replace(self.original, cases=tuple(records)), study)
        self.assertEqual([scenario.ranking.state for scenario in result.scenarios], ["unchanged", "unchanged"])


if __name__ == "__main__":
    unittest.main()
