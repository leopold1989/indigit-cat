"""Offline tests for RD72-G25 measurement intake hardenings."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tools.qa.rd72_measurement_check import diagnose, main
from tools.qa.rd72_measurement_fields import SCHEMA
from tools.qa.rd72_measurement_input import MeasurementInputError, parse_record_text, read_bounded_file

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
        "observed_detail": None,
        "correction_applied": False,
        "correction_method": None,
        "uncertainty_note": "expanded uncertainty unknown; synthetic",
        "intended_use": "engineering_review",
        "notes": "temporary synthetic; not real lab data",
    }
    record.update(overrides)
    return record


class MeasurementCheckTests(unittest.TestCase):
    def test_blank_and_whitespace_identity_not_complete(self):
        blank = parse_record_text(BLANK.read_text(encoding="utf-8"))
        report = diagnose(blank)
        self.assertEqual(report["verdict"], "reject_structure")
        report = diagnose(_base(record_id="", source_locator="  ", tire_identity="   "))
        self.assertIn("record_id", report["missing_fields"])
        self.assertIn("tire_identity", report["missing_fields"])
        self.assertNotEqual(report["verdict"], "pending_engineer_review")

    def test_array_only_for_abc_tuple(self):
        with self.assertRaises(MeasurementInputError):
            parse_record_text(json.dumps(_base(observed_quantity=[1, 2, 3], observed_unit="N")))
        ok = diagnose(_base(
            source_category="vehicle_coastdown_poly",
            test_type="coastdown_poly_ABC",
            surface_or_drum="flat_road",
            surface_description="track",
            observed_quantity=[100.0, 0.5, 0.3],
            observed_unit="ABC_tuple",
            observed_detail="A:N B:N/(m/s) C:N/(m/s)^2; speed unit m/s",
        ))
        self.assertFalse(ok["pilot_write_approved"])

    def test_negative_load_pressure_speed(self):
        for kwargs, needle in (
            ({"vertical_force_per_tire": -4.0}, "vertical_force"),
            ({"inflation_pressure": -100.0}, "inflation_pressure"),
            ({"test_speed": -60.0}, "test_speed"),
        ):
            report = diagnose(_base(**kwargs))
            self.assertEqual(report["verdict"], "reject_structure")
            self.assertTrue(any(needle in c for c in report["contradictions"]))

    def test_speed_any_difference_visible(self):
        report = diagnose(_base(test_speed=60.04, test_speed_unit="km/h"))
        self.assertTrue(any("60.04" in g and "60 km/h" in g for g in report["condition_gaps"]))
        self.assertEqual(report["verdict"], "condition_gaps_for_review")

    def test_unknown_control_visible(self):
        report = diagnose(_base(inflation_control="unknown", thermal_steady_state="unknown"))
        self.assertIn("inflation_control is unknown", report["uncertainties"])
        self.assertIn("thermal_steady_state is unknown", report["uncertainties"])

    def test_intended_use_structured_mutex(self):
        report = diagnose(_base(intended_use="calibration_holdout"))
        self.assertTrue(any("mutually exclusive" in g for g in report["condition_gaps"]))
        self.assertEqual(report["intended_use"], "calibration_holdout")

    def test_bounded_read_cli_bytes_and_oversize(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rec.json"
            path.write_text(json.dumps(_base()), encoding="utf-8")
            data, nbytes = read_bounded_file(path)
            self.assertEqual(nbytes, len(data))
            self.assertEqual(main(["--input", str(path)]), 3)  # drum condition gap
            huge = Path(tmp) / "huge.json"
            huge.write_bytes(b"{" + (b"0" * 70_000) + b"}")
            self.assertEqual(main(["--input", str(huge)]), 1)

    def test_overflow_and_unknown_keys_controlled(self):
        with self.assertRaises(MeasurementInputError):
            parse_record_text(json.dumps(_base(test_speed=10**309)))
        with self.assertRaises(MeasurementInputError) as ctx:
            parse_record_text(json.dumps(_base() | {"evil_key": 1}))
        self.assertNotIn("evil_key", str(ctx.exception))

    def test_cli_blank_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "blank.json"
            path.write_text(BLANK.read_text(encoding="utf-8"), encoding="utf-8")
            self.assertEqual(main(["--input", str(path)]), 1)


if __name__ == "__main__":
    unittest.main()
