"""RD72-G4 critical rolling-resistance boundary tests (stdlib only)."""

from __future__ import annotations

import csv
import math
import unittest
from fractions import Fraction
from pathlib import Path


G = Fraction("9.80665")
RHO = Fraction("1.225")
DELTA_MASS = Fraction(50)
DELTA_CDA = Fraction("0.03")
PILOT_CRR = (Fraction("0.01"), Fraction("0.012"))
DECLARED_CRR = (Fraction(0), Fraction("0.02"))
STUDY_IDENTITY = "d4807a7a9e7bf18cb1f9bddc67a11a324099308785ea8a80e9d1bb4723f0c933"

# Same decimal literals as #111 / #114 CSV speed columns.
SPEEDS = {
    "v60": Fraction("16.666666666666668"),
    "v100": Fraction("27.77777777777778"),
}

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "rd72"
BOUNDARIES = FIXTURE_DIR / "boundaries.csv"
# Optional read-only G1 savings if present in another worktree export; tests embed expected.
G1_SAVINGS = {
    ("lighter", "v60_rr10"): Fraction("81.722083333333103"),
    ("lighter", "v60_rr12"): Fraction("98.066499999999905"),
    ("lighter", "v100_rr10"): Fraction("136.20347222222154"),
    ("lighter", "v100_rr12"): Fraction("163.44416666666802"),
    ("lower_drag", "v60_rr10"): Fraction("85.069444444444343"),
    ("lower_drag", "v60_rr12"): Fraction("85.069444444445253"),
    ("lower_drag", "v100_rr10"): Fraction("393.84002057613179"),
    ("lower_drag", "v100_rr12"): Fraction("393.84002057613179"),
}


def crr_critical(speed: Fraction) -> Fraction:
    return (Fraction(1, 2) * RHO * DELTA_CDA * (speed * speed)) / (DELTA_MASS * G)


def saving_mass(crr: Fraction, speed: Fraction) -> Fraction:
    return crr * DELTA_MASS * G * speed


def saving_drag(speed: Fraction) -> Fraction:
    return Fraction(1, 2) * RHO * DELTA_CDA * (speed ** 3)


def preferred(crr: Fraction, speed: Fraction) -> str:
    mass = saving_mass(crr, speed)
    drag = saving_drag(speed)
    if mass > drag:
        return "lighter"
    if mass < drag:
        return "lower_drag"
    return "tie"


class RoadLoadBoundaryTests(unittest.TestCase):
    def test_fixtures_exist(self) -> None:
        self.assertTrue(BOUNDARIES.is_file())
        self.assertTrue((FIXTURE_DIR / "MEASUREMENT.md").is_file())

    def test_boundaries_table_two_speeds_and_identity(self) -> None:
        with BOUNDARIES.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 2)
        by_label = {row["speed_label"]: row for row in rows}
        self.assertEqual(set(by_label), {"v60", "v100"})
        for label, speed in SPEEDS.items():
            row = by_label[label]
            self.assertEqual(row["study_identity"], STUDY_IDENTITY)
            self.assertEqual(Fraction(row["speed_mps"]), speed)
            critical = crr_critical(speed)
            # CSV stores .17g float text; exact Fraction equality holds in-memory.
            self.assertTrue(
                math.isclose(float(row["crr_critical"]), float(critical), rel_tol=0, abs_tol=1e-15)
            )
            self.assertEqual(format(float(critical), ".17g"), row["crr_critical"])
            self.assertEqual(row["choice_below_critical"], "lower_drag")
            self.assertEqual(row["choice_at_critical"], "tie")
            self.assertEqual(row["choice_above_critical"], "lighter")
            pilot_lo, pilot_hi = PILOT_CRR
            within_pilot = pilot_lo <= critical <= pilot_hi
            self.assertEqual(row["within_pilot_sample_interval"], "true" if within_pilot else "false")
            declared_lo, declared_hi = DECLARED_CRR
            within_declared = declared_lo <= critical <= declared_hi
            self.assertEqual(row["within_declared_crr_range"], "true" if within_declared else "false")

    def test_true_tie_at_critical_without_name_breaker(self) -> None:
        for speed in SPEEDS.values():
            critical = crr_critical(speed)
            self.assertEqual(saving_mass(critical, speed), saving_drag(speed))
            self.assertEqual(preferred(critical, speed), "tie")

    def test_neighbors_flip_across_critical(self) -> None:
        speed = SPEEDS["v60"]
        critical = crr_critical(speed)
        below = critical - Fraction("1e-12")
        above = critical + Fraction("1e-12")
        self.assertEqual(preferred(below, speed), "lower_drag")
        self.assertEqual(preferred(above, speed), "lighter")
        # Coarse display equality must not hide a real inequality near the boundary.
        display = float(saving_mass(below, speed)), float(saving_drag(speed))
        self.assertNotEqual(display[0], display[1])
        self.assertEqual(round(display[0]), round(display[1]))

    def test_zero_speed_and_zero_mass_delta_rejected_as_boundary(self) -> None:
        with self.assertRaises(ZeroDivisionError):
            _ = (Fraction(1, 2) * RHO * DELTA_CDA * 0) / (Fraction(0) * G)  # noqa: intentional
        # Explicit domain guards used by documentation:
        self.assertEqual(saving_drag(Fraction(0)), 0)
        self.assertEqual(saving_mass(Fraction("0.01"), Fraction(0)), 0)
        # Zero mass delta → critical undefined
        with self.assertRaises(ZeroDivisionError):
            _ = (Fraction(1, 2) * RHO * DELTA_CDA * SPEEDS["v60"] ** 2) / (Fraction(0) * G)

    def test_mixed_condition_and_out_of_domain_v100(self) -> None:
        # Mixing speeds: critical for v60 must not be applied silently to v100 rankings.
        c60 = crr_critical(SPEEDS["v60"])
        c100 = crr_critical(SPEEDS["v100"])
        self.assertNotEqual(c60, c100)
        self.assertGreater(c100, DECLARED_CRR[1])
        self.assertLess(c60, DECLARED_CRR[1])
        # Inside declared range at v100, lower_drag always wins for pilot Crr samples.
        for crr in PILOT_CRR:
            self.assertEqual(preferred(crr, SPEEDS["v100"]), "lower_drag")

    def test_four_scenario_order_matches_g1_savings(self) -> None:
        scenarios = {
            "v60_rr10": (SPEEDS["v60"], Fraction("0.01")),
            "v60_rr12": (SPEEDS["v60"], Fraction("0.012")),
            "v100_rr10": (SPEEDS["v100"], Fraction("0.01")),
            "v100_rr12": (SPEEDS["v100"], Fraction("0.012")),
        }
        for scenario_id, (speed, crr) in scenarios.items():
            light = G1_SAVINGS[("lighter", scenario_id)]
            drag = G1_SAVINGS[("lower_drag", scenario_id)]
            # Analytical ΔP from closed form should match G1 savings within float reconstruction.
            self.assertTrue(math.isclose(float(saving_mass(crr, speed)), float(light), rel_tol=0, abs_tol=1e-6))
            self.assertTrue(math.isclose(float(saving_drag(speed)), float(drag), rel_tol=0, abs_tol=1e-6))
            self.assertEqual(preferred(crr, speed), "lighter" if light > drag else "lower_drag" if light < drag else "tie")


if __name__ == "__main__":
    unittest.main()
