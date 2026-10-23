import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools.design_study import StudyError, load_definition, make_plan
from tools.design_study import templates

ROOT = Path(__file__).resolve().parents[2]
NAMES = ("legacy-ice", "legacy-ev", "extended-ice", "extended-ev")
FIXTURE = ROOT / "tests/design_study/fixtures/four_cases.json"


class TemplateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="study-r2-")
        self.addCleanup(self.temp.cleanup)
        self.output = Path(self.temp.name) / "assumed study 中文.json"
        self.raw = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def invoke(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "tools.design_study", *arguments], cwd=ROOT,
            capture_output=True, text=True, encoding="utf-8", check=False,
        )

    def generate(self, name: str = "legacy-ice") -> None:
        result = self.invoke("template", "--name", name, "--output", str(self.output))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "created")

    def plan_raw(self) -> subprocess.CompletedProcess[str]:
        self.output.write_text(json.dumps(self.raw), encoding="utf-8")
        return self.invoke("plan", "--input", str(self.output))

    def test_all_templates_expand_controlled_candidates_and_scenarios(self) -> None:
        # Given four supported model/powertrain names, each output starts absent.
        for name in NAMES:
            with self.subTest(name=name):
                self.output = Path(self.temp.name) / (name + ".json")
                self.generate(name)
                # When using the same public admission and planning as user inputs.
                study = load_definition(self.output)
                plan = make_plan(study)
                # Then candidate changes and scenario changes stay independent.
                self.assertEqual(study.model, name.split("-")[0])
                self.assertEqual(study.powertrain, "combustion" if name.endswith("ice") else "electric")
                self.assertEqual(len(plan.cases), 9)
                self.assertEqual(plan.estimated_invocations, 18)
                cases = {(case.candidate_id, case.scenario_id): dict(case.options) for case in plan.cases}
                base = cases["base", "acceleration"]
                self.assertEqual((base["mass-kg"], base["drag-area-m2"]), (1600, 0.65))
                self.assertEqual(cases["light", "acceleration"], base | {"mass-kg": 1400})
                self.assertEqual(cases["low_drag", "acceleration"], base | {"drag-area-m2": 0.55})
                self.assertEqual(cases["base", "braking"], base | {"initial-speed": 20, "throttle": 0, "brake": 0.5})
                self.assertEqual(cases["base", "uphill"], base | {"road-grade": 0.05})
                records = (*study.baseline, *(p for v in (*study.candidates, *study.scenarios) for p in v.overrides))
                self.assertTrue(all(p.source == "assumed" and p.calibration_status == "unvalidated" for p in records))
                example = ROOT / "tools/design_study/examples" / (name + ".json")
                self.assertEqual(study.study_identity, load_definition(example).study_identity)

    def test_existing_output_rejects_without_changing_bytes(self) -> None:
        # Given an arbitrary existing binary file, not a valid study.
        sentinel = b"existing output\x00\xff\r\n"
        self.output.write_bytes(sentinel)
        before = hashlib.sha256(sentinel).hexdigest()
        # When creating a template at that path.
        result = self.invoke("template", "--name", "extended-ev", "--output", str(self.output))
        # Then rejection identifies the file and preserves every byte.
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout, "")
        error = json.loads(result.stderr)["error"]
        self.assertEqual((error["code"], error["path"]), ("output_io", str(self.output)))
        self.assertEqual(hashlib.sha256(self.output.read_bytes()).hexdigest(), before)

    def test_missing_output_parent_reports_file_failure(self) -> None:
        # Given a nonexistent parent directory.
        self.output = Path(self.temp.name) / "missing" / "new.json"
        # When creating a template there.
        result = self.invoke("template", "--name", "legacy-ice", "--output", str(self.output))
        # Then it fails as file output, never stdout or a created study.
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stderr)["error"]["path"], str(self.output))
        self.assertEqual(result.stdout, "")
        self.assertFalse(self.output.exists())

    def test_missing_input_reports_actual_input_path(self) -> None:
        # Given an absent input file.
        # When admission attempts to read it.
        result = self.invoke("validate", "--input", str(self.output))
        # Then the diagnostic points at that file.
        self.assertEqual(result.returncode, 2, result.stderr)
        error = json.loads(result.stderr)["error"]
        self.assertEqual((error["code"], error["path"]), ("input_io", str(self.output)))

    def test_unknown_template_rejects_before_output_creation(self) -> None:
        # Given a name outside the fixed collection (also covers path traversal).
        for name in ("../legacy-ice", "dynamic-ice", "prototype-ev", "legacy-hybrid"):
            with self.subTest(name=name):
                # When trying to select it.
                result = self.invoke("template", "--name", name, "--output", str(self.output))
                # Then no output or success-shaped stdout appears.
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(json.loads(result.stderr)["error"]["path"], "$arguments.--name")
                self.assertEqual(result.stdout, "")
                self.assertFalse(self.output.exists())

    def test_label_changes_preserve_plan_options_and_case_identity(self) -> None:
        # Given a template whose numerical case inputs are frozen.
        self.generate()
        before = make_plan(load_definition(self.output))
        raw = json.loads(self.output.read_text(encoding="utf-8"))
        raw["title"] = "Different title 中文"
        for item in (*raw["candidates"], *raw["scenarios"]):
            item["label"] = "Different label " + item["id"]
        self.output.write_text(json.dumps(raw), encoding="utf-8")
        # When replanning after label-only edits.
        after = make_plan(load_definition(self.output))
        # Then labels affect study identity, never numerical options or case IDs.
        self.assertNotEqual(before.study_identity, after.study_identity)
        self.assertEqual(before.cases, after.cases)

    def test_declared_double_variation_is_admitted(self) -> None:
        # Given a candidate whose mass and CdA both change, explicitly declared.
        drag = copy.deepcopy(self.raw["baseline"]["drag-area-m2"])
        drag["value"] = 0.55
        self.raw["candidates"][1]["overrides"]["drag-area-m2"] = drag
        self.raw["comparison_groups"][0]["varied_parameters"].append("drag-area-m2")
        # When planning via R1.
        result = self.plan_raw()
        # Then both declared changes are preserved.
        self.assertEqual(result.returncode, 0, result.stderr)
        options = json.loads(result.stdout)["cases"][2]["options"]
        self.assertEqual((options["mass-kg"], options["drag-area-m2"]), (1400, 0.55))

    def test_undeclared_second_variation_rejects(self) -> None:
        # Given mass is declared but a second CdA change is not.
        drag = copy.deepcopy(self.raw["baseline"]["drag-area-m2"])
        drag["value"] = 0.55
        self.raw["candidates"][1]["overrides"]["drag-area-m2"] = drag
        # When planning via R1.
        result = self.plan_raw()
        # Then it cannot be mistaken for a single-factor comparison.
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(json.loads(result.stderr)["error"]["path"], "$.comparison_groups[0].varied_parameters")

    def test_duplicate_candidate_scenario_override_rejects(self) -> None:
        # Given both layers override mass, even with identical values.
        self.raw["scenarios"][0]["overrides"] = copy.deepcopy(self.raw["candidates"][1]["overrides"])
        # When planning via R1.
        result = self.plan_raw()
        # Then neither layer silently wins.
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(json.loads(result.stderr)["error"]["path"], "$.cases.light.flat.overrides.mass-kg")

    def test_duplicate_json_override_key_rejects(self) -> None:
        # Given two keys for the same candidate override in the JSON bytes.
        record = self.raw["candidates"][1]["overrides"]
        encoded = json.dumps(record)
        duplicate = encoded[:-1] + "," + encoded[1:]
        self.output.write_text(json.dumps(self.raw).replace(encoded, duplicate), encoding="utf-8")
        # When reading through the actual CLI.
        result = self.invoke("validate", "--input", str(self.output))
        # Then the duplicate is diagnosed at its actual location.
        self.assertEqual(result.returncode, 2, result.stderr)
        error = json.loads(result.stderr)["error"]
        self.assertEqual((error["code"], error["path"]), ("duplicate_key", "$.candidates[1].overrides.mass-kg"))

    def test_incompatible_powertrain_rejects(self) -> None:
        # Given an unsupported powertrain rather than implicit fallback to ICE/EV.
        self.raw["powertrain"] = "hybrid"
        # When planning via R1.
        result = self.plan_raw()
        # Then no plan is produced.
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertEqual(json.loads(result.stderr)["error"]["path"], "$.powertrain")

    def test_template_source_identity_mismatch_rejects_before_creation(self) -> None:
        # Given real example files with a mismatched registered identity.
        examples = Path(self.temp.name) / "examples"
        examples.mkdir()
        source = examples / "legacy-ice.json"
        for field, value in (("model", "extended"), ("powertrain", "electric")):
            with self.subTest(field=field):
                self.output = Path(self.temp.name) / (field + ".json")
                raw = copy.deepcopy(self.raw)
                raw[field] = value
                source.write_text(json.dumps(raw), encoding="utf-8")
                # When only the module resource location is redirected to these real files.
                with patch.object(templates, "__file__", str(Path(self.temp.name) / "templates.py")):
                    with self.assertRaises(StudyError) as caught:
                        templates.write_template("legacy-ice", self.output)
                # Then validation fails before an output file can be created.
                self.assertEqual(caught.exception.path, "$." + field)
                self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
