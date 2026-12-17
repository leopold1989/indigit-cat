"""Offline study plan diff: serialization, metadata, physics, membership, analysis."""

from __future__ import annotations

import copy
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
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

    def test_cli_private_enum_values_and_field_names_are_not_echoed(self) -> None:
        for marker in (r"C:\PRIVATE_PLAN_MARKER\unrelated.json", "/private/PRIVATE_PLAN_MARKER/unrelated.json"):
            for field in ("model", "powertrain", "source", "unknown"):
                with self.subTest(marker=marker, field=field):
                    changed = copy.deepcopy(self.raw)
                    if field == "source":
                        changed["baseline"]["mass-kg"][field] = marker
                    elif field == "unknown":
                        changed[marker] = 1
                    else:
                        changed[field] = marker
                    self.write(self.after, changed)
                    result = self.run_diff()
                    self.assertEqual((result.returncode, result.stdout), (2, ""))
                    payload = json.loads(result.stderr)
                    self.assertNotIn("PRIVATE_PLAN_MARKER", result.stdout + result.stderr)
                    self.assertEqual(payload["error"]["code"], "invalid_input")
                    self.assertIn("unknown field" if field == "unknown" else "unsupported value", payload["error"]["reason"])
                    if field in ("model", "powertrain"):
                        self.assertEqual(payload["error"]["path"], "$." + field)

    def test_cli_keeps_unit_and_missing_parameter_diagnostics(self) -> None:
        changed = copy.deepcopy(self.raw)
        changed["baseline"]["air-density-kg-m3"]["unit"] = "bad"
        self.write(self.after, changed)
        payload = json.loads(self.run_diff().stderr)
        self.assertEqual(payload["error"]["reason"], "exact SI unit required: kg/m^3")
        self.assertEqual(payload["error"]["path"], "$.baseline.air-density-kg-m3.unit")
        del changed["baseline"]["mass-kg"]
        self.write(self.after, changed)
        payload = json.loads(self.run_diff().stderr)
        self.assertEqual(payload["error"]["code"], "missing_input")
        self.assertIn("mass-kg", payload["error"]["path"])

    def test_cli_unrecognized_arguments_do_not_echo_private_values(self) -> None:
        self.write(self.after, self.raw)
        for marker in (r"C:\PRIVATE_ARGUMENT_MARKER\file", "/private/PRIVATE_ARGUMENT_MARKER/file"):
            proc = subprocess.run(
                [sys.executable, "-B", "-m", "tools.qa.study_plan_diff", "--before", str(self.before),
                 "--after", str(self.after), "--unexpected", marker],
                cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False,
            )
            self.assertEqual(proc.returncode, 2)
            self.assertNotIn("PRIVATE_ARGUMENT_MARKER", proc.stdout + proc.stderr)

    def test_cli_extra_argument_cannot_masquerade_as_parser_error(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "tools.qa.study_plan_diff", "--before", str(self.before),
             "--after", str(self.before), "PRIVATE_CLI_TEST_expected one argument"],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False,
        )
        self.assertEqual((proc.returncode, proc.stdout), (2, ""))
        self.assertNotIn("PRIVATE_CLI_TEST", proc.stdout + proc.stderr)
        error = json.loads(proc.stderr)["error"]
        self.assertEqual((error["code"], error["path"]), ("invalid_input", "$arguments"))
        for option in ("--before", "--after"):
            self.assertIn(option, error["reason"])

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
        self.assertTrue(payload["change_buckets"]["physics"])
        self.assertFalse(payload["change_buckets"]["provenance"])
        self.assertFalse(payload["change_buckets"]["metadata"])
        self.assertFalse(payload["change_buckets"]["analysis"])
        by_name = {item["parameter"]: item for item in payload["independent_physics_changes"]}
        self.assertEqual(by_name["mass-kg"]["unit"], "kg")
        self.assertEqual(by_name["air-density-kg-m3"]["unit"], "kg/m^3")
        self.assertEqual(by_name["mass-kg"]["before"], 1600)
        self.assertEqual(by_name["mass-kg"]["after"], 1601)
        # light overrides mass, so one baseline edit reaches only the base cases — counted once.
        self.assertEqual(by_name["mass-kg"]["affected_case_count"], 2)
        self.assertEqual({row["candidate_id"] for row in by_name["mass-kg"]["affected_cases"]}, {"base"})
        self.assertEqual(by_name["air-density-kg-m3"]["affected_case_count"], 4)
        sample = next(
            row for row in payload["option_contract_changes"]
            if "mass-kg" in row.get("options", {})
        )
        self.assertEqual(sample["options"]["mass-kg"]["unit"], "kg")
        self.assertEqual(sample["options"]["air-density-kg-m3"]["unit"], "kg/m^3")

    def vehicle_grid(self) -> dict:
        """3 candidates × 4 scenarios. lighter owns mass; every scenario owns speed."""
        doc = copy.deepcopy(self.raw)
        doc["baseline"]["initial-speed"]["value"] = 10
        mass = doc["baseline"]["mass-kg"]
        drag = doc["baseline"]["drag-area-m2"]
        speed = doc["baseline"]["initial-speed"]
        roll = doc["baseline"]["rolling-coefficient"]
        doc["candidates"] = [
            {"id": "baseline", "label": "baseline", "overrides": {}},
            {"id": "lighter", "label": "lighter", "overrides": {
                "mass-kg": copy.deepcopy(mass) | {"value": 1550},
            }},
            {"id": "lower_drag", "label": "lower_drag", "overrides": {
                "drag-area-m2": copy.deepcopy(drag) | {"value": 0.62},
            }},
        ]
        speeds = (16.666666666666668, 16.666666666666668, 27.77777777777778, 27.77777777777778)
        rolls = (0.01, 0.012, 0.01, 0.012)
        names = ("v60_rr10", "v60_rr12", "v100_rr10", "v100_rr12")
        doc["scenarios"] = [
            {
                "id": sid, "label": sid,
                "overrides": {
                    "initial-speed": copy.deepcopy(speed) | {"value": spd},
                    "rolling-coefficient": copy.deepcopy(roll) | {"value": rr},
                },
            }
            for sid, spd, rr in zip(names, speeds, rolls, strict=True)
        ]
        doc["comparison_groups"] = [{
            "id": "vehicle",
            "candidate_ids": ["baseline", "lighter", "lower_drag"],
            "scenario_ids": list(names),
            "varied_parameters": ["mass-kg", "drag-area-m2"],
        }]
        doc["targets"] = []
        doc["limits"]["max_cases"] = 12
        doc["limits"]["max_invocations"] = 24
        return doc

    def _indexed(self, payload: dict) -> dict:
        return {
            (item["scope"], item["owner_id"], item["parameter"]): item
            for item in payload["independent_physics_changes"]
        }

    def test_effective_scopes_speed_mask_and_override_edits(self) -> None:
        grid = self.vehicle_grid()
        self.write(self.before, grid)

        both = copy.deepcopy(grid)
        both["baseline"]["mass-kg"]["value"] = 1601
        for cand in both["candidates"]:
            if cand["id"] == "lighter":
                cand["overrides"]["mass-kg"]["value"] = 1552
        self.write(self.after, both)
        payload = self.load_ok(self.run_diff())
        self.assertEqual(payload["verdict"], "multi_input_change")
        self.assertEqual(payload["independent_physics_change_count"], 2)
        indexed = self._indexed(payload)
        baseline_mass = indexed[("baseline", None, "mass-kg")]
        lighter_mass = indexed[("candidate", "lighter", "mass-kg")]
        self.assertEqual(baseline_mass["affected_case_count"], 8)
        self.assertEqual(lighter_mass["affected_case_count"], 4)
        self.assertEqual({row["candidate_id"] for row in baseline_mass["affected_cases"]}, {"baseline", "lower_drag"})
        self.assertEqual({row["candidate_id"] for row in lighter_mass["affected_cases"]}, {"lighter"})
        self.assertEqual(baseline_mass["unit"], "kg")
        self.assertEqual(lighter_mass["unit"], "kg")

        only = copy.deepcopy(grid)
        only["baseline"]["mass-kg"]["value"] = 1601
        self.write(self.after, only)
        payload = self.load_ok(self.run_diff())
        self.assertEqual(payload["verdict"], "controlled_change")
        self.assertEqual(payload["independent_physics_change_count"], 1)
        self.assertEqual(payload["independent_physics_changes"][0]["affected_case_count"], 8)

        shadowed = copy.deepcopy(grid)
        shadowed["baseline"]["initial-speed"]["value"] = 11
        self.write(self.after, shadowed)
        payload = self.load_ok(self.run_diff())
        self.assertEqual(payload["independent_physics_change_count"], 0)
        self.assertEqual(payload["verdict"], "controlled_change")
        self.assertFalse(payload["change_buckets"]["physics"])
        self.assertEqual(payload["option_contract_changes"], [])
        row = payload["shadowed_definition_changes"][0]
        self.assertEqual(row["parameter"], "initial-speed")
        self.assertEqual(row["reason"], "overridden")
        self.assertEqual(row["unit"], "m/s")
        self.assertEqual(row["before"], 10)
        self.assertEqual(row["after"], 11)
        self.assertEqual(row["affected_case_count"], 0)
        self.assertNotEqual(payload["before"]["study_identity"], payload["after"]["study_identity"])

        added = copy.deepcopy(grid)
        for cand in added["candidates"]:
            if cand["id"] == "lighter":
                cand["overrides"]["drag-area-m2"] = copy.deepcopy(grid["baseline"]["drag-area-m2"])
                cand["overrides"]["drag-area-m2"]["value"] = 0.61
        self.write(self.after, added)
        payload = self.load_ok(self.run_diff())
        drag = self._indexed(payload)[("candidate", "lighter", "drag-area-m2")]
        self.assertEqual(payload["independent_physics_change_count"], 1)
        self.assertEqual(payload["verdict"], "controlled_change")
        self.assertEqual(drag["change_kind"], "added")
        self.assertIsNone(drag["before"])
        self.assertEqual(drag["after"], 0.61)
        self.assertEqual(drag["unit"], "m^2")
        self.assertEqual(drag["affected_case_count"], 4)
        self.assertEqual({row["candidate_id"] for row in drag["affected_cases"]}, {"lighter"})

        removed = copy.deepcopy(grid)
        for cand in removed["candidates"]:
            if cand["id"] == "lighter":
                del cand["overrides"]["mass-kg"]
        self.write(self.after, removed)
        payload = self.load_ok(self.run_diff())
        gone = self._indexed(payload)[("candidate", "lighter", "mass-kg")]
        self.assertEqual(gone["change_kind"], "removed")
        self.assertEqual(gone["before"], 1550)
        self.assertIsNone(gone["after"])
        self.assertEqual(gone["affected_case_count"], 4)
        self.assertEqual({row["candidate_id"] for row in gone["affected_cases"]}, {"lighter"})
        self.assertEqual(payload["independent_physics_change_count"], 1)

        split = copy.deepcopy(grid)
        for scenario in split["scenarios"]:
            if scenario["id"] == "v60_rr10":
                scenario["overrides"]["rolling-coefficient"]["value"] = 0.011
            elif scenario["id"] == "v100_rr10":
                scenario["overrides"]["rolling-coefficient"]["value"] = 0.015
        self.write(self.after, split)
        payload = self.load_ok(self.run_diff())
        self.assertEqual(payload["independent_physics_change_count"], 2)
        self.assertEqual(payload["verdict"], "multi_input_change")
        indexed = self._indexed(payload)
        low = indexed[("scenario", "v60_rr10", "rolling-coefficient")]
        high = indexed[("scenario", "v100_rr10", "rolling-coefficient")]
        self.assertEqual(low["affected_case_count"], 3)
        self.assertEqual(high["affected_case_count"], 3)
        self.assertEqual({row["scenario_id"] for row in low["affected_cases"]}, {"v60_rr10"})
        self.assertEqual({row["scenario_id"] for row in high["affected_cases"]}, {"v100_rr10"})
        self.assertEqual(low["unit"], "1")
        self.assertEqual(high["unit"], "1")

    def test_scenario_override_masks_baseline_road_grade(self) -> None:
        changed = copy.deepcopy(self.raw)
        changed["baseline"]["road-grade"]["value"] = 0.1
        self.write(self.after, changed)
        payload = self.load_ok(self.run_diff())
        self.assertEqual(payload["verdict"], "controlled_change")
        self.assertEqual(payload["independent_physics_change_count"], 1)
        item = payload["independent_physics_changes"][0]
        self.assertEqual(item["parameter"], "road-grade")
        self.assertEqual(item["scope"], "baseline")
        self.assertEqual(item["unit"], "1")
        self.assertEqual(item["affected_case_count"], 2)
        self.assertTrue(all(row["scenario_id"] == "flat" for row in item["affected_cases"]))

    def test_missing_option_unit_is_null_not_one(self) -> None:
        from tools.design_study.schema import (
            ContentHash, Identifier, Limits, Model, ModelContract, Powertrain, StudyCase, StudyPlan,
        )
        from tools.qa.study_plan_fields import classify_cases

        contract = ModelContract("assumed-1d-v0.1", "longitudinal-demo-1")
        limits = Limits(4, 8, 10, 80, 1048576, 16777216)

        def plan(value: float, case_id: str) -> StudyPlan:
            case = StudyCase(
                ContentHash(case_id), Identifier("base"), Identifier("flat"),
                (("mass-kg", value),), contract, 2,
            )
            return StudyPlan(
                ContentHash("study"), Identifier("four_cases"), Model.LEGACY, Powertrain.COMBUSTION,
                (case,), 2, 2, limits,
            )

        payload = classify_cases(plan(1600.0, "left"), plan(1601.0, "right"))
        row = next(item for item in payload["option_contract_changes"] if "options" in item)
        self.assertIsNone(row["options"]["mass-kg"]["unit"])
        self.assertNotEqual(row["options"]["mass-kg"]["unit"], "1")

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
        self.assertNotIn(self.temp.name, result.stderr)
        self.assertNotIn(str(ROOT), result.stderr)

    def test_snapshot_opens_source_once_and_leaves_no_temp(self) -> None:
        from tools.qa.study_plan_diff import compare_paths

        self.write(self.after, self.raw)
        before_temps = set(Path(tempfile.gettempdir()).glob("plan-diff-*"))
        opened: list[str] = []
        real_open = Path.open

        def spy(path: Path, *args, **kwargs):
            opened.append(str(path))
            return real_open(path, *args, **kwargs)

        with mock.patch.object(Path, "open", spy):
            payload = compare_paths(self.before, self.after)
        self.assertEqual(payload["verdict"], "identical")
        self.assertEqual(sorted(opened), sorted((str(self.before), str(self.after))))
        self.assertEqual(before_temps, set(Path(tempfile.gettempdir()).glob("plan-diff-*")))
        source = (ROOT / "tools/qa/study_plan_input.py").read_text(encoding="utf-8")
        self.assertNotIn("except OSError: pass", source)
        self.assertNotIn("mkstemp", source)

    def test_errors_do_not_leak_host_paths(self) -> None:
        from tools.qa.study_plan_diff import main

        missing = Path(self.temp.name) / "missing.json"
        result = self.run_diff(before=missing, after=self.before)
        self.assertEqual(result.returncode, 2)
        blob = result.stdout + result.stderr
        self.assertNotIn(self.temp.name, blob)
        self.assertNotIn(str(ROOT), blob)
        self.assertEqual(json.loads(result.stderr)["error"]["reason"], "definition file not found: missing.json")

        secret = "/secret/rd72/pilot.json"
        self.write(self.after, self.raw)
        buf = io.StringIO()
        with mock.patch(
            "tools.qa.study_plan_input.read_bounded_bytes",
            side_effect=OSError(13, "Permission denied", secret),
        ), redirect_stderr(buf):
            code = main(["--before", str(self.before), "--after", str(self.after)])
        text = buf.getvalue()
        self.assertEqual(code, 2)
        self.assertNotIn(secret, text)
        self.assertNotIn("/secret", text)
        self.assertEqual(json.loads(text)["error"]["reason"], "input read failed")


if __name__ == "__main__":
    unittest.main()
