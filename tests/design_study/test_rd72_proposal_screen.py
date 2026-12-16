"""Analytical initial-road-load screen for one absolute mass or drag target.

Savings are recomputed here from the shortest recorded decimals:
mass uses delta_mass * g * Crr * v, drag uses rho * delta_cda * v^3 / 2.
That is an initial flat-road estimate, not a measurement, trip energy, efficiency,
or an authorization to run the solver. Standard gravity is 9.80665 m/s^2.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from tools.design_study.definition import load_definition
from tools.design_study.planning import make_plan
from tools.qa.rd72_interval_math import G, as_fraction, json_float
from tools.qa.rd72_proposal import propose
from tools.qa.rd72_proposal_input import EXPECTED_IDENTITY, EXPECTED_SHA256
from tools.qa.rd72_proposal_screen import _project

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools" / "qa" / "rd72" / "pilot.json"
SCREEN_KEYS = {
    "schema", "original_study_identity", "source_sha256", "proposal_study_identity",
    "parameter", "precision", "scope", "source", "scientific_validation", "results",
    "invocations_started", "further_runs_authorized", "pilot_write_approved", "scenarios",
}
SCENARIO_KEYS = {
    "scenario_id", "before_case_id", "after_case_id", "candidate_id", "other_candidate_id",
    "speed_m_s", "crr", "rho_kg_m3", "before_saving_W", "after_saving_W", "change_in_saving_W",
    "other_saving_W", "margin_after_W", "preferred_before", "preferred_after", "preference_changed",
}
PROPOSAL_KEYS = {
    "affected_case_count", "affected_cases", "case_count", "case_id_changes",
    "case_id_changes_without_option_change", "command_status", "definition", "definition_study_id",
    "estimated_invocations", "estimated_replays", "estimated_rows", "estimated_runs",
    "further_runs_authorized", "input", "invocations_started", "limits", "newly_started", "notes",
    "old_batch_remainder", "original", "parameter", "pilot_write_approved", "proposal_study_id",
    "results", "schema", "scientific_validation", "study_identity", "unchanged_case_count",
}
NUMBER_FIELDS = (
    "speed_m_s", "crr", "rho_kg_m3", "before_saving_W", "after_saving_W",
    "change_in_saving_W", "other_saving_W", "margin_after_W",
)


def recorded(value: object) -> Fraction:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AssertionError(value)
    return as_fraction(value)


def _reverse_keys(value):
    if isinstance(value, dict):
        return {key: _reverse_keys(value[key]) for key in reversed(tuple(value))}
    if isinstance(value, list):
        return [_reverse_keys(item) for item in value]
    return value


def _choose(mass: Fraction, drag: Fraction) -> str:
    if mass > drag:
        return "lighter"
    if mass < drag:
        return "lower_drag"
    return "tie"


class ProposalScreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pilot_bytes = PILOT.read_bytes()
        cls.pilot = json.loads(cls.pilot_bytes)

    def tearDown(self) -> None:
        self.assertEqual(PILOT.read_bytes(), self.pilot_bytes)

    def run_screen(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-B", "-m", "tools.qa.rd72_proposal_screen", *args],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        )

    def assert_error(self, args: list[str], reason: str, *, code: str = "invalid_input") -> dict:
        result = self.run_screen(args)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertTrue(result.stderr.isascii())
        payload = json.loads(result.stderr)
        self.assertEqual(payload["schema"], "rd72-proposal-screen-1")
        self.assertEqual(payload["command_status"], "failed")
        self.assertEqual(payload["error"]["code"], code)
        self.assertIn(reason, payload["error"]["reason"])
        self.assertEqual(payload["scientific_validation"], "unvalidated")
        self.assertFalse(payload["pilot_write_approved"])
        self.assertFalse(payload["further_runs_authorized"])
        self.assertEqual(payload["invocations_started"], 0)
        self.assertEqual(payload["results"], "unknown")
        self.assertNotIn(str(ROOT), result.stderr)
        self.assertNotIn("pilot.json", result.stderr)
        return payload

    def _block(self, owner: dict, name: str) -> dict:
        return owner[name]

    def _expect(self, parameter: dict) -> dict[str, dict]:
        """Recompute from recorded decimals. Do not subtract the binary64 reduction."""
        name = parameter["name"]
        baseline = recorded(parameter["baseline"])
        previous = recorded(parameter["previous_override"])
        target = recorded(parameter["absolute_target"])
        delta_before = baseline - previous
        delta_after = baseline - target
        if name == "drag-area-m2":
            self.assertNotEqual(delta_after, recorded(parameter["absolute_reduction"]))
        if name == "mass-kg":
            other_base = recorded(self._block(self.pilot["baseline"], "drag-area-m2")["value"])
            other_value = recorded(self.pilot["candidates"][2]["overrides"]["drag-area-m2"]["value"])
            delta_other = other_base - other_value
        else:
            other_base = recorded(self._block(self.pilot["baseline"], "mass-kg")["value"])
            other_value = recorded(self.pilot["candidates"][1]["overrides"]["mass-kg"]["value"])
            delta_other = other_base - other_value
        rho = recorded(self._block(self.pilot["baseline"], "air-density-kg-m3")["value"])
        expected = {}
        for scenario in self.pilot["scenarios"]:
            speed = recorded(scenario["overrides"]["initial-speed"]["value"])
            crr = recorded(scenario["overrides"]["rolling-coefficient"]["value"])
            if name == "mass-kg":
                before = crr * delta_before * G * speed
                after = crr * delta_after * G * speed
                other = Fraction(1, 2) * rho * delta_other * (speed ** 3)
                mass_before, drag_before = before, other
                mass_after, drag_after = after, other
            else:
                before = Fraction(1, 2) * rho * delta_before * (speed ** 3)
                after = Fraction(1, 2) * rho * delta_after * (speed ** 3)
                other = crr * delta_other * G * speed
                mass_before, drag_before = other, before
                mass_after, drag_after = other, after
            preferred_before = _choose(mass_before, drag_before)
            preferred_after = _choose(mass_after, drag_after)
            expected[scenario["id"]] = {
                "speed_m_s": json_float(speed),
                "crr": json_float(crr),
                "rho_kg_m3": json_float(rho),
                "before_saving_W": json_float(before),
                "after_saving_W": json_float(after),
                "change_in_saving_W": json_float(after - before),
                "other_saving_W": json_float(other),
                "margin_after_W": json_float(after - other),
                "preferred_before": preferred_before,
                "preferred_after": preferred_after,
                "preference_changed": preferred_before != preferred_after,
            }
        return expected

    def _success(self, args: list[str]) -> dict:
        result = self.run_screen(args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertTrue(result.stdout.isascii())
        self.assertTrue(result.stdout.endswith("\n"))
        self.assertLess(len(result.stdout.encode("utf-8")), 16384)
        self.assertEqual(
            result.stdout,
            json.dumps(json.loads(result.stdout), ensure_ascii=True, sort_keys=True, allow_nan=False, indent=2) + "\n",
        )
        payload = json.loads(result.stdout)
        self.assertEqual(set(payload), SCREEN_KEYS)
        self.assertEqual(payload["schema"], "rd72-proposal-screen-1")
        self.assertEqual(payload["original_study_identity"], EXPECTED_IDENTITY)
        self.assertEqual(payload["source_sha256"], EXPECTED_SHA256)
        self.assertNotEqual(payload["proposal_study_identity"], EXPECTED_IDENTITY)
        self.assertEqual(payload["precision"], "decimal-as-recorded")
        self.assertEqual(payload["scope"], "analytical_initial_road_load_only")
        self.assertEqual(payload["source"], "assumed")
        self.assertEqual(payload["scientific_validation"], "unvalidated")
        self.assertEqual(payload["results"], "unknown")
        self.assertEqual(payload["invocations_started"], 0)
        self.assertFalse(payload["further_runs_authorized"])
        self.assertFalse(payload["pilot_write_approved"])
        self.assertNotIn(str(ROOT), result.stdout)
        self.assertNotIn("pilot.json", result.stdout)
        self.assertNotIn("measured", result.stdout)
        self.assertNotIn("vehicle_cli", result.stdout)
        rows = payload["scenarios"]
        self.assertEqual([row["scenario_id"] for row in rows], sorted(row["scenario_id"] for row in rows))
        self.assertEqual([row["scenario_id"] for row in rows], ["v100_rr10", "v100_rr12", "v60_rr10", "v60_rr12"])
        return payload

    def _assert_rows(self, payload: dict, proposal: dict) -> None:
        expected = self._expect(payload["parameter"])
        self.assertEqual(payload["parameter"], proposal["parameter"])
        by_case = {row["scenario_id"]: row for row in proposal["affected_cases"]}
        speeds, crrs = [], []
        for row in payload["scenarios"]:
            self.assertEqual(set(row), SCENARIO_KEYS)
            self.assertEqual(row["candidate_id"], payload["parameter"]["candidate_id"])
            self.assertIn(row["preferred_before"], {"lighter", "lower_drag", "tie"})
            self.assertIn(row["preferred_after"], {"lighter", "lower_drag", "tie"})
            self.assertIs(row["preference_changed"], row["preferred_before"] != row["preferred_after"])
            for field in NUMBER_FIELDS:
                self.assertIsInstance(row[field], (int, float))
                self.assertNotIsInstance(row[field], bool)
                self.assertTrue(json.loads(json.dumps(row[field], allow_nan=False)) == row[field])
            want = expected[row["scenario_id"]]
            for field, value in want.items():
                self.assertEqual(row[field], value, field)
            self.assertEqual(row["before_case_id"], by_case[row["scenario_id"]]["before_case_id"])
            self.assertEqual(row["after_case_id"], by_case[row["scenario_id"]]["after_case_id"])
            self.assertNotEqual(row["before_case_id"], row["after_case_id"])
            speeds.append(row["speed_m_s"])
            crrs.append(row["crr"])
        # Initial-condition range from the frozen pilot: speed (0, 30] m/s, Crr [0, 0.02], rho [1, 1.3].
        speed_range = self.pilot["baseline"]["initial-speed"]["range"]
        crr_range = self.pilot["baseline"]["rolling-coefficient"]["range"]
        rho_range = self.pilot["baseline"]["air-density-kg-m3"]["range"]
        self.assertEqual(speed_range, [0, 30])
        self.assertEqual(crr_range, [0, 0.02])
        self.assertEqual(rho_range, [1, 1.3])
        self.assertTrue(all(speed_range[0] < speed <= speed_range[1] for speed in speeds))
        self.assertTrue(all(crr_range[0] <= crr <= crr_range[1] for crr in crrs))
        self.assertTrue(all(rho_range[0] <= row["rho_kg_m3"] <= rho_range[1] for row in payload["scenarios"]))
        self.assertEqual(self.pilot["baseline"]["road-grade"]["value"], 0)
        self.assertEqual(self.pilot["baseline"]["wind"]["value"], 0)
        self.assertEqual(self.pilot["baseline"]["throttle"]["value"], 0)
        self.assertEqual(self.pilot["baseline"]["brake"]["value"], 0)
        self.assertEqual(self.pilot["model"], "legacy")

    def _assert_case_ids(self, payload: dict, proposal: dict) -> None:
        before = {
            (case.candidate_id, case.scenario_id): case.case_id
            for case in make_plan(load_definition(PILOT)).cases
        }
        with tempfile.TemporaryDirectory(prefix="rd72-screen-plan-") as tmp:
            drafted = Path(tmp) / "definition.json"
            drafted.write_text(json.dumps(proposal["definition"]), encoding="utf-8")
            after = {
                (case.candidate_id, case.scenario_id): case.case_id
                for case in make_plan(load_definition(drafted)).cases
            }
        candidate = payload["parameter"]["candidate_id"]
        correspondence = {}
        for row in payload["scenarios"]:
            key = (candidate, row["scenario_id"])
            correspondence[row["scenario_id"]] = (row["before_case_id"], row["after_case_id"])
            self.assertEqual(row["before_case_id"], before[key])
            self.assertEqual(row["after_case_id"], after[key])
        self.assertEqual(len(correspondence), 4)
        self.assertEqual(len({pair[0] for pair in correspondence.values()}), 4)
        self.assertEqual(len({pair[1] for pair in correspondence.values()}), 4)

    def test_mass_and_drag_examples_recompute_and_match_case_ids(self) -> None:
        specs = (
            (["--input", "tools/qa/rd72/pilot.json", "--mass-kg", "1540"], {"mass_kg": "1540"}),
            (["--input", "tools/qa/rd72/pilot.json", "--drag-area-m2", "0.61"], {"drag_area_m2": "0.61"}),
        )
        for args, call in specs:
            with self.subTest(args=args):
                proposal = propose(PILOT, **call)
                payload = self._success(args)
                self._assert_rows(payload, proposal)
                self._assert_case_ids(payload, proposal)
                again = self.run_screen(args)
                self.assertEqual(again.stdout, self.run_screen(args).stdout)
        mass = self._success(["--input", "tools/qa/rd72/pilot.json", "--mass-kg", "1540"])
        v60 = next(row for row in mass["scenarios"] if row["scenario_id"] == "v60_rr10")
        self.assertEqual(v60["preferred_before"], "lower_drag")
        self.assertEqual(v60["preferred_after"], "lighter")
        self.assertTrue(v60["preference_changed"])
        self.assertEqual(v60["change_in_saving_W"], 16.344416666666667)
        self.assertGreater(v60["change_in_saving_W"], 0)
        drag = self._success(["--input", "tools/qa/rd72/pilot.json", "--drag-area-m2", "0.61"])
        self.assertNotEqual(drag["parameter"]["absolute_reduction"], 0.04)
        self.assertEqual(drag["parameter"]["absolute_reduction"], 0.65 - 0.61)
        v100 = next(row for row in drag["scenarios"] if row["scenario_id"] == "v100_rr12")
        wrong_delta = recorded(drag["parameter"]["absolute_reduction"])
        exact_delta = recorded(drag["parameter"]["baseline"]) - recorded(drag["parameter"]["absolute_target"])
        speed = recorded(v100["speed_m_s"])
        rho = recorded(v100["rho_kg_m3"])
        wrong = json_float(Fraction(1, 2) * rho * wrong_delta * (speed ** 3))
        exact = json_float(Fraction(1, 2) * rho * exact_delta * (speed ** 3))
        self.assertEqual(v100["after_saving_W"], exact)
        self.assertNotEqual(exact, wrong)
        self.assertNotEqual(v100["after_saving_W"], wrong)

    def test_weaker_legal_target_reduces_saving(self) -> None:
        payload = self._success(["--input", "tools/qa/rd72/pilot.json", "--mass-kg", "1580"])
        self.assertGreater(payload["parameter"]["absolute_target"], payload["parameter"]["previous_override"])
        self.assertLess(payload["parameter"]["absolute_target"], payload["parameter"]["baseline"])
        proposal = propose(PILOT, mass_kg="1580")
        self._assert_rows(payload, proposal)
        self.assertTrue(all(row["change_in_saving_W"] < 0 for row in payload["scenarios"]))
        flipped = next(row for row in payload["scenarios"] if row["scenario_id"] == "v60_rr12")
        self.assertEqual(flipped["preferred_before"], "lighter")
        self.assertEqual(flipped["preferred_after"], "lower_drag")
        self.assertTrue(flipped["preference_changed"])

    def test_critical_neighbors_use_exact_comparison(self) -> None:
        below = self._success(["--input", "tools/qa/rd72/pilot.json", "--mass-kg", "1547"])
        above = self._success(["--input", "tools/qa/rd72/pilot.json", "--mass-kg", "1548"])
        low = next(row for row in below["scenarios"] if row["scenario_id"] == "v60_rr10")
        high = next(row for row in above["scenarios"] if row["scenario_id"] == "v60_rr10")
        self.assertEqual((low["preferred_after"], low["preference_changed"]), ("lighter", True))
        self.assertEqual((high["preferred_after"], high["preference_changed"]), ("lower_drag", False))
        self.assertGreater(low["margin_after_W"], 0)
        self.assertLess(high["margin_after_W"], 0)
        self.assertNotEqual(low["preferred_after"], "tie")
        self.assertNotEqual(high["preferred_after"], "tie")

        near_low = self._success(["--input", "tools/qa/rd72/pilot.json", "--mass-kg", "1547.95"])
        near_high = self._success(["--input", "tools/qa/rd72/pilot.json", "--mass-kg", "1547.951984962585"])
        left = next(row for row in near_low["scenarios"] if row["scenario_id"] == "v60_rr10")
        right = next(row for row in near_high["scenarios"] if row["scenario_id"] == "v60_rr10")
        self.assertEqual(left["preferred_after"], "lighter")
        self.assertEqual(right["preferred_after"], "lower_drag")
        self.assertNotEqual(right["preferred_after"], "tie")
        self.assertEqual(round(right["after_saving_W"], 6), round(right["other_saving_W"], 6))
        self.assertLess(right["margin_after_W"], 0)

        drag_low = self._success(["--input", "tools/qa/rd72/pilot.json", "--drag-area-m2", "0.615"])
        drag_high = self._success(["--input", "tools/qa/rd72/pilot.json", "--drag-area-m2", "0.616"])
        drag_left = next(row for row in drag_low["scenarios"] if row["scenario_id"] == "v60_rr12")
        drag_right = next(row for row in drag_high["scenarios"] if row["scenario_id"] == "v60_rr12")
        self.assertEqual(drag_left["preferred_after"], "lower_drag")
        self.assertTrue(drag_left["preference_changed"])
        self.assertEqual(drag_right["preferred_after"], "lighter")
        self.assertFalse(drag_right["preference_changed"])

    def test_unchanged_and_rejected_targets(self) -> None:
        pilot = ["--input", "tools/qa/rd72/pilot.json"]
        self.assert_error([*pilot, "--mass-kg", "1550"], "no-op")
        self.assert_error([*pilot, "--mass-kg", "1550.0"], "no-op")
        self.assert_error([*pilot, "--drag-area-m2", "0.62"], "no-op")
        self.assert_error([*pilot, "--mass-kg", "1550.0000000000001"], "swallowed")
        self.assert_error([*pilot, "--mass-kg", "999"], "outside the original declared range", code="out_of_domain")
        self.assert_error([*pilot, "--mass-kg", "2001"], "outside the original declared range", code="out_of_domain")
        self.assert_error([*pilot, "--mass-kg", "1600"], "strictly less")
        self.assert_error([*pilot, "--drag-area-m2", "0.65"], "strictly less")
        self.assert_error([*pilot, "--mass-kg", "1540kg"], "unit")
        self.assert_error([*pilot, "--mass-kg", "1.54e3"], "plain absolute decimal")
        self.assert_error([*pilot, "--mass-kg=nan"], "non-finite", code="out_of_domain")
        self.assert_error([*pilot, "--mass-kg=-inf"], "non-finite", code="out_of_domain")
        hidden = self.run_screen([*pilot, "--mass-kg", "-inf"])
        self.assertEqual(hidden.returncode, 2)
        self.assertEqual(hidden.stdout, "")
        self.assertNotIn("-inf", hidden.stdout + hidden.stderr)
        self.assert_error([*pilot, "--mass-kg", "1540", "--drag-area-m2", "0.61"], "exactly one")
        self.assert_error(pilot, "exactly one")
        self.assert_error(["--mass-kg", "1540"], "exactly one")
        self.assert_error([*pilot, "--mass", "1540"], "exactly one")
        self.assert_error([*pilot, "--drag-area", "0.61"], "exactly one")
        self.assert_error([*pilot, "--in", "tools/qa/rd72/pilot.json", "--mass-kg", "1540"], "exactly one")
        self.assert_error(["--input", "file:///tmp/pilot.json", "--mass-kg", "1540"], "local file")

    def test_duplicate_flags_do_not_echo_paths(self) -> None:
        missing = Path("/tmp") / "PRIVATE_RD72_G70_PATH" / "no-such-pilot.json"
        sentinel = "PRIVATE_RD72_G70_VALUE"
        shapes = (
            ["--input", "tools/qa/rd72/pilot.json", "--input", "tools/qa/rd72/pilot.json", "--mass-kg", "1540"],
            ["--input", str(missing), "--input", str(missing), "--mass-kg", "1540"],
            ["--input", "tools/qa/rd72/pilot.json", "--mass-kg", "1540", "--mass-kg", "1530"],
            ["--input", str(missing), "--mass-kg", sentinel, "--mass-kg", "1540"],
            ["--input", str(missing), "--mass-kg", "1540", "--drag-area-m2", "0.61"],
        )
        seen = []
        for args in shapes:
            with self.subTest(args=args):
                result = self.run_screen(args)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                blob = result.stdout + result.stderr
                self.assertNotIn("PRIVATE_RD72_G70", blob)
                self.assertNotIn(sentinel, blob)
                self.assertNotIn(str(missing), blob)
                payload = json.loads(result.stderr)
                self.assertEqual(payload["error"]["path"], "$arguments")
                self.assertIn("exactly one", payload["error"]["reason"])
                seen.append(result.stderr)
        self.assertEqual(len(set(seen)), 1)

    def test_shuffled_proposal_keys_keep_identity(self) -> None:
        proposal = propose(PILOT, mass_kg="1540")
        shuffled = _reverse_keys(proposal)
        self.assertNotEqual(list(shuffled), list(proposal))
        self.assertEqual(shuffled["original"]["study_identity"], EXPECTED_IDENTITY)
        self.assertEqual(shuffled["study_identity"], proposal["study_identity"])
        left = _project(proposal)
        right = _project(shuffled)
        self.assertEqual(left, right)
        self.assertEqual(left["original_study_identity"], EXPECTED_IDENTITY)
        self.assertEqual(left["proposal_study_identity"], proposal["study_identity"])

    def test_reordered_pilot_file_keeps_identity_and_screen_rejects_bytes(self) -> None:
        with tempfile.TemporaryDirectory(prefix="rd72-screen-order-") as tmp:
            path = Path(tmp) / "PRIVATE_RD72_G70_ORDER.json"
            path.write_text(json.dumps(_reverse_keys(self.pilot)), encoding="utf-8")
            self.assertNotEqual(path.read_bytes(), self.pilot_bytes)
            self.assertEqual(load_definition(path).study_identity, EXPECTED_IDENTITY)
            result = self.run_screen(["--input", str(path), "--mass-kg", "1540"])
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertIn("frozen pilot", result.stderr)
            self.assertNotIn("PRIVATE_RD72_G70", result.stdout + result.stderr)
            self.assertNotIn(tmp, result.stdout + result.stderr)

    def test_float_reduction_is_not_the_drag_delta(self) -> None:
        proposal = propose(PILOT, drag_area_m2="0.61")
        original = _project(proposal)
        proposal["parameter"]["absolute_reduction"] = 12345.0
        proposal["parameter"]["relative_reduction"] = -1.0
        changed = _project(dict(proposal))
        self.assertEqual(original["scenarios"], changed["scenarios"])
        self.assertEqual(changed["parameter"]["absolute_reduction"], 12345.0)
        self.assertEqual(changed["original_study_identity"], EXPECTED_IDENTITY)

    def test_existing_proposal_command_gains_no_screen_fields(self) -> None:
        result = subprocess.run(
            [sys.executable, "-B", "-m", "tools.qa.rd72_proposal", "--input", "tools/qa/rd72/pilot.json", "--mass-kg", "1540"],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        payload = json.loads(result.stdout)
        self.assertEqual(set(payload), PROPOSAL_KEYS)
        self.assertEqual(payload["schema"], "rd72-design-proposal-1")
        self.assertNotIn("margin_after_W", result.stdout)
        self.assertNotIn("rd72-proposal-screen-1", result.stdout)
        self.assertNotIn("preference_changed", result.stdout)

    def test_stdout_encodings_match(self) -> None:
        args = ["--input", "tools/qa/rd72/pilot.json", "--drag-area-m2", "0.61"]
        encoded = {}
        for encoding in ("ascii", "utf-8"):
            env = os.environ.copy()
            env.pop("PYTHONUTF8", None)
            env["PYTHONIOENCODING"] = encoding
            result = subprocess.run(
                [sys.executable, "-B", "-m", "tools.qa.rd72_proposal_screen", *args],
                cwd=ROOT, capture_output=True, env=env, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, b"")
            self.assertTrue(result.stdout.isascii())
            encoded[encoding] = result.stdout
        self.assertEqual(encoded["ascii"], encoded["utf-8"])

    def test_source_calls_propose_once_and_does_not_plan(self) -> None:
        root = ROOT / "tools" / "qa"
        for name in ("rd72_proposal_screen.py", "rd72_proposal_screen_math.py"):
            text = (root / name).read_text(encoding="utf-8")
            self.assertNotIn("subprocess", text)
            self.assertNotIn("make_plan", text)
            self.assertNotIn("load_definition", text)
            self.assertNotIn("load_pilot", text)
            self.assertNotIn("vehicle_cli", text)
            self.assertNotIn("os.system", text)
        screen = (root / "rd72_proposal_screen.py").read_text(encoding="utf-8")
        self.assertEqual(screen.count("propose("), 1)
        math_text = (root / "rd72_proposal_screen_math.py").read_text(encoding="utf-8")
        self.assertIn("saving_mass", math_text)
        self.assertIn("saving_drag", math_text)
        self.assertIn("Fraction", math_text)
        self.assertNotIn("absolute_reduction", math_text)


if __name__ == "__main__":
    unittest.main()
