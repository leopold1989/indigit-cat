"""Independent analytical reference for RD72-G1 (REQ-039.4 / .7 / .10).

Uses only the Python standard library. Does not import C2 road_load, native
binaries, or network resources. Labels: assumed / analytical / unvalidated.
"""

from __future__ import annotations

import csv
import math
import unittest
from pathlib import Path


G = 9.80665
RHO = 1.225

CANDIDATES = {
    "baseline": {"mass_kg": 1600.0, "drag_area_m2": 0.65},
    "lighter": {"mass_kg": 1550.0, "drag_area_m2": 0.65},
    "lower_drag": {"mass_kg": 1600.0, "drag_area_m2": 0.62},
}
SCENARIOS = {
    "v60_rr10": {"speed_mps": 16.666666666666668, "rolling_coefficient": 0.01},
    "v60_rr12": {"speed_mps": 16.666666666666668, "rolling_coefficient": 0.012},
    "v100_rr10": {"speed_mps": 27.77777777777778, "rolling_coefficient": 0.01},
    "v100_rr12": {"speed_mps": 27.77777777777778, "rolling_coefficient": 0.012},
}

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "rd72"
REFERENCE_CSV = FIXTURE_DIR / "reference.csv"
SAVINGS_CSV = FIXTURE_DIR / "savings.csv"

REFERENCE_HEADER = [
    "candidate_id",
    "scenario_id",
    "speed_mps",
    "rolling_x_N",
    "aero_x_N",
    "power_W",
]
SAVINGS_HEADER = ["candidate_id", "scenario_id", "saving_W"]


def analytical_row(candidate_id: str, scenario_id: str) -> dict[str, float | str]:
    mass = CANDIDATES[candidate_id]["mass_kg"]
    drag_area = CANDIDATES[candidate_id]["drag_area_m2"]
    speed = SCENARIOS[scenario_id]["speed_mps"]
    rolling_coefficient = SCENARIOS[scenario_id]["rolling_coefficient"]
    rolling_x = -rolling_coefficient * mass * G
    aero_x = -0.5 * RHO * drag_area * (speed ** 2)
    power = -(rolling_x + aero_x) * speed
    return {
        "candidate_id": candidate_id,
        "scenario_id": scenario_id,
        "speed_mps": speed,
        "rolling_x_N": rolling_x,
        "aero_x_N": aero_x,
        "power_W": power,
    }


def expected_reference_rows() -> list[dict[str, float | str]]:
    return [
        analytical_row(candidate_id, scenario_id)
        for candidate_id in CANDIDATES
        for scenario_id in SCENARIOS
    ]


def expected_savings_rows() -> list[dict[str, float | str]]:
    powers = {
        (row["candidate_id"], row["scenario_id"]): row["power_W"]
        for row in expected_reference_rows()
    }
    rows: list[dict[str, float | str]] = []
    for candidate_id in ("lighter", "lower_drag"):
        for scenario_id in SCENARIOS:
            rows.append(
                {
                    "candidate_id": candidate_id,
                    "scenario_id": scenario_id,
                    "saving_W": powers[("baseline", scenario_id)] - powers[(candidate_id, scenario_id)],
                }
            )
    return rows


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames is not None
        return list(reader.fieldnames), list(reader)


