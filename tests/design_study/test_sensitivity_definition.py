import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from tools.design_study.definition import load_definition
from tools.design_study.errors import StudyError
from tools.design_study.json_input import canonical, read_json
from tools.design_study.planning import make_plan

ROOT = Path(__file__).resolve().parents[2]


class SensitivityDefinitionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="sensitivity-definition-")
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "input.json"
        self.raw = json.loads((ROOT / "tests/design_study/fixtures/sensitivity.json").read_text(encoding="utf-8"))

    def load(self):
        self.path.write_text(json.dumps(self.raw), encoding="utf-8")
        return load_definition(self.path)

    def test_explicit_baseline_and_complete_family_mapping_frozen_in_identity(self) -> None:
        study = self.load()
        declaration = study.sensitivities[0]
        self.assertEqual((declaration.id, declaration.baseline_level, declaration.parameter), ("mass_speed", "baseline", "mass-kg"))
        self.assertEqual(dict(declaration.families[1].candidates), {"low": "b_low", "baseline": "b_base", "high": "b_high"})
        plan = make_plan(study)
        self.assertEqual((len(plan.cases), plan.estimated_invocations), (6, 12))
        original = study.study_identity
        self.raw["sensitivities"][0]["baseline_level"] = "low"
        self.assertNotEqual(self.load().study_identity, original)

    def test_legacy_canonical_content_and_identity_have_no_injected_default(self) -> None:
        for path in (ROOT / "tests/design_study/fixtures/four_cases.json", ROOT / "tools/design_study/examples/extended-ev.json"):
            study = load_definition(path)
            expected = canonical(read_json(path))
            self.assertEqual(study.canonical_json, expected)
            self.assertEqual(study.study_identity, hashlib.sha256(expected.encode()).hexdigest())
            self.assertNotIn("sensitivities", json.loads(study.canonical_json))
            self.assertEqual(study.sensitivities, ())
        legacy = load_definition(ROOT / "tests/design_study/fixtures/four_cases.json")
        self.assertEqual(legacy.study_identity, "b44e635919711f049b94d76b9fb1fb224a26a18781728dc46e2269ebeab0b0b2")
        self.assertEqual(tuple(case.case_id for case in make_plan(legacy).cases),
                         ("dc726b9094647c5569361fda7c43b7d27cacd6e3d16507bbcb40662d1af75701",
                          "5cf09928bc564035249bd272b557b6a7d348e43648ce14ec983420b18bfaa235",
                          "326151df73b8b0940438b090042cf861e27517f513958bcb0616824cecd65f86",
                          "f0ae11a989aa03399e227d86ae4ab471935629af9c19ef6ba0c4686d23869265"))

    def test_unknown_duplicate_missing_and_incomplete_mappings_reject(self) -> None:
        original = json.dumps(self.raw)
        changes = (("group_id", "missing"), ("parameter", "mystery"), ("metric", "fuel"),
                   ("baseline_level", "missing"), ("levels", ["low", "low", "baseline"]))
        for name, value in changes:
            with self.subTest(name=name):
                self.raw = json.loads(original)
                self.raw["sensitivities"][0][name] = value
                with self.assertRaises(StudyError) as raised:
                    self.load()
                self.assertIn("sensitivities", raised.exception.path)
        for mapping in ({"low": "a_low", "baseline": "a_base"},
                        {"low": "a_low", "baseline": "a_base", "high": "missing"},
                        {"low": "a_low", "baseline": "a_base", "high": "a_low"}):
            with self.subTest(mapping=mapping):
                self.raw = json.loads(original)
                self.raw["sensitivities"][0]["families"][0]["candidates"] = mapping
                with self.assertRaises(StudyError):
                    self.load()
        self.raw = json.loads(original)
        self.raw["sensitivities"].append(self.raw["sensitivities"][0])
        with self.assertRaises(StudyError):
            self.load()

    def test_one_factor_invariance_checked_after_scenario_expansion(self) -> None:
        self.raw["candidates"][2]["overrides"]["drag-area-m2"]["value"] = 0.6
        with self.assertRaises(StudyError) as raised:
            make_plan(self.load())
        self.assertIn("sensitivities", raised.exception.path)
        self.assertIn("one-factor", raised.exception.reason)

    def test_domain_and_budget_rejection_before_execution(self) -> None:
        self.raw["candidates"][0]["overrides"]["mass-kg"]["value"] = -1
        with self.assertRaises(StudyError):
            self.load()
        self.raw = json.loads((ROOT / "tests/design_study/fixtures/sensitivity.json").read_text())
        self.raw["limits"]["max_invocations"] = 11
        with self.assertRaises(StudyError) as raised:
            make_plan(self.load())
        self.assertEqual(raised.exception.path, "$.limits.max_invocations")

    def test_zero_actual_perturbation_is_preserved_not_silently_adjusted(self) -> None:
        self.raw["candidates"][0]["overrides"]["mass-kg"]["value"] = 1600
        plan = make_plan(self.load())
        self.assertEqual(dict(plan.cases[0].options)["mass-kg"], dict(plan.cases[1].options)["mass-kg"])


if __name__ == "__main__":
    unittest.main()
