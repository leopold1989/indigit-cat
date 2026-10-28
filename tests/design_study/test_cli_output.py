from contextlib import ExitStack, redirect_stderr, redirect_stdout
from dataclasses import dataclass
from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import patch

from tools.design_study.cli import main, plan_document
from tools.design_study.definition import load_definition
from tools.design_study.errors import ErrorCode, StudyError
from tools.design_study.planning import make_plan


@dataclass(frozen=True, slots=True)
class Analysis:
    state: str = "analyzed"


@dataclass(frozen=True, slots=True)
class Feasibility:
    feasible: bool = True


@dataclass(frozen=True, slots=True)
class Candidate:
    feasibility: Feasibility = Feasibility()


@dataclass(frozen=True, slots=True)
class Output:
    z: tuple = ({}, [], "中文\"\n\t\u0000", True, False, None, 7, 1.25, -0.0)
    status: str = "compared"
    state: str = "reproduced"
    complete: bool = True
    candidates: tuple[Candidate, ...] = (Candidate(),)
    analysis: Analysis = Analysis()


# Handwritten byte contract, independent of the formatter under test.
EXPECTED = r'''{
  "analysis": {
    "state": "analyzed"
  },
  "candidates": [
    {
      "feasibility": {
        "feasible": true
      }
    }
  ],
  "complete": true,
  "state": "reproduced",
  "status": "compared",
  "z": [
    {},
    [],
    "\u4e2d\u6587\"\n\t\u0000",
    true,
    false,
    null,
    7,
    1.25,
    -0.0
  ]
}'''

BRANCHES = (
    ("bundle", "bundle.create_bundle", ["--study", "study", "--output", "out", "--rights", "rights"]),
    ("verify", "bundle_verify.verify_bundle", ["--bundle", "bundle"]),
    ("report", "report.write_report", ["--study", "study", "--output", "out"]),
    ("inspect", "integrity.inspect_study", ["--study", "study"]),
    ("replay", "replay.replay_study", ["--study", "study", "--solver", "solver"]),
    ("sensitivity", "sensitivity.sensitivity_study", ["--study", "study", "--group", "g", "--parameter", "p", "--metric", "m"]),
    ("compare", "comparison.compare_study", ["--study", "study"]),
    ("evaluate", "targets.evaluate_study", ["--study", "study"]),
)


