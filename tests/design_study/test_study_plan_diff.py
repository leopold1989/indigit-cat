"""Offline study plan diff: serialization, metadata, physics, membership, analysis."""

from __future__ import annotations

import contextlib
import copy
import hashlib
import io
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
        self.assertEqual(payload["independent_change_count"], 1)
        self.assertEqual(payload["independent_changes"], [{"category": "metadata", "kind": "annotation"}])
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
        self.assertEqual(payload["independent_change_count"], 1)
        self.assertEqual(payload["independent_physics_change_count"], 1)
        mass = payload["independent_physics_changes"][0]
        self.assertEqual(mass["parameter"], "mass-kg")
        self.assertEqual(mass["unit"], "kg")
        self.assertEqual(mass["scope"], "baseline")
        self.assertIsNone(mass["owner_id"])
        self.assertEqual(mass["affected_case_count"], 2)
        self.assertEqual({row["candidate_id"] for row in mass["affected_cases"]}, {"base"})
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
        self.assertEqual(payload["verdict"], "controlled_change")
        self.assertEqual(payload["independent_change_count"], 1)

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
        self.assertEqual(payload["independent_change_count"], 2)
        self.assertEqual(
            {(item["category"], item["kind"]) for item in payload["independent_changes"]},
            {("provenance", "parameter"), ("analysis", "limits")},
        )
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
        self.assertEqual(payload["verdict"], "controlled_change")
        self.assertEqual(payload["independent_changes"], [{"category": "physics", "kind": "model_powertrain"}])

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
        self.assertEqual(payload["verdict"], "multi_input_change")
        self.assertEqual(sum(payload["change_buckets"].values()), 1)
        self.assertTrue(payload["change_buckets"]["physics"])
        self.assertEqual(payload["independent_change_count"], 2)
        self.assertEqual(payload["independent_physics_change_count"], 2)
        self.assertNotIn("native-option", json.dumps(payload))
        by_name = {item["parameter"]: item for item in payload["independent_physics_changes"]}
        self.assertEqual(by_name["mass-kg"]["unit"], "kg")
        self.assertEqual(by_name["air-density-kg-m3"]["unit"], "kg/m^3")
        self.assertEqual(by_name["mass-kg"]["before"], 1600)
        self.assertEqual(by_name["mass-kg"]["after"], 1601)
        self.assertEqual(by_name["air-density-kg-m3"]["before"], 1.225)
        self.assertEqual(by_name["air-density-kg-m3"]["after"], 1.2)
        self.assertEqual(by_name["mass-kg"]["scope"], "baseline")
        self.assertEqual(by_name["mass-kg"]["affected_case_count"], 2)
        self.assertEqual(
            [(row["candidate_id"], row["scenario_id"]) for row in by_name["mass-kg"]["affected_cases"]],
            [("base", "flat"), ("base", "uphill")],
        )
        self.assertEqual(by_name["air-density-kg-m3"]["affected_case_count"], 4)
        sample = next(row for row in payload["option_contract_changes"] if "mass-kg" in row.get("options", {}))
        self.assertEqual(sample["options"]["mass-kg"]["unit"], "kg")
        self.assertEqual(sample["options"]["mass-kg"]["before"], 1600)
        self.assertEqual(sample["options"]["mass-kg"]["after"], 1601)
        self.assertEqual(sample["options"]["air-density-kg-m3"]["unit"], "kg/m^3")
        self.assertEqual(sample["options"]["air-density-kg-m3"]["before"], 1.225)
        self.assertEqual(sample["options"]["air-density-kg-m3"]["after"], 1.2)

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
        self.assertNotIn("Traceback", result.stderr)
        self.assertNotIn(str(ROOT), result.stderr)
        self.assertNotIn(self.temp.name, result.stderr)
        self.assertNotIn("/data1", result.stderr)

    def _mass(self, value: float) -> dict:
        return {
            "value": value, "unit": "kg", "source": "assumed",
            "reference": "synthetic teaching fixture",
            "range": [1000, 2000], "calibration_status": "uncalibrated",
        }

    def _drag(self, value: float) -> dict:
        return {
            "value": value, "unit": "m^2", "source": "assumed",
            "reference": "synthetic teaching fixture",
            "range": [0, 1], "calibration_status": "uncalibrated",
        }

    def test_two_candidate_overrides_are_independent(self) -> None:
        before = copy.deepcopy(self.raw)
        before["candidates"][0]["overrides"]["drag-area-m2"] = self._drag(0.65)
        before["comparison_groups"][0]["varied_parameters"] = ["mass-kg", "drag-area-m2"]
        after = copy.deepcopy(before)
        after["candidates"][0]["overrides"]["drag-area-m2"]["value"] = 0.7
        after["candidates"][1]["overrides"]["mass-kg"]["value"] = 1500
        self.write(self.before, before)
        self.write(self.after, after)
        payload = self.load_ok(self.run_diff())
        self.assertEqual(payload["verdict"], "multi_input_change")
        self.assertEqual(sum(payload["change_buckets"].values()), 1)
        self.assertEqual(payload["independent_physics_change_count"], 2)
        by_owner = {(item["owner_id"], item["parameter"]): item for item in payload["independent_physics_changes"]}
        drag = by_owner[("base", "drag-area-m2")]
        mass = by_owner[("light", "mass-kg")]
        self.assertEqual(drag["unit"], "m^2")
        self.assertEqual(drag["scope"], "candidate")
        self.assertEqual(mass["unit"], "kg")
        self.assertEqual(
            {(row["candidate_id"], row["scenario_id"]) for row in drag["affected_cases"]},
            {("base", "flat"), ("base", "uphill")},
        )
        self.assertEqual(
            {(row["candidate_id"], row["scenario_id"]) for row in mass["affected_cases"]},
            {("light", "flat"), ("light", "uphill")},
        )

    def test_one_added_candidate_counts_once(self) -> None:
        room = copy.deepcopy(self.raw)
        room["limits"]["max_cases"] = 8
        room["limits"]["max_invocations"] = 16
        self.write(self.before, room)
        added = copy.deepcopy(room)
        added["candidates"].append({"id": "heavy", "label": "Heavier", "overrides": {"mass-kg": self._mass(1800)}})
        self.write(self.after, added)
        payload = self.load_ok(self.run_diff())
        self.assertEqual(payload["verdict"], "controlled_change")
        self.assertEqual(payload["independent_change_count"], 1)
        self.assertEqual(payload["independent_changes"], [{
            "action": "added", "category": "physics", "id": "heavy", "kind": "membership", "scope": "candidate",
        }])
        self.assertEqual(len(payload["cases"]["added"]), 2)

        second = copy.deepcopy(added)
        second["candidates"].append({"id": "heavier", "label": "Heavier still", "overrides": {"mass-kg": self._mass(1900)}})
        self.write(self.after, second)
        payload = self.load_ok(self.run_diff())
        self.assertEqual(payload["verdict"], "multi_input_change")
        self.assertEqual(payload["independent_change_count"], 2)
        self.assertEqual(
            [item["id"] for item in payload["independent_changes"]],
            ["heavier", "heavy"],
        )

    def test_source_only_and_budget_only_are_controlled(self) -> None:
        sourced = copy.deepcopy(self.raw)
        sourced["baseline"]["mass-kg"]["source"] = "estimated"
        self.write(self.after, sourced)
        payload = self.load_ok(self.run_diff())
        self.assertEqual(payload["verdict"], "controlled_change")
        self.assertEqual(payload["independent_change_count"], 1)
        self.assertEqual(payload["independent_changes"][0]["category"], "provenance")
        self.assertFalse(payload["change_buckets"]["physics"])

        budget = copy.deepcopy(self.raw)
        budget["limits"]["max_cases"] = 8
        self.write(self.after, budget)
        payload = self.load_ok(self.run_diff())
        self.assertEqual(payload["verdict"], "controlled_change")
        self.assertEqual(payload["independent_changes"], [{"category": "analysis", "kind": "limits"}])
        self.assertFalse(payload["change_buckets"]["physics"])
        for row in payload["cases"]["common"]:
            self.assertFalse(row["physics_input_changed"])

    def test_same_parameter_provenance_fields_count_once(self) -> None:
        changed = copy.deepcopy(self.raw)
        changed["baseline"]["mass-kg"]["source"] = "estimated"
        changed["baseline"]["mass-kg"]["range"] = [1100, 1900]
        self.write(self.after, changed)
        payload = self.load_ok(self.run_diff())
        self.assertEqual(payload["verdict"], "controlled_change")
        self.assertEqual(payload["independent_change_count"], 1)
        self.assertGreaterEqual(len(payload["provenance_changes"]), 2)
        self.assertFalse(payload["change_buckets"]["physics"])

    def test_two_provenance_parameters_are_multi(self) -> None:
        changed = copy.deepcopy(self.raw)
        changed["baseline"]["mass-kg"]["range"] = [1100, 1900]
        changed["baseline"]["drag-area-m2"]["range"] = [0.1, 0.9]
        self.write(self.after, changed)
        payload = self.load_ok(self.run_diff())
        self.assertEqual(payload["verdict"], "multi_input_change")
        self.assertEqual(sum(payload["change_buckets"].values()), 1)
        self.assertTrue(payload["change_buckets"]["provenance"])
        self.assertEqual(payload["independent_change_count"], 2)
        self.assertEqual(
            {item["parameter"] for item in payload["independent_changes"]},
            {"mass-kg", "drag-area-m2"},
        )

    def test_new_candidate_override_is_that_candidate(self) -> None:
        before = copy.deepcopy(self.raw)
        before["comparison_groups"][0]["varied_parameters"] = ["mass-kg", "drag-area-m2"]
        after = copy.deepcopy(before)
        after["candidates"][0]["overrides"]["drag-area-m2"] = self._drag(0.7)
        self.write(self.before, before)
        self.write(self.after, after)
        payload = self.load_ok(self.run_diff())
        self.assertEqual(payload["verdict"], "controlled_change")
        self.assertEqual(payload["independent_physics_change_count"], 1)
        item = payload["independent_physics_changes"][0]
        self.assertEqual(item["scope"], "candidate")
        self.assertEqual(item["owner_id"], "base")
        self.assertEqual(item["parameter"], "drag-area-m2")
        self.assertEqual(item["unit"], "m^2")
        self.assertEqual(item["before"], 0.65)
        self.assertEqual(item["after"], 0.7)
        self.assertEqual(
            {(row["candidate_id"], row["scenario_id"]) for row in item["affected_cases"]},
            {("base", "flat"), ("base", "uphill")},
        )

    def test_two_analysis_fields_are_multi(self) -> None:
        changed = copy.deepcopy(self.raw)
        changed["limits"]["max_cases"] = 8
        changed["targets"][0]["threshold"] = 0.02
        self.write(self.after, changed)
        payload = self.load_ok(self.run_diff())
        self.assertEqual(payload["verdict"], "multi_input_change")
        self.assertEqual(sum(payload["change_buckets"].values()), 1)
        self.assertTrue(payload["change_buckets"]["analysis"])
        self.assertEqual(
            {item["kind"] for item in payload["independent_changes"]},
            {"limits", "targets"},
        )

    def test_label_plus_source_is_multi(self) -> None:
        changed = copy.deepcopy(self.raw)
        changed["candidates"][0]["label"] = "Renamed baseline"
        changed["baseline"]["mass-kg"]["source"] = "estimated"
        self.write(self.after, changed)
        payload = self.load_ok(self.run_diff())
        self.assertEqual(payload["verdict"], "multi_input_change")
        self.assertEqual(
            {(item["category"], item["kind"]) for item in payload["independent_changes"]},
            {("metadata", "annotation"), ("provenance", "parameter")},
        )

    def test_model_and_mass_are_two_physics_inputs(self) -> None:
        changed = copy.deepcopy(self.raw)
        changed["model"] = "extended"
        changed["baseline"]["mass-kg"]["value"] = 1700
        self.write(self.after, changed)
        payload = self.load_ok(self.run_diff())
        self.assertEqual(payload["verdict"], "multi_input_change")
        self.assertEqual(sum(payload["change_buckets"].values()), 1)
        kinds = [item["kind"] for item in payload["independent_changes"]]
        self.assertEqual(kinds, ["parameter", "model_powertrain"])

    def test_read_hook_keeps_one_snapshot(self) -> None:
        from tools.qa.study_plan_diff import compare_paths

        stable = Path(self.temp.name) / "stable.json"
        victim = Path(self.temp.name) / "victim.json"
        original = self.before.read_bytes()
        stable.write_bytes(original)
        victim.write_bytes(original)
        changed = copy.deepcopy(self.raw)
        changed["baseline"]["mass-kg"]["value"] = 1700
        replacement = json.dumps(changed).encode("utf-8")
        self.assertNotEqual(original, replacement)
        real_open = Path.open
        reads = {"n": 0}

        def hooked(self_path, *args, **kwargs):
            stream = real_open(self_path, *args, **kwargs)
            mode = args[0] if args else kwargs.get("mode", "r")
            if self_path.resolve() == victim.resolve() and "r" in str(mode):
                reads["n"] += 1
                raw_read = stream.read

                def read_and_swap(n=-1):
                    data = raw_read(n)
                    victim.write_bytes(replacement)
                    return data

                stream.read = read_and_swap
            return stream

        names_before = sorted(path.name for path in Path(self.temp.name).iterdir())
        with mock.patch.object(Path, "open", hooked):
            payload = compare_paths(stable, victim)
        names_after = sorted(path.name for path in Path(self.temp.name).iterdir())
        self.assertEqual(names_before, names_after)
        self.assertEqual(reads["n"], 1)
        self.assertEqual(payload["verdict"], "identical")
        self.assertFalse(payload["change_buckets"]["physics"])
        self.assertEqual(payload["before"]["study_identity"], payload["after"]["study_identity"])
        self.assertEqual(payload["after"]["file_sha256"], hashlib.sha256(original).hexdigest())
        self.assertNotEqual(payload["after"]["file_sha256"], hashlib.sha256(replacement).hexdigest())

    def _run_main(self, before: Path, after: Path, hooks) -> tuple[int, str]:
        from tools.qa.study_plan_diff import main

        err = io.StringIO()
        with hooks:
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                code = main(["--before", str(before), "--after", str(after)])
        return code, err.getvalue()

    def test_torn_read_has_no_digest(self) -> None:
        victim = Path(self.temp.name) / "torn.json"
        victim.write_bytes(self.before.read_bytes())
        real_open = Path.open

        def hooked(self_path, *args, **kwargs):
            stream = real_open(self_path, *args, **kwargs)
            mode = args[0] if args else kwargs.get("mode", "r")
            if self_path.resolve() == victim.resolve() and "r" in str(mode):
                stream.read = lambda n=-1: b"{"
            return stream

        code, text = self._run_main(self.before, victim, mock.patch.object(Path, "open", hooked))
        self.assertEqual(code, 2)
        payload = json.loads(text)
        self.assertEqual(payload["verdict"], "incomparable")
        self.assertEqual(payload["error"]["code"], "input_io")
        self.assertIsNone(payload["after"]["file_sha256"])
        self.assertNotIn(hashlib.sha256(b"{").hexdigest(), text)
        self.assertNotIn("Traceback", text)
        self.assertNotIn(self.temp.name, text)
        self.assertNotIn("/data1", text)

    def test_oversize_content_is_not_read(self) -> None:
        huge = Path(self.temp.name) / "huge-262145.json"
        huge.write_bytes(b"x" * 262145)
        self.assertEqual(huge.stat().st_size, 262145)
        real_open = Path.open
        real_read_bytes = Path.read_bytes
        stats = {"opens": 0, "read_bytes": 0, "nbytes": 0}

        def open_hook(self_path, *args, **kwargs):
            if self_path.resolve() == huge.resolve():
                stats["opens"] += 1
            stream = real_open(self_path, *args, **kwargs)
            if self_path.resolve() == huge.resolve():
                raw_read = stream.read

                def wrapped(n=-1):
                    data = raw_read(n)
                    stats["nbytes"] += len(data)
                    return data

                stream.read = wrapped
            return stream

        def read_bytes_hook(self_path, *args, **kwargs):
            if self_path.resolve() == huge.resolve():
                stats["read_bytes"] += 1
            return real_read_bytes(self_path, *args, **kwargs)

        hooks = mock.patch.object(Path, "open", open_hook), mock.patch.object(Path, "read_bytes", read_bytes_hook)
        # Apply both patches.
        with hooks[0], hooks[1]:
            from tools.qa.study_plan_diff import main
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                code = main(["--before", str(huge), "--after", str(self.before)])
            text = err.getvalue()
        self.assertEqual(code, 2)
        self.assertEqual(stats, {"opens": 0, "read_bytes": 0, "nbytes": 0})
        payload = json.loads(text)
        self.assertEqual(payload["error"]["code"], "resource_budget")
        self.assertIsNone(payload["before"]["file_sha256"])
        self.assertIsNone(payload["after"]["file_sha256"])
        self.assertIsNone(__import__("re").search(r"[0-9a-f]{64}", text))
        self.assertNotIn("Traceback", text)
        self.assertNotIn(self.temp.name, text)
        self.assertNotIn("/data1", text)

    def test_max_size_input_is_hashed_once(self) -> None:
        exact = Path(self.temp.name) / "exact-262144.json"
        blob = b"x" * 262144
        exact.write_bytes(blob)
        real_open = Path.open
        stats = {"opens": 0}

        def open_hook(self_path, *args, **kwargs):
            if self_path.resolve() == exact.resolve() and "r" in str(args[0] if args else kwargs.get("mode", "r")):
                stats["opens"] += 1
            return real_open(self_path, *args, **kwargs)

        with mock.patch.object(Path, "open", open_hook):
            from tools.qa.study_plan_diff import main
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                code = main(["--before", str(exact), "--after", str(self.before)])
            text = err.getvalue()
        self.assertEqual(code, 2)
        self.assertEqual(stats["opens"], 1)
        payload = json.loads(text)
        self.assertNotEqual(payload["error"]["code"], "resource_budget")
        self.assertEqual(payload["error"]["code"], "invalid_json")
        self.assertEqual(payload["before"]["file_sha256"], hashlib.sha256(blob).hexdigest())
        self.assertNotIn(self.temp.name, text)
        self.assertNotIn("Traceback", text)


if __name__ == "__main__":
    unittest.main()
