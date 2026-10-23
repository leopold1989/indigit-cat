"""Behavior contracts: malformed inputs must never become runnable plans."""

import copy
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import FrozenInstanceError
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools.design_study import StudyError, load_definition, make_plan

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/design_study/fixtures/four_cases.json"


@contextmanager
def propagate_error() -> Iterator[None]:
    yield


class DefinitionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="study-r1-")
        self.addCleanup(self.temp.cleanup)
        self.input = Path(self.temp.name) / "study.json"
        self.raw = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def invoke(self, command: str = "plan") -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "tools.design_study", command, "--input", str(self.input)],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False,
        )

    def write(self) -> None:
        self.input.write_text(json.dumps(self.raw, ensure_ascii=True), encoding="utf-8")

    def check_rejection(self, path: str) -> None:
        before = set(Path(self.temp.name).iterdir())
        result = self.invoke()
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertEqual(json.loads(result.stderr)["error"]["path"], path)
        self.assertEqual(set(Path(self.temp.name).iterdir()), before)

    def test_four_cases_when_two_candidates_cross_two_scenarios(self) -> None:
        # Given: independently hand-counted 2 x 2 with 0.025/0.01 -> 4 rows.
        self.write()
        # When: drive the actual CLI, including expansion and serialization.
        result = self.invoke()
        # Then: removing expansion, initialization, or replay reservation fails.
        self.assertEqual(result.returncode, 0, result.stderr)
        plan = json.loads(result.stdout)
        self.assertEqual(len(plan["cases"]), 4)
        self.assertEqual(plan["estimated_invocations"], 8)
        self.assertEqual([case["expected_rows"] for case in plan["cases"]], [4] * 4)
        self.assertEqual(len({case["case_id"] for case in plan["cases"]}), 4)
        self.assertEqual([case["options"]["mass-kg"] for case in plan["cases"]], [1600, 1600, 1400, 1400])

    def test_identity_when_key_order_or_number_notation_changes(self) -> None:
        self.write()
        first = self.invoke()
        self.raw["baseline"]["mass-kg"]["value"] = 1600.0
        self.raw["baseline"]["wind"]["value"] = -0.0
        self.input.write_text(json.dumps(self.raw, sort_keys=True), encoding="utf-8")
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(first.stdout), json.loads(result.stdout))

    def test_identity_when_a_physical_input_changes(self) -> None:
        self.write()
        first = self.invoke("validate")
        self.raw["baseline"]["mass-kg"]["value"] = 1700
        self.write()
        result = self.invoke("validate")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotEqual(json.loads(first.stdout)["study_identity"], json.loads(result.stdout)["study_identity"])

    def test_required_parameter_failures_have_precise_paths(self) -> None:
        for value in [None, True, "1600", float("nan"), float("inf"), -1]:
            with self.subTest(value=value):
                self.raw["baseline"]["mass-kg"]["value"] = value
                self.write()
                self.check_rejection("$.baseline.mass-kg.value")

    def test_missing_baseline_and_metadata_reject(self) -> None:
        original = copy.deepcopy(self.raw)
        for field in ["value", "unit", "source", "reference", "range", "calibration_status"]:
            with self.subTest(field=field):
                self.raw = copy.deepcopy(original)
                del self.raw["baseline"]["mass-kg"][field]
                self.write()
                self.check_rejection("$.baseline.mass-kg." + field)
        self.raw = original
        del self.raw["baseline"]["step-s"]
        self.write()
        self.check_rejection("$.baseline.step-s")

    def test_grade_domain_and_range_endpoints_reject(self) -> None:
        for field, value, path in [
            ("value", 0.31, "$.baseline.road-grade.value"),
            ("range", [-0.3, 0.31], "$.baseline.road-grade.range[1]"),
            ("range", [0.2, -0.2], "$.baseline.road-grade.range"),
        ]:
            with self.subTest(field=field, value=value):
                self.raw = json.loads(FIXTURE.read_text(encoding="utf-8"))
                self.raw["baseline"]["road-grade"][field] = value
                self.write()
                self.check_rejection(path)

    def test_unknown_fields_schema_and_duplicate_ids_reject(self) -> None:
        original = copy.deepcopy(self.raw)
        mutations = [("schema", "future", "$.schema"), ("shell", "bad", "$.shell"),
                     ("model", "dynamic", "$.model"), ("powertrain", "hybrid", "$.powertrain")]
        for field, value, path in mutations:
            with self.subTest(field=field):
                self.raw = copy.deepcopy(original)
                self.raw[field] = value
                self.write()
                self.check_rejection(path)
        self.raw = original
        self.raw["candidates"][1]["id"] = "base"
        self.write()
        self.check_rejection("$.candidates[1].id")

    def test_json_syntax_duplicate_keys_nesting_and_size_reject(self) -> None:
        cases = [("{", "$"), ('{"schema":1,"schema":2}', "$.schema"),
                 ('{"outer":{"a":1,"a":2}}', "$.outer.a"),
                 ("[" * 18 + "0" + "]" * 18, "$"), (" " * 262145, "$")]
        for content, path in cases:
            with self.subTest(path=path, size=len(content)):
                self.input.write_text(content, encoding="utf-8")
                self.check_rejection(path)

    def test_limits_reserve_run_and_replay_and_cap_rows(self) -> None:
        original = copy.deepcopy(self.raw)
        for field, value in [("max_cases", 3), ("max_invocations", 7),
                             ("max_csv_bytes", 67108865), ("case_timeout_s", True),
                             ("total_timeout_s", 1801), ("max_disk_bytes", 2147483649)]:
            with self.subTest(field=field):
                self.raw = copy.deepcopy(original)
                self.raw["limits"][field] = value
                self.write()
                self.check_rejection("$.limits." + field)
        self.raw = original
        self.raw["baseline"]["duration"].update(value=2000, range=[1, 3600])
        self.write()
        self.check_rejection("$.cases.base.flat.expected_rows")

    def test_unsupported_options_and_units_reject(self) -> None:
        original = copy.deepcopy(self.raw)
        for name in ["steer-rad", "crosswind", "aeromap", "payload"]:
            with self.subTest(name=name):
                self.raw = copy.deepcopy(original)
                self.raw["baseline"][name] = self.raw["baseline"]["wind"]
                self.write()
                self.check_rejection("$.baseline." + name)
        self.raw = original
        self.raw["baseline"]["mass-kg"]["unit"] = "lb"
        self.write()
        self.check_rejection("$.baseline.mass-kg.unit")

    def test_override_collision_and_undeclared_difference_reject(self) -> None:
        self.raw["scenarios"][0]["overrides"]["mass-kg"] = self.raw["baseline"]["mass-kg"]
        self.write()
        self.check_rejection("$.cases.light.flat.overrides.mass-kg")
        self.raw["scenarios"][0]["overrides"] = {}
        self.raw["comparison_groups"][0]["varied_parameters"] = []
        self.write()
        self.check_rejection("$.comparison_groups[0].varied_parameters")

    def test_target_metric_unit_and_reference_reject(self) -> None:
        original = copy.deepcopy(self.raw)
        for field, value in [("metric", "fuel_l"), ("unit", "km/h"),
                             ("required", 1), ("scenario_ids", ["missing"])]:
            with self.subTest(field=field):
                self.raw = copy.deepcopy(original)
                self.raw["targets"][0][field] = value
                self.write()
                self.check_rejection("$.targets[0]." + field)

    def test_extended_bounds_are_narrower_than_legacy(self) -> None:
        self.raw["model"] = "extended"
        self.raw["baseline"]["mass-kg"].update(value=50, range=[50, 2000])
        self.write()
        self.check_rejection("$.baseline.mass-kg.value")

    def test_native_row_boundary_includes_initialization(self) -> None:
        self.raw["baseline"]["duration"].update(value=1999.99, range=[1, 3600])
        self.write()
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["cases"][0]["expected_rows"], 200000)

    def test_public_core_freezes_nested_parameters_and_options(self) -> None:
        study = load_definition(FIXTURE)
        plan = make_plan(study)
        with self.assertRaises(FrozenInstanceError):
            study.baseline[0].value = 5
        with self.assertRaises(TypeError):
            plan.cases[0].options[0] = ("mass-kg", 5)
        self.assertEqual(plan.cases[0].expected_rows, 4)

    def test_core_errors_survive_exception_context_managers(self) -> None:
        self.write()
        self.raw["baseline"]["mass-kg"]["value"] = None
        self.write()
        with self.assertRaises(StudyError) as captured:
            with propagate_error():
                make_plan(load_definition(self.input))
        self.assertEqual(captured.exception.path, "$.baseline.mass-kg.value")
        self.assertEqual(captured.exception.code, "missing_input")

    def test_bounded_identifiers_strings_and_collection_counts(self) -> None:
        original = copy.deepcopy(self.raw)
        for field, value in [("study_id", "../escape"), ("study_id", "a" * 65),
                             ("title", "a" * 513), ("candidates", []),
                             ("candidates", [original["candidates"][0]] * 21)]:
            with self.subTest(field=field):
                self.raw = copy.deepcopy(original)
                self.raw[field] = value
                self.write()
                self.check_rejection("$." + field)

    def test_labels_change_study_identity_but_preserve_case_inputs(self) -> None:
        self.write()
        first = self.invoke()
        self.raw["candidates"][0]["label"] = "Renamed teaching input"
        self.write()
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        before, after = json.loads(first.stdout), json.loads(result.stdout)
        self.assertNotEqual(before["study_identity"], after["study_identity"])
        self.assertEqual(before["cases"], after["cases"])


if __name__ == "__main__":
    unittest.main()
