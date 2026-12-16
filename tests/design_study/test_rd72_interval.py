"""Stdlib tests for tools.qa.rd72_interval (RD72-G6). No native/network."""

from __future__ import annotations

import copy
import json
import math
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

from tools.qa import rd72_interval as interval


ROOT = Path(__file__).resolve().parents[2]
PILOT_CANDIDATES = [
    ROOT / "tools" / "qa" / "rd72" / "pilot.json",
    Path("/data1/rd72/pilot_from_issue.json"),
    Path("/data1/rd72/G5/tools/qa/rd72/pilot.json"),
]
EXPECTED_IDENTITY = interval.EXPECTED_STUDY_IDENTITY
G = interval.G
RHO = Fraction("1.225")


def load_pilot_path() -> Path:
    for path in PILOT_CANDIDATES:
        if path.is_file():
            return path
    raise FileNotFoundError("frozen pilot.json not found for interval tests")


def write_json(document: dict, directory: Path, name: str = "sample.json") -> Path:
    path = directory / name
    path.write_text(json.dumps(document, ensure_ascii=True), encoding="utf-8")
    return path


class Rd72IntervalMathTests(unittest.TestCase):
    def test_true_tie_at_critical_without_name_breaker(self) -> None:
        for speed in (Fraction("16.666666666666668"), Fraction("27.77777777777778")):
            critical = interval.crr_critical(speed, RHO)
            self.assertEqual(interval.saving_mass(critical, speed), interval.saving_drag(speed, RHO))
            self.assertEqual(interval.preferred(critical, speed, RHO), "tie")

    def test_neighbors_and_display_equality(self) -> None:
        speed = Fraction("16.666666666666668")
        critical = interval.crr_critical(speed, RHO)
        below = critical - Fraction("1e-12")
        above = critical + Fraction("1e-12")
        self.assertEqual(interval.preferred(below, speed, RHO), "lower_drag")
        self.assertEqual(interval.preferred(above, speed, RHO), "lighter")
        left = float(interval.saving_mass(below, speed))
        right = float(interval.saving_drag(speed, RHO))
        self.assertNotEqual(left, right)
        self.assertEqual(round(left), round(right))

    def test_classify_relations(self) -> None:
        critical = Fraction("0.010409603007483019")
        self.assertEqual(interval.classify_interval(None, None, critical), interval.REL_UNKNOWN)
        self.assertEqual(interval.classify_interval(Fraction("0.01"), None, critical), interval.REL_ILLEGAL)
        self.assertEqual(
            interval.classify_interval(Fraction("0.012"), Fraction("0.01"), critical),
            interval.REL_ILLEGAL,
        )
        self.assertEqual(
            interval.classify_interval(Fraction("0.01"), Fraction("0.0102"), critical),
            interval.REL_STRICT,
        )
        self.assertEqual(
            interval.classify_interval(Fraction("0.01"), Fraction("0.012"), critical),
            interval.REL_CROSS,
        )
        self.assertEqual(
            interval.classify_interval(critical, critical, critical),
            interval.REL_TIE,
        )
        self.assertEqual(
            interval.classify_interval(critical, Fraction("0.012"), critical),
            interval.REL_TOUCH,
        )


class Rd72IntervalCliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pilot = load_pilot_path()
        cls.raw = json.loads(cls.pilot.read_text(encoding="utf-8"))

    def test_pilot_interval_60_crosses_100_strict(self) -> None:
        result = interval.analyze(self.pilot, 0.010, 0.012)
        self.assertEqual(result["command_status"], "ok")
        self.assertEqual(result["study_identity"], EXPECTED_IDENTITY)
        by_label = {row["speed_label"]: row for row in result["speeds"]}
        self.assertEqual(by_label["v60"]["interval_relation"], interval.REL_CROSS)
        self.assertTrue(by_label["v60"]["remeasure_priority"])
        self.assertEqual(by_label["v100"]["interval_relation"], interval.REL_STRICT)
        self.assertEqual(by_label["v100"]["stable_choice_in_interval"], "lower_drag")
        self.assertTrue(by_label["v100"]["out_of_domain_math"])
        self.assertIn("v60", result["remeasure_priority_speeds"])
        # Endpoint signs: at 0.01 lower_drag ahead; at 0.012 lighter ahead for v60.
        ends = by_label["v60"]["endpoint_deltas_W"]
        self.assertEqual(ends["at_crr_min"]["preferred"], "lower_drag")
        self.assertEqual(ends["at_crr_max"]["preferred"], "lighter")
        self.assertGreater(ends["at_crr_min"]["drag_minus_mass_W"], 0.0)
        self.assertLess(ends["at_crr_max"]["drag_minus_mass_W"], 0.0)

    def test_conditional_without_bounds(self) -> None:
        result = interval.analyze(self.pilot, None, None)
        self.assertEqual(result["command_status"], "ok")
        self.assertEqual(result["interval_relation"], interval.REL_UNKNOWN)
        self.assertIsNone(result["crr_interval"])
        for row in result["speeds"]:
            self.assertIn("conditional", row)

    def test_one_bound_nonfinite_reversed_fail(self) -> None:
        one = interval.analyze(self.pilot, 0.01, None)
        self.assertEqual(one["command_status"], "failed")
        self.assertEqual(one["interval_relation"], interval.REL_ILLEGAL)
        bad = interval.analyze(self.pilot, 0.012, 0.01)
        self.assertEqual(bad["command_status"], "failed")
        nan = interval.analyze(self.pilot, float("nan"), 0.012)
        self.assertEqual(nan["command_status"], "failed")

    def test_wrong_identity_and_mixed_grade_fail(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        altered = copy.deepcopy(self.raw)
        altered["study_id"] = "not_the_pilot"
        path = write_json(altered, root, "wrong-id.json")
        result = interval.analyze(path, 0.01, 0.012)
        self.assertEqual(result["command_status"], "failed")
        self.assertIn("study_identity", result.get("error", {}).get("path", "") + result.get("diagnostics", [""])[0])

        graded = copy.deepcopy(self.raw)
        graded["baseline"]["road-grade"]["value"] = 0.01
        graded_path = write_json(graded, root, "grade.json")
        graded_result = interval.analyze(graded_path, 0.01, 0.012)
        self.assertEqual(graded_result["command_status"], "failed")

    def test_cli_exit_codes(self) -> None:
        with patch("sys.stdout"):
            code_ok = interval.main(
                ["--input", str(self.pilot), "--crr-min", "0.010", "--crr-max", "0.012"]
            )
            code_bad = interval.main(
                ["--input", str(self.pilot), "--crr-min", "0.012", "--crr-max", "0.010"]
            )
        self.assertEqual(code_ok, 0)
        self.assertEqual(code_bad, 2)

    def test_out_of_declared_range_bounds_fail(self) -> None:
        # Declared rolling range in pilot is [0, 0.02]; 0.03 is illegal for research config.
        with patch("sys.stdout"):
            code = interval.main(["--input", str(self.pilot), "--crr-min", "0.0", "--crr-max", "0.03"])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