class CliOutputTests(unittest.TestCase):
    def invoke(self, branch, result=Output(), *, error=None, budget=None):
        command, function, arguments = branch
        stdout, stderr = StringIO(), StringIO()
        with ExitStack() as stack:
            stack.enter_context(patch("sys.argv", ["design-study", command, *arguments]))
            stack.enter_context(patch("tools.design_study." + function, return_value=result, side_effect=error))
            if budget is not None:
                stack.enter_context(patch("tools.design_study.record_io.MAX_METADATA_BYTES", budget))
            stack.enter_context(redirect_stdout(stdout))
            stack.enter_context(redirect_stderr(stderr))
            try:
                status = main()
            except ValueError:
                self.assertEqual((stdout.getvalue(), stderr.getvalue()), ("", ""))
                raise
        return status, stdout.getvalue(), stderr.getvalue()

    def test_all_pretty_branches_preserve_exact_text_and_single_newline(self):
        for branch in BRANCHES:
            with self.subTest(command=branch[0]):
                self.assertEqual(self.invoke(branch), (0, EXPECTED + "\n", ""))

    def test_incomplete_results_preserve_text_and_failure_exit(self):
        cases = (
            ("inspect", Output(complete=False), EXPECTED.replace('"complete": true', '"complete": false')),
            ("replay", Output(state="failed"), EXPECTED.replace('"state": "reproduced"', '"state": "failed"')),
            ("sensitivity", Output(analysis=Analysis("missing")), EXPECTED.replace('"state": "analyzed"', '"state": "missing"')),
            ("compare", Output(status="missing"), EXPECTED.replace('"status": "compared"', '"status": "missing"')),
            ("evaluate", Output(candidates=(Candidate(Feasibility(False)),)), EXPECTED.replace('"feasible": true', '"feasible": false')),
        )
        for command, result, expected in cases:
            branch = next(item for item in BRANCHES if item[0] == command)
            with self.subTest(command=command):
                self.assertEqual(self.invoke(branch, result), (1, expected + "\n", ""))

    def test_empty_evaluation_is_failure(self):
        branch = BRANCHES[-1]
        expected = EXPECTED.replace('"candidates": [\n    {\n      "feasibility": {\n        "feasible": true\n      }\n    }\n  ]', '"candidates": []')
        self.assertEqual(self.invoke(branch, Output(candidates=())), (1, expected + "\n", ""))

    def test_all_branches_preserve_study_error_without_success_stdout(self):
        for branch in BRANCHES:
            with self.subTest(command=branch[0]):
                self.assertEqual(self.invoke(branch, error=StudyError(ErrorCode.INPUT, "$.x", "bad input")),
                                 (2, "", '{"error": {"code": "invalid_input", "path": "$.x", "reason": "bad input"}}\n'))

    def test_all_branches_preserve_oserror_path_without_success_stdout(self):
        paths = ("out", "bundle", "out", "study", "study", "study", "study", "study")
        for branch, path in zip(BRANCHES, paths):
            with self.subTest(command=branch[0]):
                self.assertEqual(self.invoke(branch, error=OSError("unavailable")),
                                 (1, "", '{"error": {"code": "output_io", "path": "' + path + '", "reason": "unavailable"}}\n'))

    def test_all_branches_reject_nonfinite_numbers_without_printing(self):
        for branch in BRANCHES:
            for value in (float("nan"), float("inf"), float("-inf")):
                with self.subTest(command=branch[0], value=value):
                    with self.assertRaisesRegex(ValueError, "Out of range float values are not JSON compliant"):
                        self.invoke(branch, Output(z=(value,)))

    def test_three_metadata_budgets_accept_equality_and_reject_one_byte_over(self):
        for branch, noun in zip(BRANCHES[-3:], ("sensitivity", "comparison", "evaluation")):
            with self.subTest(command=branch[0], boundary="equal"):
                self.assertEqual(self.invoke(branch, budget=len(EXPECTED.encode("utf-8"))), (0, EXPECTED + "\n", ""))
            with self.subTest(command=branch[0], boundary="over"):
                self.assertEqual(self.invoke(branch, budget=len(EXPECTED.encode("utf-8")) - 1),
                                 (2, "", '{"error": {"code": "resource_budget", "path": "$stdout", "reason": "' + noun + ' exceeds bounded metadata output"}}\n'))

    def test_plan_document_matches_frozen_real_fixture(self):
        plan = make_plan(load_definition(Path(__file__).parent / "fixtures/four_cases.json"))
        self.assertEqual(plan_document(plan), PLAN_EXPECTED)

    def test_plan_document_rejects_nonfinite_options(self):
        from dataclasses import replace
        plan = make_plan(load_definition(Path(__file__).parent / "fixtures/four_cases.json"))
        for value in (float("nan"), float("inf"), float("-inf")):
            case = replace(plan.cases[0], options=(("mass-kg", value),))
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "Out of range float values are not JSON compliant"):
                    plan_document(replace(plan, cases=(case,)))


