from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools.design_study.cli import main


FIXTURE = Path(__file__).parent / "fixtures/four_cases.json"


class AgentPreviewTests(unittest.TestCase):
    def setUp(self):
        self.definition = json.loads(FIXTURE.read_text(encoding="utf-8"))
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "input.json"

    def invoke(self, document, command="preview"):
        self.path.write_text(document, encoding="utf-8")
        stdout, stderr = StringIO(), StringIO()
        with (
            patch("sys.argv", ["design-study", command, "--input", str(self.path)]),
            patch("subprocess.Popen", side_effect=AssertionError("unexpected process launch")),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            status = main()
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        return status, stdout.getvalue(), stderr.getvalue()

    def preview(self, sort_keys=False):
        status, stdout, stderr = self.invoke(json.dumps(self.definition, sort_keys=sort_keys))
        self.assertEqual((status, stderr), (0, ""))
        return json.loads(stdout)

    def test_preview_matches_plan_and_controls_scenario_overrides(self):
        preview = self.preview()
        status, stdout, stderr = self.invoke(json.dumps(self.definition), command="plan")
        self.assertEqual((status, stderr), (0, ""))
        plan = json.loads(stdout)
        self.assertEqual(preview["study_identity"], plan["study_identity"])
        self.assertEqual(preview["cases"], plan["cases"])
        self.assertEqual((preview["estimated_runs"], preview["estimated_replays"], preview["invocations_started"]), (4, 4, 0))
        self.assertEqual(preview["baseline"][0]["source"], "assumed")
        self.assertEqual(len(preview["comparisons"]), 2)
        for pair, grade in zip(preview["comparisons"], (0.0, 0.05), strict=True):
            self.assertTrue(pair["single_variable"])
            self.assertEqual(pair["changed_parameters"], {"mass-kg": {"baseline": 1600, "candidate": 1400, "unit": "kg"}})
            self.assertEqual(pair["controlled_parameters"]["road-grade"], {"value": grade, "unit": "1"})
            baseline = next(case for case in plan["cases"] if case["case_id"] == pair["baseline_case_id"])
            self.assertEqual(baseline["scenario_id"], pair["scenario_id"])

    def test_object_key_order_and_physical_change(self):
        initial = self.preview()
        self.assertEqual(self.preview(sort_keys=True), initial)
        self.definition["candidates"][1]["overrides"]["mass-kg"]["value"] = 1500
        changed = self.preview()
        self.assertNotEqual(changed["study_identity"], initial["study_identity"])
        self.assertEqual(changed["comparisons"][0]["changed_parameters"]["mass-kg"]["candidate"], 1500)

    def test_named_baseline_controls_all_eight_pairs_even_when_listed_last(self):
        baseline = self.definition["baseline"]
        self.definition["candidates"][0]["id"] = "baseline"
        self.definition["candidates"].append({
            "id": "lower_drag", "label": "Lower drag",
            "overrides": {"drag-area-m2": baseline["drag-area-m2"] | {"value": 0.62}},
        })
        self.definition["scenarios"] = [
            {"id": f"v{speed}_rr{crr}", "label": "Synthetic scenario", "overrides": {
                "initial-speed": baseline["initial-speed"] | {"value": speed},
                "rolling-coefficient": baseline["rolling-coefficient"] | {"value": crr / 1000},
            }}
            for speed in (10, 20) for crr in (10, 12)
        ]
        self.definition["targets"] = []
        self.definition["limits"].update(max_cases=12, max_invocations=24)
        self.definition["comparison_groups"][0].update(
            candidate_ids=["lower_drag", "light", "baseline"],
            scenario_ids=[scenario["id"] for scenario in self.definition["scenarios"]],
            varied_parameters=["mass-kg", "drag-area-m2"],
        )
        preview = self.preview()
        self.assertEqual(len({case["case_id"] for case in preview["cases"]}), 12)
        self.assertEqual(len(preview["comparisons"]), 8)
        self.assertEqual((preview["estimated_runs"], preview["estimated_replays"], preview["invocations_started"]), (12, 12, 0))
        for row in preview["comparisons"]:
            self.assertEqual(row["baseline_candidate_id"], "baseline")
            self.assertTrue(row["single_variable"])
            self.assertIn("rolling-coefficient", row["controlled_parameters"])
            self.assertIn("initial-speed", row["controlled_parameters"])

    def test_multiple_and_zero_differences_are_not_single_variable(self):
        group = self.definition["comparison_groups"][0]
        group["varied_parameters"].append("drag-area-m2")
        overrides = self.definition["candidates"][1]["overrides"]
        overrides["drag-area-m2"] = self.definition["baseline"]["drag-area-m2"] | {"value": 0.62}
        pair = self.preview()["comparisons"][0]
        self.assertFalse(pair["single_variable"])
        self.assertEqual(set(pair["changed_parameters"]), {"mass-kg", "drag-area-m2"})
        self.assertEqual(pair["reason"], "multiple expanded parameters differ")
        overrides.clear()
        pair = self.preview()["comparisons"][0]
        self.assertFalse(pair["single_variable"])
        self.assertEqual(pair["reason"], "no expanded parameter differs")

    def test_rejects_invalid_units_source_command_duplicate_key_and_budget(self):
        def document_with(key, value):
            document = json.loads(json.dumps(self.definition))
            document["baseline"]["mass-kg"][key] = value
            return json.dumps(document)

        serialized = json.dumps(self.definition)
        invalid = (
            (document_with("unit", "lb"), "invalid_input"),
            (document_with("source", "model_generated"), "invalid_input"),
            (serialized[:-1] + ',"command":["untrusted"]}', "invalid_input"),
            (serialized[:-1] + ',"schema":"longitudinal-design-study-1"}', "duplicate_key"),
            (json.dumps(self.definition | {"limits": self.definition["limits"] | {"max_invocations": 7}}), "resource_budget"),
        )
        for document, code in invalid:
            with self.subTest(code=code):
                status, stdout, stderr = self.invoke(document)
                self.assertEqual((status, stdout), (2, ""))
                error = json.loads(stderr)["error"]
                self.assertEqual(error["code"], code)
                self.assertTrue(error["reason"])
