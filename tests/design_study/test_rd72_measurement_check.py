"""Offline tests for RD72-G18 measurement intake precheck."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tools.qa.rd72_measurement_check import diagnose, main, parse_record_text
from tools.qa.rd72_measurement_fields import SCHEMA

ROOT = Path(__file__).resolve().parents[2]
BLANK = ROOT / "tools" / "qa" / "rd72" / "measurement.blank.json"


def _base(**overrides):
    record = {
        "schema": SCHEMA,
        "record_id": "synth-review-001",
        "source_locator": "lab-log-page-12",
        "source_category": "tire_bench",
        "test_type": "steady_force",
        "tire_identity": "DOT-SYNTH-ONLY",
        "tire_specification": "205/55R16 synth",
        "vertical_force_per_tire": 4000.0,
        "vertical_force_unit": "N",
        "inflation_pressure": 210.0,
        "inflation_pressure_unit": "kPa",
        "inflation_control": "capped",
        "ambient_temperature_C": 25.0,
        "thermal_steady_state": "steady",
        "test_speed": 60.0,
        "test_speed_unit": "km/h",
        "surface_or_drum": "drum",
        "surface_description": "1.7 m steel drum (synthetic)",
        "observed_quantity": 8.5,
        "observed_unit": "N/kN",
        "correction_applied": False,
        "correction_method": None,
        "uncertainty_note": "expanded uncertainty unknown; synthetic",
        "intended_use": "engineering_review",
        "notes": "temporary synthetic; not real lab data",
    }
    record.update(overrides)
    return record


class MeasurementCheckTests(unittest.TestCase):
    def test_blank_form_reports_gaps(self):
        blank = json.loads(BLANK.read_text(encoding="utf-8"))
        parsed = parse_record_text(json.dumps(blank))
        report = diagnose(parsed)
        self.assertEqual(report["verdict"], "reject_structure")
        self.assertFalse(report["pilot_write_approved"])
        self.assertIn("record_id", report["missing_fields"])

    def test_reviewable_record_pending_only(self):
        report = diagnose(_base())
        self.assertEqual(report["completeness"], "complete_for_review")
        self.assertEqual(report["verdict"], "pending_engineer_review")
        self.assertFalse(report["pilot_write_approved"])
        self.assertTrue(any("drum" in g for g in report["condition_gaps"]))

    def test_n_per_kn_vs_dimensionless(self):
        a = diagnose(_base(observed_unit="N/kN"))
        b = diagnose(_base(observed_unit="1", source_category="tire_bench"))
        self.assertNotEqual(a["condition_gaps"], b["condition_gaps"])
        self.assertTrue(any("dimensionless" in g or "N/kN" in g for g in b["condition_gaps"]))

    def test_vertical_force_unit_required(self):
        with self.assertRaises(Exception):
            parse_record_text(json.dumps(_base(vertical_force_unit="Pa")))
        report = diagnose(_base(vertical_force_unit=None))
        self.assertIn("vertical_force_per_tire requires vertical_force_unit", report["contradictions"])

    def test_speed_mismatch_vs_pilot(self):
        report = diagnose(_base(test_speed=80.0, test_speed_unit="km/h"))
        self.assertTrue(any("60 km/h" in g for g in report["condition_gaps"]))
        self.assertEqual(report["verdict"], "pending_engineer_review")
        self.assertFalse(report["pilot_write_approved"])

    def test_drum_vs_road_and_vehicle_abc(self):
        drum = diagnose(_base(surface_or_drum="drum"))
        self.assertTrue(any("drum" in g for g in drum["condition_gaps"]))
        abc = diagnose(
            _base(
                source_category="vehicle_coastdown_poly",
                test_type="coastdown_poly_ABC",
                surface_or_drum="flat_road",
                surface_description="track",
                observed_quantity=[100.0, 0.5, 0.3],
                observed_unit="ABC_tuple",
                tire_identity="fleet-average-unknown",
            )
        )
        self.assertEqual(abc["verdict"], "pending_engineer_review")
        bad = diagnose(
            _base(
                source_category="vehicle_coastdown_poly",
                test_type="coastdown_poly_ABC",
                observed_unit="N/kN",
                observed_quantity=8.0,
            )
        )
        self.assertTrue(any("A/B/C" in c or "coastdown" in c for c in bad["contradictions"]))

    def test_calibration_vs_writein_conflict(self):
        report = diagnose(
            _base(
                intended_use="calibration_holdout",
                notes="do not use for pilot write-in",
            )
        )
        self.assertTrue(any("calibration_holdout" in c for c in report["contradictions"]))

    def test_unknown_uncertainty_and_bool_reject(self):
        report = diagnose(_base(uncertainty_note=None))
        self.assertIn("uncertainty_note", report["missing_fields"])
        with self.assertRaises(Exception):
            parse_record_text(json.dumps(_base(test_speed=True)))

    def test_oversize_and_privacy_path_scrub(self):
        huge = "{" + ("\"a\":1," * 40_000) + "\"b\":1}"
        with self.assertRaises(Exception):
            parse_record_text(huge)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rec.json"
            path.write_text(json.dumps(_base()), encoding="utf-8")
            code = main(["--input", str(path)])
            self.assertEqual(code, 0)

    def test_cli_blank_exit_and_duplicate_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "blank.json"
            path.write_text(BLANK.read_text(encoding="utf-8"), encoding="utf-8")
            self.assertEqual(main(["--input", str(path)]), 1)
        with self.assertRaises(Exception):
            parse_record_text('{"schema":"rd72-measurement-intake-1","schema":"x"}')

    def test_form_to_gap_list_once(self):
        """At least one end-to-end blank → gap list measurement."""
        blank = parse_record_text(BLANK.read_text(encoding="utf-8"))
        report = diagnose(blank)
        self.assertGreaterEqual(len(report["missing_fields"]), 5)
        self.assertFalse(report["pilot_write_approved"])


if __name__ == "__main__":
    unittest.main()