def parse_float(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(f"non-finite value: {text!r}")
    return value


def ranking_by_scenario(savings_rows: list[dict[str, float | str]]) -> dict[str, list[tuple[str, float]]]:
    by_scenario: dict[str, list[tuple[str, float]]] = {}
    for row in savings_rows:
        scenario_id = str(row["scenario_id"])
        by_scenario.setdefault(scenario_id, []).append(
            (str(row["candidate_id"]), float(row["saving_W"]))
        )
    for scenario_id, pairs in by_scenario.items():
        pairs.sort(key=lambda item: (-item[1], item[0]))
    return by_scenario


class RoadLoadReferenceTests(unittest.TestCase):
    def test_fixtures_exist(self) -> None:
        self.assertTrue(REFERENCE_CSV.is_file())
        self.assertTrue(SAVINGS_CSV.is_file())
        self.assertTrue((FIXTURE_DIR / "DERIVATION.md").is_file())

    def test_reference_cartesian_product_and_values(self) -> None:
        header, rows = read_csv(REFERENCE_CSV)
        self.assertEqual(header, REFERENCE_HEADER)
        self.assertEqual(len(rows), 12)
        keys = [(row["candidate_id"], row["scenario_id"]) for row in rows]
        self.assertEqual(len(keys), len(set(keys)))
        expected = {
            (row["candidate_id"], row["scenario_id"]): row for row in expected_reference_rows()
        }
        for row in rows:
            key = (row["candidate_id"], row["scenario_id"])
            self.assertIn(key, expected)
            want = expected[key]
            self.assertEqual(parse_float(row["speed_mps"]), want["speed_mps"])
            self.assertEqual(parse_float(row["rolling_x_N"]), want["rolling_x_N"])
            self.assertEqual(parse_float(row["aero_x_N"]), want["aero_x_N"])
            self.assertEqual(parse_float(row["power_W"]), want["power_W"])
            self.assertLess(parse_float(row["rolling_x_N"]), 0.0)
            self.assertLess(parse_float(row["aero_x_N"]), 0.0)
            self.assertGreater(parse_float(row["power_W"]), 0.0)

    def test_savings_match_baseline_minus_candidate(self) -> None:
        header, rows = read_csv(SAVINGS_CSV)
        self.assertEqual(header, SAVINGS_HEADER)
        self.assertEqual(len(rows), 8)
        keys = [(row["candidate_id"], row["scenario_id"]) for row in rows]
        self.assertEqual(len(keys), len(set(keys)))
        expected = {
            (row["candidate_id"], row["scenario_id"]): row for row in expected_savings_rows()
        }
        for row in rows:
            key = (row["candidate_id"], row["scenario_id"])
            self.assertIn(key, expected)
            self.assertNotEqual(row["candidate_id"], "baseline")
            self.assertEqual(parse_float(row["saving_W"]), expected[key]["saving_W"])

    def test_input_order_does_not_change_results(self) -> None:
        forward = {
            (row["candidate_id"], row["scenario_id"]): row["power_W"]
            for row in expected_reference_rows()
        }
        reversed_rows = [
            analytical_row(candidate_id, scenario_id)
            for candidate_id in reversed(list(CANDIDATES))
            for scenario_id in reversed(list(SCENARIOS))
        ]
        for row in reversed_rows:
            key = (row["candidate_id"], row["scenario_id"])
            self.assertEqual(row["power_W"], forward[key])

    def test_speed_unit_error_is_detected(self) -> None:
        """60 km/h fed as if already m/s (60) vs correct 16.666... must disagree."""
        correct = analytical_row("baseline", "v60_rr10")
        wrong_speed = 60.0  # km/h mistakenly treated as m/s
        mass = CANDIDATES["baseline"]["mass_kg"]
        drag_area = CANDIDATES["baseline"]["drag_area_m2"]
        crr = SCENARIOS["v60_rr10"]["rolling_coefficient"]
        rolling_x = -crr * mass * G
        aero_x = -0.5 * RHO * drag_area * (wrong_speed ** 2)
        wrong_power = -(rolling_x + aero_x) * wrong_speed
        self.assertNotEqual(wrong_power, correct["power_W"])
        self.assertGreater(abs(wrong_power - float(correct["power_W"])), 1.0)

    def test_force_sign_error_is_detected(self) -> None:
        row = analytical_row("baseline", "v60_rr10")
        speed = float(row["speed_mps"])
        rolling = float(row["rolling_x_N"])
        aero = float(row["aero_x_N"])
        correct = -(rolling + aero) * speed
        # Wrong sign convention: report resisting forces as positive, then still use P=-(Fr+Fa)*v.
        bad_power = -(abs(rolling) + abs(aero)) * speed
        self.assertEqual(correct, float(row["power_W"]))
        self.assertGreater(correct, 0.0)
        self.assertLess(bad_power, 0.0)
        self.assertNotEqual(bad_power, correct)

    def test_mixed_scenario_mismatch_is_detected(self) -> None:
        baseline_v60 = analytical_row("baseline", "v60_rr10")
        lighter_v100 = analytical_row("lighter", "v100_rr10")
        mixed_saving = float(baseline_v60["power_W"]) - float(lighter_v100["power_W"])
        honest = expected_savings_rows()
        honest_map = {(row["candidate_id"], row["scenario_id"]): row["saving_W"] for row in honest}
        self.assertNotEqual(mixed_saving, honest_map[("lighter", "v60_rr10")])
        self.assertNotEqual(mixed_saving, honest_map[("lighter", "v100_rr10")])

    def test_missing_and_duplicate_rows_fail_completeness(self) -> None:
        complete = {(row["candidate_id"], row["scenario_id"]) for row in expected_reference_rows()}
        missing = set(complete)
        missing.remove(("baseline", "v60_rr10"))
        self.assertEqual(len(missing), 11)
        self.assertNotEqual(missing, complete)
        duplicated = list(complete) + [("baseline", "v60_rr10")]
        self.assertEqual(len(duplicated), 13)
        self.assertNotEqual(len(duplicated), len(set(duplicated)))

    def test_non_finite_values_rejected(self) -> None:
        for text in ("nan", "NaN", "inf", "-inf", "Infinity"):
            with self.assertRaises(ValueError):
                parse_float(text)

    def test_exact_equality_and_apparent_equality_after_rounding(self) -> None:
        savings = expected_savings_rows()
        by_scenario = ranking_by_scenario(savings)
        # Exact: v60_rr10 lower_drag slightly beats lighter; v60_rr12 flips.
        v60_rr10 = {name: value for name, value in by_scenario["v60_rr10"]}
        v60_rr12 = {name: value for name, value in by_scenario["v60_rr12"]}
        self.assertGreater(v60_rr10["lower_drag"], v60_rr10["lighter"])
        self.assertGreater(v60_rr12["lighter"], v60_rr12["lower_drag"])
        # Apparent equality: floor-to-10 W collapses the ~3.35 W v60_rr10 gap.
        def floor_10(value: float) -> float:
            return float(int(value // 10) * 10)

        self.assertEqual(floor_10(v60_rr10["lower_drag"]), floor_10(v60_rr10["lighter"]))
        self.assertNotEqual(v60_rr10["lower_drag"], v60_rr10["lighter"])

    def test_ranking_flip_rule(self) -> None:
        """Flip = same scenario, order of lighter vs lower_drag by unrounded saving_W changes."""
        by_scenario = ranking_by_scenario(expected_savings_rows())
        winners = {scenario_id: pairs[0][0] for scenario_id, pairs in by_scenario.items()}
        self.assertEqual(winners["v60_rr10"], "lower_drag")
        self.assertEqual(winners["v60_rr12"], "lighter")
        self.assertEqual(winners["v100_rr10"], "lower_drag")
        self.assertEqual(winners["v100_rr12"], "lower_drag")
        self.assertNotEqual(winners["v60_rr10"], winners["v60_rr12"])


if __name__ == "__main__":
    unittest.main()
