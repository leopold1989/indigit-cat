"""Offline RD72 design-proposal CLI: one absolute mass or drag target."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.design_study.errors import StudyError
from tools.qa.rd72_proposal import _assign
from tools.qa.rd72_proposal_input import EXPECTED_IDENTITY, EXPECTED_SHA256, require_label

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
CASES = (
    {
        "flag": "--mass-kg",
        "token": "1540",
        "alt_token": "1540.0",
        "name": "mass-kg",
        "candidate": "lighter",
        "other": "lower_drag",
        "other_name": "drag-area-m2",
        "other_value": 0.62,
        "target": 1540.0,
        "previous": 1550.0,
        "baseline": 1600.0,
        "unit": "kg",
        "suggestion": "planning_comparison_1216-mass-kg-1540",
    },
    {
        "flag": "--drag-area-m2",
        "token": "0.61",
        "alt_token": "0.610",
        "name": "drag-area-m2",
        "candidate": "lower_drag",
        "other": "lighter",
        "other_name": "mass-kg",
        "other_value": 1550.0,
        "target": 0.61,
        "previous": 0.62,
        "baseline": 0.65,
        "unit": "m^2",
        "suggestion": "planning_comparison_1216-drag-area-m2-0p61",
    },
)


def _values_differ(left, right, prefix: str = "$") -> list[str]:
    if isinstance(left, bool) or isinstance(right, bool):
        return [] if left is right else [prefix]
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return [] if left == right else [prefix]
    if isinstance(left, dict) and isinstance(right, dict):
        if set(left) != set(right):
            return [prefix]
        found: list[str] = []
        for key in left:
            found.extend(_values_differ(left[key], right[key], f"{prefix}.{key}"))
        return found
    if isinstance(left, list) and isinstance(right, list):
        if len(left) != len(right):
            return [prefix]
        found = []
        for index, (item, other) in enumerate(zip(left, right)):
            found.extend(_values_differ(item, other, f"{prefix}[{index}]"))
        return found
    return [] if left == right else [prefix]


class DesignProposalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pilot_bytes = PILOT.read_bytes()
        cls.rd72_names = sorted(path.name for path in (ROOT / "tools" / "qa" / "rd72").iterdir())

    def tearDown(self) -> None:
        self.assertEqual(PILOT.read_bytes(), self.pilot_bytes)

    @classmethod
    def tearDownClass(cls) -> None:
        names = sorted(path.name for path in (ROOT / "tools" / "qa" / "rd72").iterdir())
        if names != cls.rd72_names:
            raise AssertionError(f"rd72 directory changed: {names}")

    def run_proposal(self, args: list[str], *, env: dict | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-B", "-m", "tools.qa.rd72_proposal", *args],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=env, check=False,
        )

    def run_bytes(self, args: list[str], encoding: str | None) -> subprocess.CompletedProcess[bytes]:
        env = os.environ.copy()
        env.pop("PYTHONUTF8", None)
        if encoding is None:
            env.pop("PYTHONIOENCODING", None)
        else:
            env["PYTHONIOENCODING"] = encoding
        return subprocess.run(
            [sys.executable, "-B", "-m", "tools.qa.rd72_proposal", *args],
            cwd=ROOT, capture_output=True, env=env, check=False,
        )

    def design(self, command: str, path: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-B", "-m", "tools.design_study", command, "--input", str(path)],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False,
        )

    def diff(self, after: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-B", "-m", "tools.qa.study_plan_diff", "--before", str(PILOT), "--after", str(after)],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False,
        )

    def assert_error(self, args: list[str], reason: str, *, code: str = "invalid_input") -> dict:
        result = self.run_proposal(args)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertTrue(result.stderr.isascii())
        payload = json.loads(result.stderr)
        self.assertEqual(payload["schema"], "rd72-design-proposal-1")
        self.assertEqual(payload["command_status"], "failed")
        self.assertEqual(payload["error"]["code"], code)
        self.assertIn(reason, payload["error"]["reason"])
        self.assertEqual(payload["scientific_validation"], "unvalidated")
        self.assertFalse(payload["pilot_write_approved"])
        self.assertEqual(payload["invocations_started"], 0)
        self.assertEqual(payload["newly_started"], 0)
        self.assertEqual(payload["old_batch_remainder"], 0)
        self.assertFalse(payload["further_runs_authorized"])
        self.assertEqual(payload["results"], "unknown")
        self.assertNotIn(str(ROOT), result.stdout + result.stderr)
        return payload

    def test_mass_and_drag_drafts_validate_plan_preview_and_diff(self) -> None:
        original = json.loads(self.pilot_bytes)
        original_plan = json.loads(self.design("plan", PILOT).stdout)
        self.assertEqual(original_plan["estimated_rows"], sum(case["expected_rows"] for case in original_plan["cases"]))
        before_cases = {(case["candidate_id"], case["scenario_id"]): case for case in original_plan["cases"]}
        for spec in CASES:
            with self.subTest(flag=spec["flag"]):
                result = self.run_proposal(["--input", str(PILOT), spec["flag"], spec["token"]])
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stderr, "")
                self.assertTrue(result.stdout.isascii())
                self.assertNotIn(str(ROOT), result.stdout)
                payload = json.loads(result.stdout)
                self.assertEqual(payload["schema"], "rd72-design-proposal-1")
                self.assertEqual(payload["command_status"], "ok")
                self.assertEqual(payload["input"], "pilot.json")
                self.assertEqual(payload["original"]["study_id"], "planning_comparison_1216")
                self.assertEqual(payload["original"]["study_identity"], EXPECTED_IDENTITY)
                self.assertEqual(payload["original"]["source_sha256"], EXPECTED_SHA256)
                self.assertEqual(payload["proposal_study_id"], spec["suggestion"])
                self.assertEqual(payload["definition_study_id"], "planning_comparison_1216")
                self.assertNotEqual(payload["study_identity"], EXPECTED_IDENTITY)
                self.assertEqual(payload["definition"]["study_id"], "planning_comparison_1216")
                parameter = payload["parameter"]
                self.assertEqual(parameter["name"], spec["name"])
                self.assertEqual(parameter["candidate_id"], spec["candidate"])
                self.assertEqual(parameter["absolute_target"], spec["target"])
                self.assertEqual(parameter["previous_override"], spec["previous"])
                self.assertEqual(parameter["baseline"], spec["baseline"])
                self.assertEqual(parameter["absolute_reduction"], spec["baseline"] - spec["target"])
                self.assertEqual(
                    parameter["relative_reduction"],
                    (parameter["baseline"] - parameter["absolute_target"]) / parameter["baseline"],
                )
                self.assertEqual(parameter["relative_reduction_formula"], "(baseline - absolute_target) / baseline")
                self.assertEqual(parameter["unit"], spec["unit"])
                self.assertEqual(parameter["source"], "assumed")
                self.assertEqual(parameter["calibration_status"], "unvalidated")
                self.assertEqual(payload["affected_case_count"], 4)
                self.assertEqual(payload["unchanged_case_count"], 8)
                self.assertEqual(payload["case_count"], 12)
                self.assertEqual(payload["case_id_changes"], 4)
                self.assertEqual(payload["case_id_changes_without_option_change"], 0)
                self.assertEqual(payload["estimated_runs"], 12)
                self.assertEqual(payload["estimated_replays"], 12)
                self.assertEqual(payload["estimated_invocations"], 24)
                self.assertEqual(payload["limits"], {"max_cases": 12, "max_invocations": 24})
                self.assertEqual(payload["invocations_started"], 0)
                self.assertEqual(payload["newly_started"], 0)
                self.assertEqual(payload["old_batch_remainder"], 0)
                self.assertFalse(payload["further_runs_authorized"])
                self.assertEqual(payload["results"], "unknown")
                self.assertEqual(payload["scientific_validation"], "unvalidated")
                self.assertFalse(payload["pilot_write_approved"])
                notes = " ".join(payload["notes"])
                self.assertIn("old batch remainder is 0", notes)
                self.assertIn("further runs are unauthorized", notes)
                self.assertIn("results are unknown", notes)
                changed = _values_differ(original, payload["definition"])
                self.assertEqual(len(changed), 1, changed)
                self.assertTrue(changed[0].endswith(f".overrides.{spec['name']}.value"), changed)
                self.assertEqual(payload["definition"]["schema"], "longitudinal-design-study-1")
                edited = next(item for item in payload["definition"]["candidates"] if item["id"] == spec["candidate"])
                self.assertEqual(edited["overrides"][spec["name"]]["source"], "assumed")
                self.assertEqual(edited["overrides"][spec["name"]]["calibration_status"], "unvalidated")
                self.assertNotEqual(edited["overrides"][spec["name"]]["source"], "measured")

                alt = self.run_proposal(["--input", str(PILOT), spec["flag"], spec["alt_token"]])
                self.assertEqual(json.loads(alt.stdout)["study_identity"], payload["study_identity"])

                with tempfile.TemporaryDirectory(prefix="rd72-proposal-") as tmp:
                    drafted = Path(tmp) / "definition.json"
                    drafted.write_text(
                        json.dumps(payload["definition"], ensure_ascii=True, indent=2) + "\n",
                        encoding="utf-8",
                    )
                    validated = self.design("validate", drafted)
                    self.assertEqual(validated.returncode, 0, validated.stderr)
                    validity = json.loads(validated.stdout)
                    self.assertEqual(validity["status"], "valid")
                    self.assertEqual(validity["case_count"], 12)
                    self.assertEqual(validity["study_id"], "planning_comparison_1216")
                    self.assertEqual(validity["study_identity"], payload["study_identity"])

                    planned = self.design("plan", drafted)
                    self.assertEqual(planned.returncode, 0, planned.stderr)
                    plan = json.loads(planned.stdout)
                    self.assertEqual(plan["schema"], "longitudinal-design-plan-1")
                    self.assertEqual(plan["study_identity"], payload["study_identity"])
                    self.assertEqual(len(plan["cases"]), 12)
                    self.assertEqual(plan["estimated_invocations"], 24)
                    self.assertEqual(payload["estimated_rows"], plan["estimated_rows"])
                    self.assertEqual(payload["estimated_rows"], original_plan["estimated_rows"])
                    self.assertEqual(payload["estimated_rows"], sum(case["expected_rows"] for case in plan["cases"]))
                    options = {(case["candidate_id"], case["scenario_id"]): case["options"] for case in plan["cases"]}
                    self.assertEqual(options[(spec["candidate"], "v60_rr10")][spec["name"]], spec["target"])
                    self.assertEqual(options[("baseline", "v60_rr10")][spec["name"]], spec["baseline"])
                    self.assertEqual(options[(spec["other"], "v60_rr10")][spec["other_name"]], spec["other_value"])

                    previewed = self.design("preview", drafted)
                    self.assertEqual(previewed.returncode, 0, previewed.stderr)
                    preview = json.loads(previewed.stdout)
                    self.assertEqual(preview["scientific_validation"], "unvalidated")
                    self.assertEqual(preview["invocations_started"], 0)
                    self.assertEqual(preview["estimated_runs"], 12)
                    self.assertEqual(preview["estimated_replays"], 12)
                    grouped: dict[str, list] = {}
                    for row in preview["comparisons"]:
                        grouped.setdefault(row["candidate_id"], []).append(row)
                        self.assertTrue(row["single_variable"])
                    self.assertEqual(sorted(len(rows) for rows in grouped.values()), [4, 4])
                    for row in grouped[spec["candidate"]]:
                        self.assertEqual(set(row["changed_parameters"]), {spec["name"]})
                        self.assertEqual(row["changed_parameters"][spec["name"]]["candidate"], spec["target"])
                        self.assertEqual(row["changed_parameters"][spec["name"]]["baseline"], spec["baseline"])
                    for row in grouped[spec["other"]]:
                        self.assertEqual(set(row["changed_parameters"]), {spec["other_name"]})
                        self.assertEqual(row["changed_parameters"][spec["other_name"]]["candidate"], spec["other_value"])

                    compared = self.diff(drafted)
                    self.assertEqual(compared.returncode, 0, compared.stderr)
                    self.assertNotIn(tmp, compared.stdout + compared.stderr)
                    self.assertNotIn(str(ROOT), compared.stdout)
                    report = json.loads(compared.stdout)
                    self.assertEqual(report["verdict"], "controlled_change")
                    self.assertEqual(report["before"]["file_sha256"], EXPECTED_SHA256)
                    self.assertEqual(report["before"]["study_identity"], EXPECTED_IDENTITY)
                    self.assertEqual(report["after"]["study_identity"], payload["study_identity"])
                    self.assertEqual(report["before"]["case_count"], 12)
                    self.assertEqual(report["after"]["case_count"], 12)
                    self.assertEqual(report["cases"]["added"], [])
                    self.assertEqual(report["cases"]["removed"], [])
                    self.assertEqual(report["independent_physics_change_count"], 1)
                    edit = report["independent_physics_changes"][0]
                    self.assertEqual(edit["scope"], "candidate")
                    self.assertEqual(edit["owner_id"], spec["candidate"])
                    self.assertEqual(edit["parameter"], spec["name"])
                    self.assertEqual(edit["unit"], spec["unit"])
                    self.assertEqual(edit["before"], spec["previous"])
                    self.assertEqual(edit["after"], spec["target"])
                    self.assertEqual(edit["change_kind"], "value")
                    self.assertEqual(edit["affected_case_count"], 4)
                    self.assertEqual(report["provenance_changes"], [])
                    self.assertEqual(report["metadata_changes"], [])
                    self.assertEqual(report["analysis_changes"], [])
                    self.assertEqual(report["scientific_validation"], "unvalidated")
                    option_rows = [row for row in report["option_contract_changes"] if "options" in row]
                    self.assertEqual(len(option_rows), 4)
                    changed_rows = [row for row in report["cases"]["common"] if row["options_changed"]]
                    unchanged_rows = [row for row in report["cases"]["common"] if not row["options_changed"]]
                    self.assertEqual(len(changed_rows), 4)
                    self.assertEqual(len(unchanged_rows), 8)
                    for row in changed_rows:
                        self.assertEqual(row["candidate_id"], spec["candidate"])
                        self.assertTrue(row["case_id_changed"])
                        self.assertTrue(row["physics_input_changed"])
                        self.assertNotEqual(row["before_case_id"], row["after_case_id"])
                    for row in unchanged_rows:
                        self.assertFalse(row["case_id_changed"])
                        self.assertFalse(row["physics_input_changed"])
                        self.assertEqual(row["before_case_id"], row["after_case_id"])
                        self.assertNotEqual(row["candidate_id"], spec["candidate"])
                    for row in option_rows:
                        self.assertEqual(set(row["options"]), {spec["name"]})
                        self.assertEqual(row["options"][spec["name"]]["before"], spec["previous"])
                        self.assertEqual(row["options"][spec["name"]]["after"], spec["target"])
                        self.assertNotEqual(row["before_case_id"], row["after_case_id"])
                    impact = payload["affected_cases"]
                    self.assertEqual(len(impact), payload["affected_case_count"])
                    self.assertEqual(
                        [(row["candidate_id"], row["scenario_id"]) for row in impact],
                        [(row["candidate_id"], row["scenario_id"]) for row in option_rows],
                    )
                    plan_cases = {(case["candidate_id"], case["scenario_id"]): case for case in plan["cases"]}
                    changed_keys = {(row["candidate_id"], row["scenario_id"]) for row in changed_rows}
                    self.assertEqual(changed_keys, {(row["candidate_id"], row["scenario_id"]) for row in impact})
                    for row, diff_row in zip(impact, option_rows):
                        self.assertEqual(row["candidate_id"], spec["candidate"])
                        self.assertEqual(row["option"], spec["name"])
                        self.assertEqual([row["option"]], sorted(diff_row["options"]))
                        self.assertEqual(row["before"], diff_row["options"][spec["name"]]["before"])
                        self.assertEqual(row["after"], diff_row["options"][spec["name"]]["after"])
                        self.assertEqual(row["unit"], diff_row["options"][spec["name"]]["unit"])
                        self.assertEqual(row["unit"], spec["unit"])
                        self.assertEqual(row["before"], spec["previous"])
                        self.assertEqual(row["after"], spec["target"])
                        self.assertEqual(row["before_case_id"], diff_row["before_case_id"])
                        self.assertEqual(row["after_case_id"], diff_row["after_case_id"])
                        self.assertEqual(before_cases[(row["candidate_id"], row["scenario_id"])]["case_id"], row["before_case_id"])
                        self.assertEqual(before_cases[(row["candidate_id"], row["scenario_id"])]["options"][spec["name"]], row["before"])
                        self.assertEqual(plan_cases[(row["candidate_id"], row["scenario_id"])]["case_id"], row["after_case_id"])
                        self.assertEqual(plan_cases[(row["candidate_id"], row["scenario_id"])]["options"][spec["name"]], row["after"])
                        self.assertNotEqual(row["before_case_id"], row["after_case_id"])
                    notes_text = " ".join(payload["notes"]).lower()
                    self.assertNotIn("winner", notes_text)
                    self.assertNotIn("power", notes_text)
                    self.assertNotIn("measured", notes_text)

    def test_error_boundaries(self) -> None:
        pilot = ["--input", str(PILOT)]
        self.assert_error([*pilot, "--mass-kg", "1540", "--drag-area-m2", "0.61"], "exactly one")
        self.assert_error(pilot, "exactly one")
        self.assert_error([*pilot, "--mass-kg", "1550"], "no-op")
        self.assert_error([*pilot, "--mass-kg", "1550.0"], "no-op")
        self.assert_error([*pilot, "--drag-area-m2", "0.62"], "no-op")
        self.assert_error([*pilot, "--mass-kg", "1550.0000000000001"], "swallowed")
        self.assert_error([*pilot, "--mass-kg", "999"], "outside the original declared range", code="out_of_domain")
        self.assert_error([*pilot, "--mass-kg", "2001"], "outside the original declared range", code="out_of_domain")
        self.assert_error([*pilot, "--drag-area-m2", "1.5"], "outside the original declared range", code="out_of_domain")
        self.assert_error([*pilot, "--drag-area-m2", "-0.01"], "outside the original declared range", code="out_of_domain")
        self.assert_error([*pilot, "--mass-kg", "1600"], "strictly less")
        self.assert_error([*pilot, "--mass-kg", "1700"], "strictly less")
        self.assert_error([*pilot, "--drag-area-m2", "0.65"], "strictly less")
        self.assert_error([*pilot, "--drag-area-m2", "0.7"], "strictly less")
        for token in ("nan", "inf", "Infinity", "1e309"):
            with self.subTest(token=token):
                self.assert_error([*pilot, "--mass-kg", token], "non-finite", code="out_of_domain")
        self.assert_error(["--input", str(PILOT), "--mass-kg=-inf"], "non-finite", code="out_of_domain")
        dashed = self.run_proposal([*pilot, "--mass-kg", "-inf"])
        self.assertEqual(dashed.returncode, 2)
        self.assertNotIn("-inf", dashed.stdout + dashed.stderr)
        for token in ("1540kg", "1540 kg", "0.61m^2"):
            with self.subTest(token=token):
                self.assert_error([*pilot, "--mass-kg", token], "unit")
        self.assert_error([*pilot, "--mass-kg", "1.54e3"], "plain absolute decimal")

        with tempfile.TemporaryDirectory(prefix="rd72-proposal-sha-") as tmp:
            mutated = Path(tmp) / "pilot.json"
            mutated.write_bytes(self.pilot_bytes + b"\n")
            self.assert_error(["--input", str(mutated), "--mass-kg", "1540"], "frozen pilot")
            measured = json.loads(self.pilot_bytes)
            measured["candidates"][1]["overrides"]["mass-kg"]["source"] = "measured"
            measured_path = Path(tmp) / "measured.json"
            measured_path.write_text(json.dumps(measured), encoding="utf-8")
            self.assert_error(["--input", str(measured_path), "--mass-kg", "1540"], "frozen pilot")
            self.assertNotIn(tmp, self.run_proposal(
                ["--input", str(measured_path), "--mass-kg", "1540"]
            ).stderr)

        with self.assertRaises(StudyError) as caught:
            require_label("measured", "unvalidated", "$.candidates.lighter.overrides.mass-kg.source")
        self.assertIn("measured", caught.exception.reason)
        document = json.loads(self.pilot_bytes)
        document["candidates"][1]["overrides"]["mass-kg"]["source"] = "measured"
        with self.assertRaises(StudyError) as assigned:
            _assign(document, "lighter", "mass-kg", 1540.0, 1550.0)
        self.assertIn("measured", assigned.exception.reason)
        self.assertNotIn("measured", json.loads(self.pilot_bytes)["candidates"][1]["overrides"]["mass-kg"]["source"])

    def test_duplicate_flags_share_one_fixed_error_and_do_not_read(self) -> None:
        missing = Path("/tmp") / "PRIVATE_RD72_G54_PATH" / "no-such-pilot.json"
        sentinel = "PRIVATE_RD72_G54_VALUE"
        shapes = (
            ["--input", str(PILOT), "--input", str(PILOT), "--mass-kg", "1540"],
            ["--input", str(missing), "--input", str(missing), "--mass-kg", "1540"],
            ["--input", str(PILOT), "--input=" + str(missing), "--mass-kg", "1540"],
            ["--input=" + str(PILOT), "--input", str(PILOT), "--drag-area-m2", "0.61"],
            ["--input", str(PILOT), "--mass-kg", "1540", "--mass-kg", "1540"],
            ["--input", str(PILOT), "--mass-kg", "1540", "--mass-kg", "1530"],
            ["--input", str(PILOT), "--mass-kg=1540", "--mass-kg", "1540"],
            ["--input", str(PILOT), "--mass-kg", "1540", "--mass-kg=1530"],
            ["--input", str(missing), "--mass-kg", "1540", "--mass-kg=-inf"],
            ["--input", str(PILOT), "--drag-area-m2", "0.61", "--drag-area-m2", "0.61"],
            ["--input", str(PILOT), "--drag-area-m2", "0.61", "--drag-area-m2=0.60"],
            ["--input", str(PILOT), "--drag-area-m2=0.61", "--drag-area-m2", "0.61"],
            ["--input", str(missing), "--mass-kg", "1540", "--drag-area-m2", "0.61"],
            ["--input", str(missing)],
            ["--mass-kg", "1540", "--drag-area-m2", "0.61"],
            ["--input", str(missing), "--mass-kg", sentinel, "--mass-kg", "1540"],
            ["--input", str(PILOT), "--mass-kg", "1540", "--drag-area-m2", "0.61"],
            ["--input", str(PILOT)],
        )
        seen: list[str] = []
        for args in shapes:
            with self.subTest(args=args):
                result = self.run_proposal(args)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertTrue(result.stderr.isascii())
                blob = result.stdout + result.stderr
                self.assertNotIn(str(ROOT), blob)
                self.assertNotIn("PRIVATE_RD72_G54", blob)
                self.assertNotIn(sentinel, blob)
                self.assertNotIn("-inf", blob)
                self.assertNotIn("Infinity", blob)
                self.assertNotIn("NaN", blob)
                payload = json.loads(result.stderr)
                self.assertEqual(payload["error"]["code"], "invalid_input")
                self.assertEqual(payload["error"]["path"], "$arguments")
                self.assertIn("exactly one", payload["error"]["reason"])
                self.assertEqual(payload["command_status"], "failed")
                self.assertNotIn(str(missing), blob)
                seen.append(result.stderr)
        self.assertEqual(len(set(seen)), 1)

    def test_errors_hide_host_paths_and_encodings_roundtrip(self) -> None:
        marker = "PRIVATE_RD72_PROPOSAL_HOST"
        with tempfile.TemporaryDirectory(prefix="rd72-proposal-path-") as tmp:
            private = Path(tmp) / marker / "pilot.json"
            missing = self.run_bytes(["--input", str(private), "--mass-kg", "1540"], "ascii")
            blob = missing.stdout + missing.stderr
            self.assertEqual(missing.returncode, 2)
            self.assertNotIn(marker.encode(), blob)
            self.assertNotIn(tmp.encode(), blob)
            self.assertTrue(blob.isascii())
            self.assertEqual(json.loads(missing.stderr)["error"]["path"], "$input")
            hidden = self.run_proposal(["--input", str(PILOT), "--mass-kg", str(Path(tmp) / marker / "1540kg")])
            self.assertNotIn(marker, hidden.stdout + hidden.stderr)
            self.assertNotIn(tmp, hidden.stdout + hidden.stderr)

        args = ["--input", str(PILOT), "--mass-kg", "1540"]
        encoded = {}
        for encoding in ("ascii", "utf-8"):
            with self.subTest(encoding=encoding):
                result = self.run_bytes(args, encoding)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stderr, b"")
                self.assertTrue(result.stdout.isascii())
                encoded[encoding] = json.loads(result.stdout)
        self.assertEqual(encoded["ascii"]["study_identity"], encoded["utf-8"]["study_identity"])
        self.assertEqual(encoded["ascii"]["definition"], encoded["utf-8"]["definition"])

    def test_line_budget_and_no_solver_launch(self) -> None:
        root = ROOT / "tools" / "qa"
        for name in ("rd72_proposal.py", "rd72_proposal_input.py"):
            text = (root / name).read_text(encoding="utf-8")
            count = sum(1 for line in text.splitlines() if line.strip() and not line.strip().startswith("#"))
            self.assertLessEqual(count, 250, name)
            self.assertNotIn("subprocess", text)
            self.assertNotIn("Popen", text)
            self.assertNotIn("vehicle_cli", text)
            self.assertNotIn("os.system", text)


if __name__ == "__main__":
    unittest.main()