# Frozen from unchanged 57de3ec cli.py before C02 refactoring.
PLAN_EXPECTED = '{\n  "cases": [\n    {\n      "candidate_id": "base",\n      "case_id": "dc726b9094647c5569361fda7c43b7d27cacd6e3d16507bbcb40662d1af75701",\n      "contract": {\n        "csv_schema": "longitudinal-demo-1",\n        "manifest_schema": "vehicle-experiment-manifest-1",\n        "model_version": "assumed-1d-v0.1"\n      },\n      "expected_rows": 4,\n      "options": {\n        "air-density-kg-m3": 1.225,\n        "brake": 0.0,\n        "drag-area-m2": 0.65,\n        "duration": 0.025,\n        "friction-coefficient": 0.9,\n        "initial-speed": 0.0,\n        "mass-kg": 1600.0,\n        "road-grade": 0.0,\n        "rolling-coefficient": 0.012,\n        "step-s": 0.01,\n        "throttle": 0.7,\n        "wheel-radius-m": 0.31,\n        "wind": 0.0\n      },\n      "scenario_id": "flat"\n    },\n    {\n      "candidate_id": "base",\n      "case_id": "5cf09928bc564035249bd272b557b6a7d348e43648ce14ec983420b18bfaa235",\n      "contract": {\n        "csv_schema": "longitudinal-grade-demo-1",\n        "manifest_schema": "vehicle-experiment-manifest-1",\n        "model_version": "assumed-1d-grade-v0.1"\n      },\n      "expected_rows": 4,\n      "options": {\n        "air-density-kg-m3": 1.225,\n        "brake": 0.0,\n        "drag-area-m2": 0.65,\n        "duration": 0.025,\n        "friction-coefficient": 0.9,\n        "initial-speed": 0.0,\n        "mass-kg": 1600.0,\n        "road-grade": 0.05,\n        "rolling-coefficient": 0.012,\n        "step-s": 0.01,\n        "throttle": 0.7,\n        "wheel-radius-m": 0.31,\n        "wind": 0.0\n      },\n      "scenario_id": "uphill"\n    },\n    {\n      "candidate_id": "light",\n      "case_id": "326151df73b8b0940438b090042cf861e27517f513958bcb0616824cecd65f86",\n      "contract": {\n        "csv_schema": "longitudinal-demo-1",\n        "manifest_schema": "vehicle-experiment-manifest-1",\n        "model_version": "assumed-1d-v0.1"\n      },\n      "expected_rows": 4,\n      "options": {\n        "air-density-kg-m3": 1.225,\n        "brake": 0.0,\n        "drag-area-m2": 0.65,\n        "duration": 0.025,\n        "friction-coefficient": 0.9,\n        "initial-speed": 0.0,\n        "mass-kg": 1400.0,\n        "road-grade": 0.0,\n        "rolling-coefficient": 0.012,\n        "step-s": 0.01,\n        "throttle": 0.7,\n        "wheel-radius-m": 0.31,\n        "wind": 0.0\n      },\n      "scenario_id": "flat"\n    },\n    {\n      "candidate_id": "light",\n      "case_id": "f0ae11a989aa03399e227d86ae4ab471935629af9c19ef6ba0c4686d23869265",\n      "contract": {\n        "csv_schema": "longitudinal-grade-demo-1",\n        "manifest_schema": "vehicle-experiment-manifest-1",\n        "model_version": "assumed-1d-grade-v0.1"\n      },\n      "expected_rows": 4,\n      "options": {\n        "air-density-kg-m3": 1.225,\n        "brake": 0.0,\n        "drag-area-m2": 0.65,\n        "duration": 0.025,\n        "friction-coefficient": 0.9,\n        "initial-speed": 0.0,\n        "mass-kg": 1400.0,\n        "road-grade": 0.05,\n        "rolling-coefficient": 0.012,\n        "step-s": 0.01,\n        "throttle": 0.7,\n        "wheel-radius-m": 0.31,\n        "wind": 0.0\n      },\n      "scenario_id": "uphill"\n    }\n  ],\n  "estimated_invocations": 8,\n  "estimated_rows": 16,\n  "limits": {\n    "case_timeout_s": 10.0,\n    "max_cases": 4,\n    "max_csv_bytes": 1048576,\n    "max_disk_bytes": 16777216,\n    "max_invocations": 8,\n    "total_timeout_s": 80.0\n  },\n  "model": "legacy",\n  "native_defaults_reference": {\n    "binding": "each case\'s model_version; unselected native options are not wrapper parameters",\n    "limitations": "extended air-density-kg-m3 is compatibility input; native ambient/altitude atmosphere replaces it",\n    "reference": "src/simulation.cpp; include/vehicle/extended.hpp; src/extended.cpp assumedExtendedDemo",\n    "source": "assumed"\n  },\n  "powertrain": "combustion",\n  "schema": "longitudinal-design-plan-1",\n  "study_id": "four_cases",\n  "study_identity": "b44e635919711f049b94d76b9fb1fb224a26a18781728dc46e2269ebeab0b0b2"\n}'
