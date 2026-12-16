"""Offline study plan diff: serialization, metadata, physics, membership, analysis."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/design_study/fixtures/four_cases.json"


class StudyPlanDiffTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="plan-diff-")
        self.addCleanup(self.temp.cleanup)
        self.raw = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.before = Path(self.temp.name) / "before.json"
        self.after = Path(self.temp.name) / "after.json"
        self.write(self.before, self.raw)

    def write(self, path: Path, document: dict) -> None:
        path.write_text(json.dumps(document, ensure_ascii=True), encoding="utf-8")

    def run_diff(self, before: Path | None = None, after: Path | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable, "-B", "-m", "tools.qa.study_plan_diff",
                "--before", str(before or self.before),
                "--after", str(after or self.after),
            ],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False,
        )

    def load_ok(self, result: subprocess.CompletedProcess[str]) -> dict:
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        payload = json.loads(result.stdout)
        self.assertNotIn(str(ROOT), result.stdout)
        self.assertNotIn(self.temp.name, result.stdout)
        self.assertEqual(payload["schema"], "rd72-study-plan-diff-1")
        self.assertEqual(payload["scientific_validation"], "unvalidated")
        return payload

    def test_key_reorder_is_serialization_only(self) -> None:
        reordered = json.loads(json.dumps(self.raw, sort_keys=True))
        self.write(self.after, reordered)
        # Force different byte layout while preserving semantic content.
        self.before.write_text(json.dumps(self.raw, indent=4, ensure_ascii=True), encoding="utf-8")
        self.after.write_text(json.dumps(reordered, separators=(",", ":"), ensure_ascii=True), encoding="utf-8")
        payload = self.load_ok(self.run_diff())
        self.assertEqual(payload["before"]["study_identity"], payload["after"]["study_identity"])
        self.assertNotEqual(payload["before"]["file_sha256"], payload["after"]["file_sha256"])
        self.assertEqual(payload["verdict"], "serialization_only")
        self.assertFalse(any(payload["change_buckets"].values()))

    def test_label_and_reference_are_metadata(self) -> None:
        changed = copy.deepcopy(self.raw)
        changed["candidates"][0]["label"] = "Baseline renamed"
        changed["baseline"]["mass-kg"]["reference"] = "updated teaching note"
        self.write(self.after, changed)
        payload = self.load_ok(self.run_diff())
        self.assertEqual(payload["verdict"], "controlled_change")
        self.assertTrue(payload["change_buckets"]["metadata"])
        self.assertFalse(payload["change_buckets"]["physics"])
        self.assertTrue(any(item["field"] == "label" for item in payload["metadata_changes"]))
        self.assertTrue(any(item["field"] == "reference" for item in payload["metadata_changes"]))
        for row in payload["cases"]["common"]:
            self.assertFalse(row["physics_input_changed"])
            self.assertFalse(row["case_id_changed"])

    def test_numeric_option_change(self) -> None:
        changed = copy.deepcopy(self.raw)
        changed["baseline"]["mass-kg"]["value"] = 1700
        self.write(self.after, changed)
        payload = self.load_ok(self.run_diff())
        self.assertEqual(payload["verdict"], "controlled_change")
        self.assertTrue(payload["change_buckets"]["physics"])
        self.assertTrue(payload["option_contract_changes"])
        self.assertNotEqual(payload["before"]["study_identity"], payload["after"]["study_identity"])
        touched = [row for row in payload["cases"]["common"] if row["options_changed"]]
        self.assertTrue(touched)
        self.assertTrue(all(row["case_id_changed"] for row in touched))

    def test_candidate_add_remove_and_reorder(self) -> None:
        removed = copy.deepcopy(self.raw)
        removed["candidates"] = [self.raw["candidates"][0]]
        removed["comparison_groups"][0]["candidate_ids"] = ["base"]
        removed["comparison_groups"][0]["varied_parameters"] = []
        removed["limits"]["max_cases"] = 2
        removed["limits"]["max_invocations"] = 4
        self.write(self.after, removed)
        payload = self.load_ok(self.run_diff())
        self.assertTrue(payload["cases"]["removed"])
        self.assertEqual({(row["candidate_id"], row["scenario_id"]) for row in payload["cases"]["removed"]},
                         {("light", "flat"), ("light", "uphill")})
        self.assertTrue(payload["change_buckets"]["analysis"] or payload["change_buckets"]["physics"])

        reordered = copy.deepcopy(self.raw)
        reordered["candidates"] = list(reversed(self.raw["candidates"]))
        self.write(self.after, reordered)
        payload = self.load_ok(self.run_diff())
        self.assertEqual(payload["cases"]["added"], [])
        self.assertEqual(payload["cases"]["removed"], [])
        self.assertEqual(len(payload["cases"]["common"]), 4)
        self.assertTrue(any(item["field"] == "candidates_order" for item in payload["metadata_changes"]))
        self.assertFalse(payload["change_buckets"]["physics"])

        added = copy.deepcopy(self.raw)
        added["candidates"].append({
            "id": "heavy", "label": "Heavier",
            "overrides": {
                "mass-kg": {
                    "value": 1800, "unit": "kg", "source": "assumed",
                    "reference": "synthetic teaching fixture",
                    "range": [1000, 2000], "calibration_status": "uncalibrated",
                }
            },
        })
        added["comparison_groups"][0]["candidate_ids"] = ["base", "light", "heavy"]
        added["comparison_groups"][0]["varied_parameters"] = ["mass-kg"]
        added["limits"]["max_cases"] = 6
        added["limits"]["max_invocations"] = 12
        self.write(self.after, added)
        payload = self.load_ok(self.run_diff())
        self.assertEqual({row["candidate_id"] for row in payload["cases"]["added"]}, {"heavy"})

    def test_range_and_budget_changes(self) -> None:
        changed = copy.deepcopy(self.raw)
        changed["baseline"]["mass-kg"]["range"] = [1100, 1900]
        changed["limits"]["max_cases"] = 8
        self.write(self.after, changed)
        payload = self.load_ok(self.run_diff())
        self.assertEqual(payload["verdict"], "multi_input_change")
        self.assertTrue(payload["change_buckets"]["provenance"])
        self.assertTrue(payload["change_buckets"]["analysis"])
        self.assertTrue(any(item["field"] == "range" for item in payload["provenance_changes"]))
        self.assertTrue(any(item["field"] == "limits" for item in payload["analysis_changes"]))
        for row in payload["cases"]["common"]:
            self.assertFalse(row["physics_input_changed"])

    def test_different_model(self) -> None:
        changed = copy.deepcopy(self.raw)
        changed["model"] = "extended"
        self.write(self.after, changed)
        payload = self.load_ok(self.run_diff())
        self.assertNotEqual(payload["before"]["model"], payload["after"]["model"])
        self.assertTrue(payload["option_contract_changes"])
        self.assertTrue(any(item.get("kind") == "model_powertrain" for item in payload["option_contract_changes"]))
        self.assertTrue(any(row["contract_changed"] for row in payload["cases"]["common"]))

    def test_unknown_field_and_nan_are_incomparable(self) -> None:
        bad = copy.deepcopy(self.raw)
        bad["extra_top"] = True
        self.write(self.after, bad)
        result = self.run_diff()
        self.assertEqual(result.returncode, 2)
        payload = json.loads(result.stderr)
        self.assertEqual(payload["verdict"], "incomparable")
        self.assertEqual(payload["error"]["code"], "invalid_input")

        nan = copy.deepcopy(self.raw)
        self.write(self.after, nan)
        text = self.after.read_text(encoding="utf-8").replace(
            '"value": 1600', '"value": NaN', 1,
        )
        self.after.write_text(text, encoding="utf-8")
        result = self.run_diff()
        self.assertEqual(result.returncode, 2)
        payload = json.loads(result.stderr)
        self.assertEqual(payload["verdict"], "incomparable")
        self.assertIn(payload["error"]["code"], {"out_of_domain", "invalid_json", "invalid_input"})

    def test_identical_bytes(self) -> None:
        self.write(self.after, self.raw)
        # Ensure exact same bytes.
        self.after.write_bytes(self.before.read_bytes())
        payload = self.load_ok(self.run_diff())
        self.assertEqual(payload["verdict"], "identical")
        self.assertEqual(payload["before"]["file_sha256"], payload["after"]["file_sha256"])
        self.assertEqual(payload["before"]["case_count"], 4)

    def test_multiple_baseline_physics_are_independent(self) -> None:
        changed = copy.deepcopy(self.raw)
        changed["baseline"]["mass-kg"]["value"] = 1601
        changed["baseline"]["air-density-kg-m3"]["value"] = 1.2
        self.write(self.after, changed)
        payload = self.load_ok(self.run_diff())
        self.assertEqual(payload["independent_physics_change_count"], 2)
        self.assertEqual(payload["verdict"], "multi_input_change")
        by_name = {item["parameter"]: item for item in payload["independent_physics_changes"]}
        self.assertEqual(by_name["mass-kg"]["unit"], "kg")
        self.assertEqual(by_name["air-density-kg-m3"]["unit"], "kg/m^3")
        self.assertEqual(by_name["mass-kg"]["before"], 1600)
        self.assertEqual(by_name["mass-kg"]["after"], 1601)
        # Propagation to many cases still counts once per parameter.
        self.assertGreaterEqual(by_name["mass-kg"]["affected_case_count"], 1)
        sample = next(
            row for row in payload["option_contract_changes"]
            if "mass-kg" in row.get("options", {})
        )
        self.assertEqual(sample["options"]["mass-kg"]["unit"], "kg")
        self.assertEqual(sample["options"]["air-density-kg-m3"]["unit"], "kg/m^3")

    def test_pilot_mass_scopes_and_shadowed_speed(self) -> None:
        pilot = json.loads(Path("/data1/rd72/pilot_from_issue.json").read_text(encoding="utf-8"))
        self.write(self.before, pilot)
        changed = copy.deepcopy(pilot)
        changed["baseline"]["mass-kg"]["value"] = 1601
        for cand in changed["candidates"]:
            if cand["id"] == "lighter":
                cand["overrides"]["mass-kg"] = copy.deepcopy(pilot["baseline"]["mass-kg"])
                cand["overrides"]["mass-kg"]["value"] = 1552
        self.write(self.after, changed)
        payload = self.load_ok(self.run_diff())
        by = {(item["scope"], item["owner_id"], item["parameter"]): item for item in payload["independent_physics_changes"]}
        baseline_mass = by[("baseline", None, "mass-kg")]
        lighter_mass = by[("candidate", "lighter", "mass-kg")]
        self.assertEqual(baseline_mass["affected_case_count"], 8)
        self.assertEqual(lighter_mass["affected_case_count"], 4)
        self.assertTrue(all(c["candidate_id"] != "lighter" for c in baseline_mass["affected_cases"]))
        self.assertTrue(all(c["candidate_id"] == "lighter" for c in lighter_mass["affected_cases"]))

        shadowed = copy.deepcopy(pilot)
        shadowed["baseline"]["initial-speed"]["value"] = 11
        self.write(self.after, shadowed)
        payload = self.load_ok(self.run_diff())
        self.assertEqual(payload["independent_physics_change_count"], 0)
        self.assertTrue(payload["shadowed_definition_changes"])
        self.assertEqual(payload["shadowed_definition_changes"][0]["parameter"], "initial-speed")

        added = copy.deepcopy(pilot)
        for cand in added["candidates"]:
            if cand["id"] == "lighter":
                cand["overrides"]["drag-area-m2"] = copy.deepcopy(pilot["baseline"]["drag-area-m2"])
                cand["overrides"]["drag-area-m2"]["value"] = 0.61
        self.write(self.after, added)
        payload = self.load_ok(self.run_diff())
        drag = next(item for item in payload["independent_physics_changes"] if item["parameter"] == "drag-area-m2")
        self.assertEqual(drag["change_kind"], "added")
        self.assertEqual(drag["affected_case_count"], 4)
        self.assertIsNotNone(drag["unit"])

    def test_snapshot_ignores_post_read_replacement(self) -> None:
        from tools.qa import study_plan_input as spi

        self.write(self.after, self.raw)
        original = spi.read_bounded_bytes

        def replace_after_read(path: Path, *, limit: int = spi.INPUT_LIMIT) -> bytes:
            data = original(path, limit=limit)
            if path.resolve() == self.before.resolve():
                # Mutate source after the bounded snapshot was taken.
                path.write_text(json.dumps(copy.deepcopy(self.raw) | {"title": "replaced"}, ensure_ascii=True), encoding="utf-8")
            return data

        with mock.patch.object(spi, "read_bounded_bytes", side_effect=replace_after_read):
            from tools.qa.study_plan_diff import compare_paths
            payload = compare_paths(self.before, self.after)
        self.assertEqual(payload["verdict"], "identical")
        self.assertEqual(payload["before"]["study_identity"], payload["after"]["study_identity"])
        self.assertFalse(payload["change_buckets"]["physics"])

    def test_oversize_input_fails_without_fake_digest(self) -> None:
        huge = Path(self.temp.name) / "huge.json"
        huge.write_bytes(b"{" + (b"0" * 262144) + b"}")  # > 262144 bytes
        result = self.run_diff(before=huge, after=self.before)
        self.assertEqual(result.returncode, 2)
        payload = json.loads(result.stderr)
        self.assertEqual(payload["verdict"], "incomparable")
        self.assertEqual(payload["error"]["code"], "resource_budget")
        self.assertIsNone(payload["before"]["file_sha256"])


if __name__ == "__main__":
    unittest.main()
