"""RD72-C14: inverse powers, frozen identity, exact boundaries, real CLI rejection."""

import copy
import csv
from dataclasses import replace
from decimal import Decimal, localcontext
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools.design_study.definition import load_definition
from tools.design_study.errors import StudyError
from tools.design_study.planning import make_plan
from tools.qa import rd72_equivalence as cli
from tools.qa.rd72_equivalence_calculation import (
    _design_point, calculate, equivalent_reductions, target_relation,
)
from tools.qa.rd72_interval_math import G, as_fraction, crr_critical, saving_drag, saving_mass

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools/qa/rd72/pilot.json"
FIXTURES = ROOT / "tests/design_study/fixtures/rd72"


class ExactEquivalenceTests(unittest.TestCase):
    def test_non_pilot_inputs_and_proportions(self):
        v, c, rho, dm, da = map(Fraction, ("13", "0.015", "1.2", "37", "0.07"))
        mass, area = equivalent_reductions(v, c, rho, dm, da)
        self.assertEqual(saving_mass(c, v, mass), saving_drag(v, rho, da))
        self.assertEqual(saving_drag(v, rho, area), saving_mass(c, v, dm))
        doubled_v = equivalent_reductions(2 * v, c, rho, dm, da)
        doubled_c = equivalent_reductions(v, 2 * c, rho, dm, da)
        doubled_rho = equivalent_reductions(v, c, 2 * rho, dm, da)
        self.assertEqual(doubled_v, (4 * mass, area / 4))
        self.assertEqual(doubled_c, (mass / 2, 2 * area))
        self.assertEqual(doubled_rho, (2 * mass, area / 2))
        self.assertEqual(equivalent_reductions(v, c, rho, 2 * dm, 2 * da), (2 * mass, 2 * area))

    def test_exact_tie_and_neighbors_do_not_use_rounded_display(self):
        v, rho, dm, da = map(Fraction, ("10", "1.225", "50", "0.03"))
        critical = crr_critical(v, rho, dm, da)
        for crr, direction in ((critical, "tie"), (critical - Fraction("1e-25"), "additional_reduction"),
                               (critical + Fraction("1e-25"), "less_reduction")):
            mass, area = equivalent_reductions(v, crr, rho, dm, da)
            point = _design_point(mass, dm, Fraction(1600), (Fraction(1000), Fraction(2000)), "mass_kg")
            self.assertEqual(point["extra_direction"], direction)
            self.assertEqual(round(point["total_reduction_mass_kg"], 6), 50)
            self.assertEqual((mass > dm) - (mass < dm), -((area > da) - (area < da)))

    def test_closed_ranges_and_rounding_collapse(self):
        bounds = (Fraction(1000), Fraction(2000))
        for value, expected in ((Fraction(1000), "on_declared_boundary"),
                                (Fraction(2000), "on_declared_boundary"),
                                (Fraction(1500), "inside_declared_range"),
                                (Fraction(1000) - Fraction("1e-25"), "below_declared_range"),
                                (Fraction(2000) + Fraction("1e-25"), "above_declared_range")):
            self.assertEqual(target_relation(value, bounds), expected)
        self.assertEqual(float(Fraction(1000) - Fraction("1e-25")), 1000.0)
        point = _design_point(Fraction(1700), Fraction(50), Fraction(1600), bounds, "mass_kg")
        self.assertEqual(point["target_mass_kg"], -100)
        self.assertFalse(point["target_in_declared_range"])
        self.assertEqual(point["point_status"], "analytical_not_solved")

    def test_zero_negative_boolean_and_nonfinite_inputs(self):
        base = [10, 0.01, 1.225, 50, 0.03]
        for index in range(len(base)):
            for value in (0, -1, True, float("nan"), float("inf")):
                values = base.copy()
                values[index] = value
                with self.subTest(index=index, value=value), self.assertRaises((StudyError, ValueError)):
                    equivalent_reductions(*values)


class PilotEquivalenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.definition = load_definition(PILOT)
        cls.plan = make_plan(cls.definition)
        cls.result = cli.analyze(PILOT)

    def test_four_actual_scenarios_and_full_case_identity(self):
        result = self.result
        self.assertEqual(result["command_status"], "ok")
        self.assertEqual(result["scenario_count"], 4)
        self.assertEqual(result["planned_case_count"], 12)
        self.assertEqual(result["study_identity"], cli.EXPECTED_STUDY_IDENTITY)
        self.assertEqual(result["input_sha256"], hashlib.sha256(PILOT.read_bytes()).hexdigest())
        for row in result["scenarios"]:
            for candidate, case_id in row["case_ids"].items():
                case = next(case for case in self.plan.cases if case.case_id == case_id)
                self.assertEqual((case.candidate_id, case.scenario_id), (candidate, row["scenario_id"]))
            self.assertEqual(row["exact_power_residuals_W"], {"mass_to_cda": "0", "cda_to_mass": "0"})
        self.assertEqual(result["native_invocations"], 0)
        self.assertEqual(result["scientific_validation"], "unvalidated")

    def test_independent_high_precision_decimal_inverse_and_backsubstitution(self):
        # Independent arithmetic/arrangement, same physical equations; not scientific validation.
        for row in self.result["scenarios"]:
            with localcontext() as context:
                context.prec = 70
                v = Decimal(str(row["initial_speed_mps"]))
                c = Decimal(str(row["rolling_coefficient_1"]))
                rho, g, dm, da = map(Decimal, ("1.225", "9.80665", "50", "0.03"))
                mass = rho * da * v * v / (2 * g * c)
                area = 2 * g * c * dm / (rho * v * v)
                for point, expected, key in ((row["mass_to_match_original_cda"], mass, "mass_kg"),
                                              (row["cda_to_match_original_mass"], area, "cda_m2")):
                    self.assertAlmostEqual(point["total_reduction_" + key], float(expected), places=13)
                    exact = Fraction(point["exact_rationals"]["total_reduction_" + key])
                    speed, crr = as_fraction(row["initial_speed_mps"]), as_fraction(row["rolling_coefficient_1"])
                    if key == "mass_kg":
                        self.assertEqual(saving_mass(crr, speed, exact), saving_drag(speed, Fraction("1.225")))
                    else:
                        self.assertEqual(saving_drag(speed, Fraction("1.225"), exact), saving_mass(crr, speed))

    def test_existing_g1_g4_fixed_csv_engineering_consistency(self):
        # G1/G4 share equations/constants with this tool, so this is a consistency cross-check.
        with (FIXTURES / "savings.csv").open(newline="", encoding="utf-8") as stream:
            savings = {(r["candidate_id"], r["scenario_id"]): float(r["saving_W"]) for r in csv.DictReader(stream)}
        with (FIXTURES / "reference.csv").open(newline="", encoding="utf-8") as stream:
            reference = {(r["candidate_id"], r["scenario_id"]): r for r in csv.DictReader(stream)}
        with (FIXTURES / "boundaries.csv").open(newline="", encoding="utf-8") as stream:
            boundaries = {r["speed_label"]: r for r in csv.DictReader(stream)}
        for row in self.result["scenarios"]:
            scenario = row["scenario_id"]
            for candidate, key in (("lighter", "original_mass_saving_W"), ("lower_drag", "original_cda_saving_W")):
                self.assertAlmostEqual(row[key], savings[candidate, scenario], places=10)
                difference = (float(reference["baseline", scenario]["power_W"])
                              - float(reference[candidate, scenario]["power_W"]))
                self.assertAlmostEqual(row[key], difference, places=10)
            critical = float(boundaries[scenario.split("_")[0]]["crr_critical"])
            expected = 50 * critical / row["rolling_coefficient_1"]
            self.assertAlmostEqual(row["mass_to_match_original_cda"]["total_reduction_mass_kg"], expected, places=12)

    def test_signed_extra_target_and_separate_controls(self):
        for row in self.result["scenarios"]:
            mass = row["mass_to_match_original_cda"]
            cda = row["cda_to_match_original_mass"]
            for point, suffix, original, base in ((mass, "mass_kg", Fraction(50), Fraction(1600)),
                                                 (cda, "cda_m2", Fraction("0.03"), Fraction("0.65"))):
                exact = {k: Fraction(v) for k, v in point["exact_rationals"].items()}
                self.assertEqual(exact["signed_extra_reduction_" + suffix], exact["total_reduction_" + suffix] - original)
                self.assertEqual(exact["target_" + suffix], base - exact["total_reduction_" + suffix])
                self.assertTrue(point["target_in_declared_range"])
            self.assertEqual(mass["fixed_cda_m2"], 0.65)
            self.assertEqual(cda["fixed_mass_kg"], 1600)
            self.assertEqual(math.copysign(1, mass["signed_extra_reduction_mass_kg"]),
                             -math.copysign(1, cda["signed_extra_reduction_cda_m2"]))
        rr12 = next(r for r in self.result["scenarios"] if r["scenario_id"] == "v60_rr12")
        self.assertLess(rr12["mass_to_match_original_cda"]["signed_extra_reduction_mass_kg"], 0)

    def test_determinism_and_read_only_without_process(self):
        before = PILOT.read_bytes()
        with patch("subprocess.Popen", side_effect=AssertionError("no process allowed")):
            self.assertEqual(cli.analyze(PILOT), cli.analyze(PILOT))
        self.assertEqual(PILOT.read_bytes(), before)
        encoded = json.dumps(self.result, sort_keys=True, allow_nan=False)
        self.assertNotIn(str(ROOT), encoded)

    def test_full_plan_controls_are_checked(self):
        cases = list(self.plan.cases)
        lighter = next(i for i, c in enumerate(cases) if c.candidate_id == "lighter")
        options = dict(cases[lighter].options) | {"wind": 1.0}
        cases[lighter] = replace(cases[lighter], options=tuple(sorted(options.items())))
        with self.assertRaisesRegex(StudyError, "single-variable control"):
            calculate(self.definition, replace(self.plan, cases=tuple(cases)))
        with self.assertRaisesRegex(StudyError, "definition and plan"):
            calculate(self.definition, replace(self.plan, study_identity="0" * 64))


class InputAndRealCliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="rd72-c14-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.raw = json.loads(PILOT.read_text(encoding="utf-8"))

    def run_cli(self, *arguments):
        environment = os.environ.copy()
        for key in ("PYTHONIOENCODING", "PYTHONUTF8"):
            environment.pop(key, None)
        result = subprocess.run([sys.executable, "-B", "-m", "tools.qa.rd72_equivalence", *map(str, arguments)],
                                cwd=ROOT, capture_output=True, env=environment)
        self.assertEqual(result.stderr, b"")
        body = json.loads(result.stdout)
        self.assertNotIn("PRIVATE_MARKER", result.stdout.decode("ascii"))
        self.assertNotIn(str(self.root), result.stdout.decode("ascii"))
        return result.returncode, body

    def write(self, raw):
        path = self.root / "PRIVATE_MARKER.json"
        path.write_text(json.dumps(raw), encoding="utf-8")
        return path

    def test_default_windows_output_normal_and_missing_arguments(self):
        # No forced PYTHONIOENCODING; actual Windows pipe/default output must be parseable ASCII JSON.
        code, body = self.run_cli("--input", PILOT)
        self.assertEqual((code, body["command_status"]), (0, "ok"))
        for arguments in ((), ("--input",), ("--in", PILOT), ("--input", PILOT, "PRIVATE_MARKER")):
            with self.subTest(arguments=arguments):
                code, body = self.run_cli(*arguments)
                self.assertEqual(code, 2)
                self.assertEqual(body["error"]["path"], "$arguments")

    def test_exact_pilot_values_not_six_decimal_display_and_canonical_input(self):
        original = cli.analyze(PILOT)
        # Whitespace/key order change the byte digest, but not the validated content or case IDs.
        path = self.write(self.raw)
        code, reordered = self.run_cli("--input", path)
        self.assertEqual(code, 0)
        self.assertEqual(original["scenarios"], reordered["scenarios"])
        self.assertNotEqual(original["input_sha256"], reordered["input_sha256"])
        for row in original["scenarios"]:
            raw = next(s for s in self.raw["scenarios"] if s["id"] == row["scenario_id"])
            self.assertEqual(row["initial_speed_mps"], raw["overrides"]["initial-speed"]["value"])
        for scenario in self.raw["scenarios"]:
            speed = scenario["overrides"]["initial-speed"]
            speed["value"] = round(speed["value"], 6)
        code, rounded = self.run_cli("--input", self.write(self.raw))
        self.assertEqual(code, 2)
        self.assertEqual(rounded["error"]["code"], "identity_mismatch")

    def test_real_cli_synthetic_invalid_definitions_and_identity(self):
        mutations = [
            (lambda d: d.update(title="PRIVATE_MARKER"), "identity_mismatch"),
            (lambda d: d.update(model="PRIVATE_MARKER"), "invalid_input"),
            (lambda d: d.update(schema="future"), "unsupported_schema"),
            (lambda d: d.update(PRIVATE_MARKER=True), "invalid_input"),
            (lambda d: d["baseline"]["air-density-kg-m3"].update(unit="PRIVATE_MARKER"), "invalid_input"),
            (lambda d: d["baseline"]["mass-kg"].update(value=True), "invalid_input"),
            (lambda d: d["baseline"]["mass-kg"].update(value=float("nan")), "out_of_domain"),
            (lambda d: d["scenarios"][0]["overrides"]["initial-speed"].update(value=0), "identity_mismatch"),
            (lambda d: d["scenarios"][0]["overrides"]["rolling-coefficient"].update(value=0), "identity_mismatch"),
            (lambda d: d["baseline"]["wind"].update(value=1), "identity_mismatch"),
            (lambda d: d["baseline"]["throttle"].update(value=1), "identity_mismatch"),
            (lambda d: d["baseline"]["brake"].update(value=1), "identity_mismatch"),
            (lambda d: d["baseline"]["road-grade"].update(value=0.01), "identity_mismatch"),
            (lambda d: d["candidates"][1]["overrides"].update(wind=copy.deepcopy(d["baseline"]["wind"]) | {"value": 1}), "invalid_input"),
        ]
        for mutate, expected in mutations:
            raw = copy.deepcopy(self.raw)
            mutate(raw)
            with self.subTest(expected=expected):
                code, body = self.run_cli("--input", self.write(raw))
                self.assertEqual(code, 2)
                self.assertEqual(body["error"]["code"], expected)

    def test_malformed_duplicate_nonfinite_and_bounded_bytes(self):
        path = self.root / "PRIVATE_MARKER.json"
        for data, expected in ((b'{"x":"PRIVATE_MARKER",', "invalid_json"),
                               (b'{"PRIVATE_MARKER":1,"PRIVATE_MARKER":2}', "duplicate_key"),
                               (b'\xff', "invalid_json"), (b'[' * 17, "resource_budget"),
                               (b' ' * 262145, "resource_budget")):
            path.write_bytes(data)
            with self.subTest(expected=expected):
                code, body = self.run_cli("--input", path)
                self.assertEqual(code, 2)
                self.assertEqual(body["error"]["code"], expected)

    def test_local_regular_path_rejection_and_no_echo(self):
        for path in (self.root / "PRIVATE_MARKER", self.root, Path("//PRIVATE_MARKER/share/input.json"),
                     Path("C:/PRIVATE_MARKER/input.json:stream")):
            with self.subTest(path=path):
                code, body = self.run_cli("--input", path)
                self.assertEqual(code, 2)
                self.assertEqual(body["error"]["path"], "$input")

    def test_symlink_and_windows_reparse_ancestors_rejected_before_read(self):
        for mode, flags in ((stat.S_IFLNK, 0), (stat.S_IFDIR, 0x400)):
            with self.subTest(mode=mode, flags=flags):
                info = type("PathInfo", (), {"st_mode": mode, "st_file_attributes": flags})()
                with patch.object(Path, "lstat", return_value=info), patch.object(Path, "open", side_effect=AssertionError("no read")):
                    body = cli.analyze(PILOT)
                self.assertEqual(body["error"]["reason"], "links and reparse points are not supported")

    def test_stdout_failure_is_nonzero(self):
        with patch("sys.stdout.write", side_effect=OSError("broken output")):
            self.assertEqual(cli.main(["--input", str(PILOT)]), 1)


if __name__ == "__main__":
    unittest.main()
